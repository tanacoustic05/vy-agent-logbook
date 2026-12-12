#!/usr/bin/env python
# capacity.py -- (b) UTXO migration capacity model. Every step printed.
# Data inputs (see raw/):
#   UTXO count: blockchain.com/charts/utxo-count API, last sample x=1796796863 ->
#               y=162,652,733 (raw/utxo_count_blockchaininfo.json)
#   tx/day: blockchair.com/bitcoin/stats transactions_24h=382,897 (2026-12-12,
#           raw/blockchair_stats.json), blocks_24h=113
#   price: blockchair market_price_usd = 47,542
from math import ceil
from datetime import datetime, timezone

ts = 1796796863
print("UTXO count sample timestamp:", datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
      "->", datetime.fromtimestamp(ts, tz=timezone.utc).date())

N_UTXO   = 162_652_733          # blockchain.com utxo-count, 2026-12-11 sample
TX_DAY   = 382_897              # blockchair transactions_24h (2026-12-12)
BLOCKS   = 144
CAP_WU   = 4_000_000            # per block
PRICE    = 47_542               # USD/BTC, blockchair 2026-12-12
AVG_VB   = 110.0                # avg ongoing tx vsize (assumption, typical 1-2 in / 2 out mix)
MIG_VB   = 117.75               # marginal vB per migrated UTXO (k1 leaf spend of old output
                                # -> new P2MR output; sizes.py basis 3; P2TR keypath variant
                                # is 100.5 vB -> bound noted below)

print(f"\nINPUTS: N={N_UTXO:,} UTXOs | {TX_DAY:,} tx/day | 144 blocks/day * 4M WU = {BLOCKS*CAP_WU:,} WU/day")
print(f"        price ${PRICE:,}/BTC | avg ongoing tx {AVG_VB} vB (assumed) | migration marginal {MIG_VB} vB/UTXO")

supply_btc = 2_012_424_291_655_096 / 1e8   # blockchair circulation sats -> BTC
print(f"        supply {supply_btc:,.0f} BTC; avg UTXO value = {supply_btc*1e8/N_UTXO:,.0f} sats "
      f"= ${supply_btc*1e8/N_UTXO/1e8*PRICE:,.2f}")

# ---- ongoing traffic ----
ongoing_vb  = TX_DAY * AVG_VB
ongoing_wu  = ongoing_vb * 4
print(f"\nOngoing traffic: {TX_DAY:,} tx/day * {AVG_VB} vB = {ongoing_vb:,.0f} vB/day"
      f" = {ongoing_wu/1e6:.1f}M WU/day = {ongoing_wu/(BLOCKS*CAP_WU)*100:.1f}% of capacity")
print("  (quiet mempool today: mempool.space fastestFee=3 sat/vB -> blocks not full)")

# ---- witness delta when an ongoing keypath tx switches sig type (sizes.py) ----
W_KEYPATH = 66
deltas = {
    "k1 (status quo)":        0,
    "P-521 (fixed 132)":      238 - W_KEYPATH,
    "P-521+k1 hybrid":        337 - W_KEYPATH,
    "SHRINCS stateless":      5864 - W_KEYPATH,
}
print("\nWitness delta per switched ongoing tx (keypath 66 B witness -> type witness):")
for k, d in deltas.items():
    print(f"  {k:<22} +{d:>5} B witness = +{d/4:>7.2f} vB/tx")

def residual_days(label, sigkey, h):
    """Residual-capacity model: migration gets capacity minus ongoing demand after h
    of ongoing txs switch to the mix's sig type. Migration spends are k1-signed
    (old keys) -> 117.75 vB marginal, identical across mixes."""
    extra_vb = h * TX_DAY * deltas[sigkey] / 4
    new_ongoing_wu = ongoing_wu + extra_vb * 4
    budget_wu = BLOCKS * CAP_WU - new_ongoing_wu
    total_wu = N_UTXO * MIG_VB * 4
    days = total_wu / budget_wu if budget_wu > 0 else float("inf")
    print(f"\n  {label}: h={h*100:.0f}% of ongoing txs on '{sigkey}'")
    print(f"    extra ongoing = {h:.2f}*{TX_DAY:,}*{deltas[sigkey]}/4 = {extra_vb:,.0f} vB/day"
          f" = {extra_vb*4/1e6:.1f}M WU/day")
    print(f"    ongoing total = {new_ongoing_wu/1e6:.1f}M WU/day ({new_ongoing_wu/(BLOCKS*CAP_WU)*100:.1f}% of cap)")
    print(f"    migration budget = {BLOCKS*CAP_WU:,} - {new_ongoing_wu:,.0f} = {budget_wu/1e6:.1f}M WU/day"
          f" ({budget_wu/(BLOCKS*CAP_WU)*100:.1f}% of cap)")
    print(f"    migration total = {N_UTXO:,}*{MIG_VB}*4 = {total_wu/1e9:.2f}G WU")
    print(f"    DAYS = {total_wu:,.0f}/{budget_wu:,.0f} = {days:,.0f} days ({days/365.25:.1f} yr)"
          if budget_wu > 0 else "    capacity exhausted -> migration cannot proceed")
    return days

