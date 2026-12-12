#!/usr/bin/env python
# dust.py -- (c) minimum output value where migration fee > output value ("dust threshold"
# for migration), and how many UTXOs / value that strands, per signature type.
#
# Distribution source (cited):
#   mempool.space research "UTXO Set Report" (@orangesurfbtc), snapshot at block 892,385,
#   2025-04-14 (research.mempool.space/utxo-set-report). 11 value bands, exact counts and
#   band value totals. Method for intra-band thresholds: uniform-count interpolation
#   within the straddling band (labeled assumption). Scaling variant to the 2026-12-12
#   UTXO count also shown.
from math import ceil

PRICE = 47_542                     # USD/BTC blockchair 2026-12-12
N_LIVE = 162_652_733               # blockchain.com utxo-count 2026-12-11

# band = (label, lo_sats, hi_sats_exclusive, count, value_btc)
BANDS = [
    ("0-1k sats",         0,          1_000,      85_072_471,       419),
    ("1k-10k sats",       1_000,      10_000,     23_477_440,       890),
    ("10k-100k sats",     10_000,     100_000,    28_164_561,       10_336),
    ("100k-1M sats",      100_000,    1_000_000,  19_806_497,       69_228),
    ("1M-10M sats",       1_000_000,  10_000_000, 11_402_239,       367_166),
    ("10M-100M sats",     10_000_000, 100_000_000,4_155_076,        1_247_224),
    ("1-5 BTC",           100_000_000,500_000_000,821_114,          1_538_722),
    ("5-10 BTC",          500_000_000,1e9,        115_954,          785_711),
    ("10-50 BTC",         1e9,        5e9,        98_901,           1_980_717),
    ("50-100 BTC",        5e9,        1e10,       52_454,           2_950_997),
    (">100 BTC",          1e10,       2.1e15,     24_154,           10_899_587),
]
TOT = sum(b[3] for b in BANDS)
VAL = sum(b[4] for b in BANDS)
print(f"Snapshot: block 892,385 (2025-04-14): {TOT:,} UTXOs, {VAL:,} BTC in bands")
scale = N_LIVE / TOT
print(f"Live count 2026-12-11: {N_LIVE:,} -> scale factor {scale:.4f} (variant output below)")

# marginal vB per type from sizes.py (basis 3) and full-tx vB (basis 2)
TYPES = [
    ("k1 Schnorr",            117.75, 130),
    ("P-521 fixed",           143.50, 156),
    ("P-521 DER max",         145.75, 158),
    ("P-521+k1 hybrid",       168.25, 181),
    ("SHRINCS stateful",      242.75, 255),
    ("SHRINCS stateless",    1550.00, 1562),
]

def stranded(thresh_sats):
    """counts + BTC value of UTXOs with value < thresh (uniform-count interpolation)."""
    cnt, val = 0, 0.0
    for label, lo, hi, c, v in BANDS:
        if hi <= thresh_sats:                 # whole band below threshold
            cnt += c; val += v
        elif lo < thresh_sats:                # straddling band
            frac = (thresh_sats - lo) / (hi - lo)
            cnt += c * frac; val += v * frac
    return cnt, val

print("\n===== MIGRATION 'DUST' THRESHOLDS (min output value so fee does not exceed output) =====")
print("  threshold = ceil(marginal vB * feerate); full-tx variant in parens")
rows = {}
for name, mvb, tvb in TYPES:
    rows[name] = {}
    print(f"\n  {name}:")
    for r in (10, 50, 200):
        t = ceil(mvb * r); t_full = ceil(tvb * r)
        rows[name][r] = (t, t_full)
        usd = t / 1e8 * PRICE
        print(f"    @ {r:>3} sat/vB: marginal {mvb:.2f} vB * {r} = {t:>9,} sats (${usd:>8,.2f})"
              f"   [full-tx {tvb} vB -> {t_full:,} sats]")

print("\n===== STRANDED UTXOs / VALUE per type and feerate (marginal thresholds) =====")
print("  'stranded' = migration spend costs more than the output is worth at that feerate")
print("  method: uniform-count interpolation within the straddling band (assumption)")
hdr = f"  {'type':<18}{'rate':>5}{'threshold':>12}{'UTXOs':>14}{'% of set':>10}{'BTC':>14}{'USD':>16}"
print(hdr)
summary = {}
for name, mvb, tvb in TYPES:
    for r in (10, 50, 200):
        t = rows[name][r][0]
        c, v = stranded(t)
        summary[(name, r)] = (t, c, v)
        print(f"  {name:<18}{r:>5}{t:>12,}{c:>14,.0f}{c/TOT*100:>9.2f}%{v:>14,.2f}{v*PRICE:>16,.0f}")

print("\n===== Same table scaled to live UTXO count (x {:.4f}) =====".format(scale))
print(hdr)
for name, mvb, tvb in TYPES:
    for r in (10, 50, 200):
        t, c, v = summary[(name, r)]
        print(f"  {name:<18}{r:>5}{t:>12,}{c*scale:>14,.0f}{c/TOT*100:>9.2f}%{v:>14,.2f}{v*PRICE:>16,.0f}")

print("\n===== Comparison at fixed feerate 50 sat/vB (stateless vs cheapest) =====")
c_k1, v_k1 = summary[("k1 Schnorr", 50)][1], summary[("k1 Schnorr", 50)][2]
for name, mvb, tvb in TYPES:
    t, c, v = summary[(name, 50)]
    print(f"  {name:<18} strands {c:>13,.0f} UTXOs = {c/max(c_k1,1):>6.2f}x the k1 count; "
          f"value {v:>10,.1f} BTC")
