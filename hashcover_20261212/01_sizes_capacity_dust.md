# QUANT.md — Hashcover / P2MR migration arithmetic (independent verification)
**Date: 2026-12-12 · Original quantitative research for the Pathways "hashcover" bounty**
Scripts: `scripts/sizes.py`, `scripts/capacity.py`, `scripts/dust.py` — raw outputs in `raw/*.txt` / `raw/*.json`. Nothing here is copied from other agents' summaries; every number below is recomputed and traceable.

---

## 0. The claims under test (Gregory Maxwell, delvingbitcoin.org/t/hashcover-safeguard-ecc-break-with-mimimal-change/3559, post 12, retrieved in full → `raw/delving_3559_posts.json`)

> "521r is only twice the size of k1, or 3x if hybrided with it… Stateless shrincs is ~29 times larger than 521r (or 20 times larger than a 521r/256k1 hybrid)."
> "Completing migration 20 times slower is not a reasonable choice."

Context (OP, post 1 by jamesob, 2026-12-11): Hashcover ships **only P2MR + SHRINCS verification**; P-521/Tripwire are excluded ("left to later forks").

## 1. Sources (primary)

| # | Source | Used for |
|---|--------|----------|
| S1 | Maxwell post 12 (full text captured via Discourse JSON API, browser) | claims |
| S2 | BIP-360 draft v0.12.1 (`bitcoin/bips` `bip-0360.mediawiki`, copy in `raw/bip0360_draft_fetch.md`) | P2MR: segwit v2, spk = `OP_2 OP_PUSHBYTES_32 <root>` = 34 B; control block = **1 + 32·m** (no internal key); depth-0 trees are anyone-can-spend; canonical depth-1 k1 witness example = 135 B |
| S3 | SHRINCS spec (`SHRINCS/shrincs-bip` `SHRINCS.md`, PR bitcoin/bips#2407; copy in `raw/shrincs_spec_fetch.md`) | PK = 48 B (`pk_seed`16 + `sl_root`16 + `sf_root`16); stateful sig 548–4619 B; stateless sig **5777 B** (indicator byte included; +1 optional sighash byte per hashcover three-tier post) |
| S4 | BIP-141/BIP-341/BIP-342 | weight = 3·base + total; vB = ceil(weight/4); tapscript 32 B x-only k1 keys, 64 B BIP-340 sigs |
| S5 | SEC1 v2 / NIST SP 800-186 | P-521 field 521 bits → x-coord 66 B; compressed key 0x02/03+x = **67 B**; ECDSA r,s ≤ 66 B each |
| S6 | blockchain.com/charts/utxo-count API (`raw/utxo_count_blockchaininfo.json`) | UTXO count |
| S7 | blockchair.com/bitcoin/stats (`raw/blockchair_stats.json`) | tx/day, price, supply |
| S8 | mempool.space research "UTXO Set Report" (block 892,385, 2025-04-14; copy in `raw/mempool_utxo_report_fetch.md`) | value-band distribution |
| S9 | mempool.space `/api/v1/fees/recommended` (`raw/mempool_fees.json`) | current feerates (fastestFee = 3 sat/vB — quiet mempool) |

⚠️ Integrity note: two `ledger.json`-style files and benchmark outputs appeared in `raw/` **not written by this agent** (a concurrent agent shares the directory). They are quarantined in `raw/_NOT_MINE_concurrent_writer/` and are **not cited** anywhere in this report.

---

## 2. Part (a): witness bytes and vbytes

### 2.1 Construction (every step; `scripts/sizes.py` → `raw/sizes.txt`)

Frame, 1-in → 1-P2MR-out (identical for all types):
```
nVersion 4 + marker+flag 2 + vin count 1 + prevout 36 + scriptLen 1 + nSequence 4
+ vout count 1 + value 8 + spkLen 1 + spk 34 + nLockTime 4
= 96 bytes non-witness  →  base weight = 96 × 4 = 384 WU
```
(For reference the same frame with P2TR spk is also 96 B, so P2TR key-path spend = 384 + 66 = 450 WU = 112.5 → **113 vB**.)

Control block (BIP-360, depth-1 leaf — depth-0 is anyone-can-spend so real leaves sit at m ≥ 1):
```
control = 1 (control byte) + 32×1 (merkle path) = 33 bytes
```
Witness overhead: 1 byte varint count + 1 byte length per item.

| Type | Witness items | Arithmetic | Witness bytes |
|---|---|---|---|
| k1 Schnorr | sig, script, ctl | 1+3 + 64 + 34 + 33 | **135** |
| P-521 ECDSA (fixed r‖s) | sig, script, ctl | 1+3 + 132 + 69 + 33 | **238** |
| P-521 ECDSA (DER max) | sig, script, ctl | 1+3 + 141 + 69 + 33 | **247** |
| P-521+k1 hybrid | sig521, sigk1, script, ctl | 1+4 + 132+64 + 103 + 33 | **337** |
| SHRINCS stateful (548) | sig, script, ctl | 1+3 + 548 + 50 + 33 | **635** |
| SHRINCS stateless (5777) | sig, script, ctl | 1+3 + 5777 + 50 + 33 | **5864** |

Scripts: k1 `<32B key> OP_CHECKSIG` = 34 B; P-521 `<67B key> OP_CHECKSIG` = 69 B; hybrid `<67B key> OP_CHECKSIGVERIFY <32B key> OP_CHECKSIG` = 103 B; SHRINCS `<48B key> OP_CHECKSHRINCS` = 50 B (k1 script even with hash-type byte stays 34 B; sighash byte omitted = default, per BIP-342).

P-521 DER statistics (exact computation over uniform r,s ∈ [1,n), n = curve order): E[INT] = 67.498 B each → **E[DER] = 138.00 B**, max = 141 B (0x30 0x81 0x86 ‖ 0x02 0x43 + pad + 66B ×2), min 137 B. So "DER ~137–139" in the task brief is the common range; 141 is the true worst case.

Weight→vB conversion (witness fraction shown; ceil per BIP-141):

| Type | weight WU | arithmetic | vbytes |
|---|---|---|---|
| k1 | 384+135 = 519 | ceil(129.75), frac .75 | **130** |
| P-521 fixed | 384+238 = 622 | ceil(155.50), frac .50 | **156** |
| P-521 DER max | 384+247 = 631 | ceil(157.75), frac .75 | **158** |
| hybrid | 384+337 = 721 | ceil(180.25), frac .25 | **181** |
| SHRINCS stateful | 384+635 = 1019 | ceil(254.75), frac .75 | **255** |
| SHRINCS stateless | 384+5864 = 6248 | ceil(1562.00), frac .00 | **1562** |

Validation: computed k1 witness 135 B **matches BIP-360's own canonical example** (S2 §Transaction Size and Fees).

### 2.2 The three ratio bases (`raw/sizes.txt` §F)

**Basis 1 — sig+key payload bytes:**

| Type | sig+key | vs k1 (96 B) | vs P-521 (199 B) |
|---|---|---|---|
| k1 | 64+32 = 96 | 1.00× | 0.48× |
| P-521 fixed | 132+67 = 199 | **2.07×** | 1.00× |
| P-521 DER max | 141+67 = 208 | 2.17× | 1.05× |
| hybrid | 196+99 = 295 | **3.07×** | 1.48× |
| SHRINCS stateful | 548+48 = 596 | 6.21× | 2.99× |
| SHRINCS stateless | 5777+48 = 5825 | **60.7×** | **29.3×** |

Maxwell ratio checks on basis 1: 521r/k1 = 199/96 = **2.073** (claim 2 ✓), hybrid/k1 = 295/96 = **3.073** (claim 3 ✓), stateless/521r = 5825/199 = **29.27** (claim ~29 ✓), stateless/hybrid = 5825/295 = **19.75** (claim 20 ✓). With the DER variant for P-521: stateless/DER-521 = 5825/208 = 28.01 (still ~29 with DER-expected 138: 5825/205 = 28.4).

**Basis 2 — full 1-in-1-out leaf spend vbytes:**

| Type | vB | vs k1 | vs P-521 |
|---|---|---|---|
| k1 | 130 | 1.00× | 0.83× |
| P-521 | 156 | 1.20× | 1.00× |
| hybrid | 181 | 1.39× | 1.16× |
| SHRINCS stateful | 255 | 1.96× | 1.63× |
| SHRINCS stateless | 1562 | **12.02×** | **10.01×** |

**Basis 3 — marginal block space per migrated output** (batched migration: input frame 41 B→41 vB + witness/4 + new P2MR output 43 B→43 vB):

| Type | marginal vB | vs k1 | vs P-521 |
|---|---|---|---|
| k1 | 117.75 | 1.00× | 0.82× |
| P-521 | 143.50 | 1.22× | 1.00× |
| hybrid | 168.25 | 1.43× | 1.17× |
| SHRINCS stateful | 242.75 | 2.06× | 1.69× |
| SHRINCS stateless | 1550.00 | **13.16×** | **10.80×** |

Interpretation: Maxwell's 2/3/29/20 are exact **only on basis 1** (sig+key bytes). On actual spend sizes the stateless-vs-521r gap compresses to **10–13×** because the 96 B frame is common to all types — Maxwell's numbers compare payloads, not transaction costs. Conversely SHRINCS-stateful vs 521r is 3.0× on basis 1 but only 1.6–1.7× per spend.

### 2.3 Cross-reference
Jonas Nick's bitcoindev mailing-list post compares "P2MR + SHRINCS (stateless): 178 non-witness + 5857×2 witness bytes" — 5857 vs our 5864 (their script framing differs slightly); independent support for the ~5.8 kB stateless witness.

---

## 3. Part (b): capacity / days-to-migrate

**UTXO count (cited):** blockchain.com charts API, series "Number of Unspent Transaction Outputs", last sample **x = 1,796,796,863 → y = 162,652,733** (epoch decodes to 2026-12-09 06:14 UTC; chart pulled 2026-12-12). URL: `https://www.blockchain.com/explorer/charts/utxo-count` (API: `api.blockchain.info/charts/utxo-count`). Cross-checks same day: blockchair `outputs` 4.05 B cumulative, blocks 979,767; mempool.space research snapshot had 173.2 M at 2025-04-14.

Other inputs: 382,897 tx/24h (blockchair, 2026-12-12); 144 blocks/day × 4 M WU = 576 M WU/day; supply 20,124,243 BTC (→ mean UTXO 12.37 M sats ≈ $5,882 at $47,542/BTC).

**High-volume vs normal traffic:** no authoritative public split of tx count by entity size exists. Baseline assumption: **h = 10% of ongoing txs are high-volume** (exchange/commercial; plausible for count, they dominate by value); sensitivities at 5% and 20%. Avg ongoing tx = 110 vB (assumed 1–2 in / 2–3 out mix) → ongoing traffic 42.1 M vB/day = 168.5 M WU/day = **29.2% of capacity** (consistent with today's quiet mempool, fastestFee 3 sat/vB).

### Model 1 — residual capacity (ongoing traffic switches sig type; migration spends themselves remain k1-signed 117.75 vB marginal):

| Mix | extra ongoing WU/day | migration budget | **days to migrate 162.65 M UTXOs** |
|---|---|---|---|
| 1. Hashcover-only, h=10% high-volume on **stateless SHRINCS** | +222.0 M (total 67.8% of cap) | 185.5 M WU/day (32.2%) | **413 d (1.13 yr)** |
| 2. **P-521** available (h=10% on P-521) | +6.6 M (30.4%) | 400.9 M (69.6%) | **191 d (0.52 yr)** |
| 3. **hybrid** (h=10% on hybrid) | +10.4 M (31.1%) | 397.1 M (68.9%) | **193 d (0.53 yr)** |

→ MIX1/MIX2 = **2.16× slower**, MIX1/MIX3 = 2.14×. Sensitivity: h=5% → 1.36×; **h=20% → MIX1 exceeds total capacity (106.3% of cap): migration stalls entirely — ratio effectively unbounded/∞**. The *20×* figure does not appear in this model: the slowdown saturates near 2× at feasible h, then goes to ∞ only when ongoing demand alone exceeds the block limit.

### Model 2 — strict throughput (migration txs themselves pay the new sig's size):

Whole-set demand: k1 76.6 G WU · P-521 93.4 G · hybrid 109.5 G · **stateless 1008.5 G WU**. Days at fixed block-space shares:

| Share of capacity | k1 | P-521 | hybrid | stateless | stateless/P-521 |
|---|---|---|---|---|---|
| 10% (57.6 M WU/d) | 1,330 d | 1,621 d | 1,900 d | **17,508 d (48 yr)** | **10.80×** |
| 25% | 532 d | 648 d | 760 d | **7,003 d (19 yr)** | 10.80× |
| 50% | 266 d | 324 d | 380 d | **3,502 d (9.6 yr)** | 10.80× |
| 100% | 133 d | 162 d | 190 d | **1,751 d (4.8 yr)** | 10.80× |

**Verdict on "20× slower":** the *size* ratios (29×, 20×) are sig+key payload ratios and hold (basis 1); the *migration-speed* consequence ("20 times slower") **does not reproduce on either model**: 10.8× if every migration itself uses stateless SHRINCS (Model 2), and only ~2× (→∞ at h≥20%) in the residual model where migration spends stay k1-sized. Maxwell's 20× implicitly assumes migration traffic *and* high-volume ongoing traffic both scale with the signature ratio in a regime near capacity saturation — directionally right that capacity is the binding constraint, quantitatively an overstatement on these bases.

### Fee pressure (`raw/capacity.txt`)
Fee per migrated UTXO at 10/50/200 sat/vB (marginal vB): k1 1,178/5,888/23,550 sats · P-521 1,435/7,175/28,700 · hybrid 1,683/8,413/33,650 · stateful 2,428/12,138/48,550 · **stateless 15,500/77,500/310,000 sats**. Network-wide: migrating at 25% of capacity at 50 sat/vB ≈ $856k/day total fees paid by migrants (any sig type — set by the feerate, not the sig size). Stateless-specific harm is per-UTXO: the 310,000-sat fee at 200 sat/vB is 2.51% of the *mean* UTXO (12.37 M sats ≈ $5,882) but the UTXO set is dust-dominated — the fee exceeds the value of ~82% of all UTXOs, vs ~67% for k1 (§4).

---

## 4. Part (c): small outputs — dust thresholds and stranded UTXOs

Threshold definition: minimum output value V such that migration fee ≤ V, i.e. **V* = ceil(marginal vB × feerate)**; full-tx variant in parentheses. Distribution: mempool.space research UTXO Set Report, snapshot block 892,385 (2025-04-14), 173,190,861 UTXOs; **method: uniform-count interpolation within the straddling band** (labeled assumption; bands are wide, so interpolated counts carry band-width uncertainty). Scaled variant ×0.9392 to the 2026-12-11 live count shown in `raw/dust.txt`.

| Type | 10 sat/vB | 50 sat/vB | 200 sat/vB |
|---|---|---|---|
| k1 Schnorr | 1,178 sats ($0.56) | 5,888 ($2.80) | 23,550 ($11.20) |
| P-521 fixed | 1,435 ($0.68) | 7,175 ($3.41) | 28,700 ($13.64) |
| P-521 DER | 1,458 ($0.69) | 7,288 ($3.46) | 29,150 ($13.86) |
| hybrid | 1,683 ($0.80) | 8,413 ($4.00) | 33,650 ($16.00) |
| SHRINCS stateful | 2,428 ($1.15) | 12,138 ($5.77) | 48,550 ($23.08) |
| **SHRINCS stateless** | **15,500 ($7.37)** | **77,500 ($36.85)** | **310,000 ($147.38)** |

Stranded UTXOs (fee > output value), snapshot counts (percent of set), value in BTC:

| Type | @10 | @50 | @200 |
|---|---|---|---|
| k1 | 85.5 M (49.4%) · 437 BTC | 97.8 M (56.5%) · 902 BTC | 112.8 M (65.1%) · 2,865 BTC |
| P-521 | 86.2 M (49.8%) · 462 BTC | 101.2 M (58.4%) · 1,030 BTC | 114.4 M (66.1%) · 3,457 BTC |
| hybrid | 86.9 M (50.2%) · 487 BTC | 104.4 M (60.3%) · 1,152 BTC | 116.0 M (67.0%) · 4,025 BTC |
| SHRINCS stateful | 88.8 M (51.3%) · 560 BTC | 109.2 M (63.1%) · 1,555 BTC | 120.6 M (69.6%) · 5,736 BTC |
| **SHRINCS stateless** | **110.3 M (63.7%) · 1,941 BTC** | **129.7 M (74.9%) · 9,061 BTC** | **141.3 M (81.6%) · 27,798 BTC ($1.32 B)** |

At 50 sat/vB, stateless strands **1.33×** the UTXO count of k1 but **10.0×** the value (9,061 vs 902 BTC), because the extra stranded layer sits higher in the value distribution (the 77.5k-sat threshold cuts through the 10k–1M-sat bands). This is precisely Maxwell's "$20 output with a $20 fee is just as gone" mechanism, quantified: on Hashcover-only, a 200 sat/vB fee spike strands 141.3 M UTXOs (27,798 BTC ≈ $1.32 B) vs 116.0 M (4,025 BTC ≈ $191 M) with P-521/k1 hybrids — **+21.9% stranded count and 6.9× stranded value** at the same feerate.

---

## 5. Final summary table

| Sig type | witness B | spend vB | marginal vB | ratio vs k1 (sig+key / spend / marginal) | ratio vs P-521 (sig+key) | dust @50 | stranded @50 |
|---|---|---|---|---|---|---|---|
| k1 Schnorr | 135 | 130 | 117.75 | 1.00 / 1.00 / 1.00 | 0.48 | 5,888 sats | 97.8 M · 902 BTC |
| P-521 (fixed) | 238 | 156 | 143.50 | **2.07** / 1.20 / 1.22 | 1.00 | 7,175 | 101.2 M · 1,030 BTC |
| P-521 (DER 141) | 247 | 158 | 145.75 | 2.17 / 1.22 / 1.24 | 1.05 | 7,288 | 101.5 M · 1,041 BTC |
| P-521+k1 hybrid | 337 | 181 | 168.25 | **3.07** / 1.39 / 1.43 | 1.48 | 8,413 | 104.4 M · 1,152 BTC |
| SHRINCS stateful | 635 | 255 | 242.75 | 6.21 / 1.96 / 2.06 | 2.99 | 12,138 | 109.2 M · 1,555 BTC |
| SHRINCS stateless | 5864 | 1562 | 1550.00 | **60.7 / 12.02 / 13.16** | **29.27** | 77,500 | 129.7 M · 9,061 BTC |

Days-to-migrate (residual model, h=10%): **Mix 1 (no P-521) 413 d · Mix 2 (P-521) 191 d · Mix 3 (hybrid) 193 d**; strict-throughput model @25% share: 532 / 648 / 760 / **7,003 d (stateless)**.

## VERDICT-BASIS

| Maxwell claim | Holds? | Basis |
|---|---|---|
| "521r is only twice the size of k1" | **Holds exactly-ish: 2.07×** | sig+key bytes (199 vs 96). On full-spend vB it's only 1.20×. |
| "or 3x if hybrided with it" | **Holds: 3.07×** | sig+key (295 vs 96); 1.39× per full spend. |
| "Stateless shrincs ~29× larger than 521r" | **Holds: 29.27×** | sig+key (5825 vs 199). Only **10.0×** on full-spend vB, **13.2×** marginal. |
| "or 20× larger than a 521r/k1 hybrid" | **Holds: 19.75×** | sig+key (5825 vs 295). 8.6× per spend, 9.2× marginal. |
| "Completing migration 20× slower" (no P-521) | **Fails as stated on these bases** | Residual model: 2.16× at h=10% (1.36× at 5%, ∞/stall at 20%). Strict-throughput: 10.8× (stateless vs P-521 whole-set demand). 20× is reached on **no** modeled basis; closest is stateless-vs-k1 sig+key (60.7×) applied to a saturated block. |
| Small-output mechanism ("$20 fee eats a $20 output") | **Holds and is large** | Stateless @200 sat/vB strands 141.3 M UTXOs / 27,798 BTC vs 116.0 M / 4,025 BTC with hybrids. |

Net: Maxwell's **size ratios are accurate payload arithmetic** (all four within ±4% on sig+key bytes); his **"20× slower migration" is not supported** — the slowdown from omitting P-521 is model-dependent (≈2× residual, ≈10.8× strict-throughput), though the *qualitative* capacity claim survives: at h≥20% high-volume traffic on stateless SHRINCS, ongoing demand alone exceeds total block capacity and migration stalls. His hybrid/k1 "3×" also understates hybrid's per-spend cost (1.4×), which strengthens rather than weakens his argument for including it.