print("\n===== RESIDUAL-CAPACITY MODEL (migration budget = capacity - ongoing demand) =====")
print("high-volume share h: baseline 10% of ongoing txs (assumption, sensitivities 5%/20%)")
print("  basis for h: exchanges/commercial are ~10% of tx COUNT though dominant by value;")
print("  labeled as assumption - no authoritative public split exists.")
h_base = 0.10
d_none = residual_days("MIX 1 Hashcover-only", "SHRINCS stateless", h_base)
d_521  = residual_days("MIX 2 P-521 available", "P-521 (fixed 132)", h_base)
d_hyb  = residual_days("MIX 3 hybrid", "P-521+k1 hybrid", h_base)
print(f"\n  >>> '20x slower' check (residual model, h=10%): MIX1/MIX2 = {d_none/d_521:.2f}x, "
      f"MIX1/MIX3 = {d_none/d_hyb:.2f}x")
for h in (0.05, 0.20):
    a = residual_days(f"sensitivity MIX1", "SHRINCS stateless", h)
    b = residual_days(f"sensitivity MIX2", "P-521 (fixed 132)", h)
    ratio = f"{a/b:.2f}x" if b > 0 and a != float("inf") else "inf (MIX1 capacity exhausted)"
    print(f"  h={h*100:.0f}%: MIX1/MIX2 = {ratio}")

print("\n===== STRICT-THROUGHPUT MODEL (migration txs THEMSELVES signed with the new sig) =====")
print("  per-UTXO marginal vB (sizes.py basis 3): k1 117.75 | P-521 143.50 | hybrid 168.25 | stateless 1550.00")
tot_wu_k1   = N_UTXO * 117.75 * 4
tot_wu_521  = N_UTXO * 143.50 * 4
tot_wu_hyb  = N_UTXO * 168.25 * 4
tot_wu_sl   = N_UTXO * 1550.00 * 4
print(f"  whole-set migration demand: k1 {tot_wu_k1/1e9:.2f}G WU | P-521 {tot_wu_521/1e9:.2f}G | "
      f"hybrid {tot_wu_hyb/1e9:.2f}G | stateless {tot_wu_sl/1e9:.2f}G WU")
for share in (0.10, 0.25, 0.50, 1.00):
    cap_day = BLOCKS * CAP_WU * share
    print(f"\n  migration share {share*100:.0f}% of capacity = {cap_day/1e6:.1f}M WU/day:")
    for name, tot in (("k1", tot_wu_k1), ("P-521", tot_wu_521), ("hybrid", tot_wu_hyb), ("stateless", tot_wu_sl)):
        days = tot / cap_day
        print(f"    {name:<10} days = {tot:,.0f}/{cap_day:,.0f} = {days:>10,.0f} d ({days/365.25:>7.1f} yr)")
    print(f"    stateless/P-521 days ratio = {tot_wu_sl/tot_wu_521:.2f}x   hybrid/P-521 = {tot_wu_hyb/tot_wu_521:.2f}x")

print("\n===== FEE PRESSURE =====")
print("  fee per migrated UTXO = marginal vB * feerate:")
for name, vb in (("k1", 117.75), ("P-521", 143.50), ("hybrid", 168.25), ("SHRINCS stateful", 242.75), ("SHRINCS stateless", 1550.0)):
    fees = [vb * r for r in (1, 3, 10, 50, 200)]
    print(f"    {name:<18} @1/3/10/50/200 sat/vB = " + "/".join(f"{f:,.0f}" for f in fees) + " sats")
avg_sats = supply_btc * 1e8 / N_UTXO
print(f"  avg UTXO = {avg_sats:,.0f} sats (${avg_sats/1e8*PRICE:,.2f})")
print(f"  stateless migration fee @200 sat/vB = {1550*200:,} sats = {1550*200/avg_sats*100:.2f}% of the MEAN UTXO,")
print(f"  but the UTXO set is dominated by dust: ~82% of all UTXOs are worth less than that fee")
print(f"  (see dust.txt stranded table; median UTXO is far below the mean)")
print("\n  network daily fee spend at stress: fee/day if migration uses share s at rate r:")
for share in (0.10, 0.25):
    vb_day = BLOCKS * CAP_WU * share / 4
    for r in (10, 50, 200):
        print(f"    s={share*100:.0f}%, {r} sat/vB -> ${vb_day*r/1e8*PRICE:,.0f}/day total fees paid by migrants")
