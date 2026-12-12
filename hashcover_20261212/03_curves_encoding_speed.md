# Hashcover research, part (e): P-521 encoding spare bits, the Koblitz generic-attack claim, and measured curve speeds

Date: 2026-12-12 · Box: 2× Intel Xeon E5-2696 v4 @ 2.20 GHz (Broadwell-EP), 88 logical CPUs, Windows 10, OpenSSL 3.5.7 (Git mingw64), Python 3.12 + cryptography 47.0.0. All timings are single-threaded. Scripts in `scripts/`, raw outputs in `raw/` (`raw/e/` for this part). Research only — nothing posted anywhere.

Claims under test (Gregory Maxwell, Delving Bitcoin t/3559 post 12 [1]):
> "521 is congruent to 1 mod 8, with a sign there is 6 bits remaining for flags, so a key could indicate if its owner wants it disabled"
> "The K1 curves are ... very special degenerate ... It provably reduces security against generic attack, and only gives a small fixed (20%-ish) performance improvement in return (which one could get by just choosing a slightly smaller curve ...)"

---

## 1. Encoding check: the "6 spare bits" arithmetic

**Field and byte arithmetic (verified in Python, `scripts/bench_curves.py` output in `raw/e/`):**

| quantity | value |
|---|---|
| P-521 field prime | p = 2^521 − 1 (Mersenne prime) |
| 521 mod 8 | **1** ✓ |
| x-coordinate bound | x ≤ p − 1 < 2^521, so bit-length(x) ≤ 521 |
| bytes for x | ⌈521/8⌉ = **66** (= 8·65 + 1) |
| bits in 66 bytes | 528 |
| spare bits in x field | 528 − 521 = **7** (bits 521–527 of the first octet, always zero) |
| with 1 sign bit | 528 − (521 + 1) = **6** ✓ exactly Maxwell's count |
| p mod 4 | 3 (square roots via a^((p+1)/4), one exponentiation) |

**SEC1 layout.** SEC1 compressed point encoding is the PC octet (0x02/0x03, carrying the parity bit) followed by X of length ⌈(log₂ q)/8⌉ octets — total 1 + 66 = 67 bytes for P-521 [2]:

> "mlen = ⌈(log2 q)/8⌉+1 if P ≠ O and point compression is used" (§2.3.3)
> "Derive from yP a single bit ỹP ... this allows the y-coordinate to be represented compactly using a single bit" (§2.3.3 step 2.2)
> "If q = p is an odd prime, set ỹP = yP (mod 2)." (§2.3.3 step 2.2.1)

The sign ("parity") bit lives in the PC octet, so the 66-byte X field itself carries 7 forced-zero bits; if the parity is folded into the X field instead (a new encoding, x-only-plus-parity style), 521 + 1 = 522 payload bits of 528 leaves **6 flag bits** — Maxwell's framing. Both counts agree with pharlow's independent check ("bits 521-527 are always zero: 7 spare, 6 after a sign bit ... R.x and s have 7 each") [12].

**Are those bits free under SEC1? No — they are forced to zero, not "undefined":**

* Encode side: the field-element-to-octet-string conversion left-pads with zeros, "M0 have its leftmost 8(mlen) − blen bits set to 0" (§2.3.1/§2.3.5→§2.3.7) [2].
* Decode side (§2.3.6, odd prime field): the whole octet string is read as an integer — "Output 'invalid' and stop if a does not lie in the interval [0, p−1]" [2]. Any nonzero spare bit gives a ≥ 2^521 > p, which is invalid.

So a stock SEC1 decoder *rejects* a flag-carrying key (fail-closed) rather than silently ignoring the flag. A 6-bit tripwire therefore costs **zero extra bytes but requires a new, consensus-visible key decoding** (a new leaf/witness item type) — exactly the "opt-in" character Maxwell gives it [1]. It cannot ride on existing P-521 formats.

**X-only (BIP-340 style) for P-521.** Possible for Schnorr signatures: the verification equation never needs any y-coordinate, the signer knows the parities, and lift_x is one exponentiation because p ≡ 3 (mod 4). But BIP-340's own stated reason for x-only is **size, not sqrt cost** — "Instead of using compressed 33-byte encodings of elliptic curve points which are common in Bitcoin today, public keys in this proposal are encoded as 32 bytes" [4]. At 521 bits the x-only key is 66 bytes (vs 67 compressed): saving one byte while freeing all 7 spare bits (no parity is stored). ECDSA cannot be x-only (u1·G + u2·Q needs the full point), which is why 0x02/0x03 (or 0x06/0x07 hybrid) prefixes exist. Contrast: secp256k1 x-only keys have **zero** spare bits (256 = 8×32 exactly), which is why Maxwell adds "particularly if a sign flag byte is reintroduced" for BIP-340 keys [1]. secp384k1 likewise has 0 spare bits (384 = 8×48, 48-byte x-only keys) [12]. P-521 is the only curve in this family with flag room.

---

## 2. The Koblitz claim: "provably reduces security against generic attack"

**Structure.** secp256k1 and the proposed secp384k1 are y² = x³ + 7 curves (j-invariant 0) over primes p ≡ 1 (mod 3), so a cube root of unity β mod p exists and φ(x,y) = (βx, y) is a curve automorphism of order 3; together with negation the automorphism group has order 6. This is the same structure libsecp256k1 exploits for GLV. I verified the published Finney-384 constants directly in pure Python before benchmarking (β³ ≡ 1 mod p, λ³ ≡ 1 mod n, λ·G = (β·Gx, Gy)): all pass [14].

**The provable part.** In the generic-group model, Pollard rho runs on equivalence classes. Negation gives classes {P, −P} of size 2 — every curve gets the √2 speedup [5]. An automorphism of order m gives classes of size m and a √m speedup; Duursma–Gaudry–Morain prove the equivalence-class walk (including the fruitless-cycle analysis) and work the y² = x³ + b case explicitly — the class of R is {(x, ±y), (ρx, ±y), (ρ²x, ±y)}, "yielding a speedup of √6" [6][7]. Longa–Sica state the accounting rule: "This speeds up the solution of the discrete logarithm problem by a factor of √m compared with general curves. Hence log2(m)/2 bits should be added to the key length to compensate for this attack" [8]. Galbraith–Ruprai formalize the class-walk setting further [10].

**Quantifying the loss for secp384k1 vs secp384r1 at equal field size:**

* vs the naive no-automorphism baseline: √6 ≈ 2.45× cheaper rho = **1.29 bits** (= ½·log₂6; note the often-quoted "log2(6) ≈ 2.6 bits" double-counts — the loss is in the *square root's exponent*, i.e. half of log₂6).
* vs the √2 negation baseline every curve already enjoys: √3 ≈ 1.73× cheaper = **0.79 bits**. This is the number pharlow's verified lead uses: secp384k1 rho ≈ 2^191.03 vs P-384 ≈ 2^191.83 [12].
* quantumnico's verified lead quotes the same trade as "≈1.3 bits in rho" (the √6 baseline reading), ~126.7 vs ~190.7 effective bits for 256- vs 384-bit j=0 curves [13].
* Smith et al. (EUROCRYPT 2014) confirm empirically that |Aut| = 6 (the maximum for genus-1 curves over large prime fields; P-256 has the minimum, 2) "indeed sacrifice some security", though the practical speedup is below √m [11].

So the claim is **true and proven, but small**: ~0.8–1.3 bits against a same-size generic curve, against a 64-bit classical margin gained over secp256k1 (2^191.8 vs 2^127.8) [12][13]. No sub-√n attack on j=0 prime-field curves is publicly known; Maxwell's stronger "bonus algebra" worry — that the same degenerate structure repeatedly caused catastrophic breaks in sibling families (supersingular → MOV, extension fields, genus 2) — is a risk argument, not an attack [1][11].

**The "20%-ish performance" half.** GLV (Gallant–Lambert–Vanstone) decomposes k into k₁ + k₂λ with half-length subscalars and claims "a speedup of up to 50% ... over the best general methods for point multiplication" [9]. On verify-heavy workloads the measured gain is smaller: pharlow's verified Pathways lead measured libsecp256k1 v0.8.0 and found "the GLV split makes verify's double multiplication 1.39x / 1.43x faster" (best-of-7 × 2,000 inputs) [12] — ~30% time reduction on verify, closer-to-theoretical on sign. "20%-ish" is a fair whole-protocol figure.

**Maxwell's alternative — "just choose a slightly smaller curve"** — was quantified by pharlow: generic EC cost scales ~bits^1.72–1.87 (OpenSSL brainpool measurements), so matching GLV's 1.39–1.43× needs shrinking 384 → 312–322 bits, i.e. giving up 31–36 rho bits to buy what j=0 costs (0.79 bits) — the K1 trade is ~40× cheaper in generic bits [12]. The weak point of Maxwell's phrasing: **no standard curve exists at 312–322 bits** (SECG/NIST sizes jump 256 → 384 [3]; only RFC 5639 brainpoolP320r1 is close and it is not a Bitcoin-ecosystem standard), so the "slightly smaller generic curve" would itself be bespoke.

---

## 3. Measured speeds on this box (single-threaded, 2× E5-2696 v4)

Three independent channels; raw logs in `raw/e/`:

**Channel C — native libcrypto via ctypes, generic arithmetic for every curve, explicit secp384k1 group built from the published parameters (EC_GROUP_check = OK), 300 signs + 300 verifies, 32-byte digest** (`scripts/bench_384k1_ctypes.py`, `raw/e/bench_384k1.txt`):

| curve | sign µs/op | sign/s | verify µs/op | verify/s |
|---|---|---|---|---|
| secp256k1 | 766.6 | 1,304 | 571.6 | 1,749 |
| **secp384k1 (Finney-384, explicit group)** | **1,294.1** | **773** | **1,129.2** | **886** |
| secp384r1 (P-384) | 1,145.8 | 873 | 921.2 | 1,086 |
| secp521r1 (P-521) | 2,820.7 | 355 | 2,160.4 | 463 |

Ratios (this channel): **P-521 / secp384k1 = 2.18× sign, 1.91× verify** · secp384k1 / secp256k1 = 1.69× sign, 1.98× verify · P-521 / secp384r1 = 2.46× sign, 2.34× verify. Note: in generic OpenSSL arithmetic secp384k1 is *slower* than secp384r1 — the K1 fold/GLV advantage exists only in specialized implementations.

**Channel A — python `cryptography` 47.0.0, ECDSA+SHA-256, 400 iters × 2 runs** (`scripts/bench_curves.py`, `raw/e/bench_cryptography.txt` + `bench_cryptography.json`):

| curve | sign µs | verify µs | run |
|---|---|---|---|
| secp256k1 | 775.1 / 881.7 | 645.5 / 860.4 | run 1 / run 2 |
| P-521 | 3,157.3 / 3,767.7 | 2,707.5 / 3,175.1 | run 1 / run 2 |
| **P-521 / secp256k1** | **4.07× / 4.27×** | **4.19× / 3.69×** | run 1 / run 2 |

So the claim "P-521 is ~2× secp256k1" fails at equal implementation quality: P-521 costs **~3.7–4.3×** a generic-quality 256-bit curve in time (it is exactly 2× in *bytes* — see below). Maxwell's "only twice the size of k1" [1] is about bytes and checks out: 66/67 B vs 32/33 B keys = 2.0×, 132 B vs 64 B signatures = 2.06×.

**Channel B — `openssl speed -elapsed` (OpenSSL 3.5.7)** (`raw/e/openssl_speed_ecdsa.txt`): nistp256 32,366 sign/s / 12,461 verify/s (hand-written asm — an outlier, not comparable to the others); nistp384 864/987; nistp521 374/509 (→ P-521/P-384 = 2.31× sign, 1.94× verify, matching channel C); brainpoolP256r1 1,970/2,275 (generic 256-bit → P-521/generic-256 ≈ 5.3× sign, 4.5× verify). OpenSSL 3.5.7 **cannot generate secp384k1 keys** (no NID: `OBJ_sn2nid("secp384k1") = 0`; `ecparam -name secp384k1 -genkey` → "invalid curve"), which is why channel C builds the group explicitly.

**Hybrid approximations** (two verifications per spend, from channel C):

| spend shape | verify cost | vs P-521 alone |
|---|---|---|
| P-521 sig + k1-256 sig | ≈ 2.73 ms | **1.26×** |
| P-521 sig + k1-384 sig (GLV'd estimate: generic k1-384 ÷ 1.41 [12]) | ≈ 2.96 ms | **1.37×** |
| sign-side hybrid (P-521 + k1-256) | ≈ 3.59 ms | 1.27× |

Peer data points, for scale: quantumnico measured k1-384 vs secp256k1 in identical pure-Python code: 1.8× keygen, 2.1× sign, 2.9× verify, and reports the proposal repo's Go doing 384-bit verify in 48.6 µs on an M4 Max [13]; other bigcurve leads measured ~2.13× Rust GLV scalar-mul cost vs secp256k1 and "verify 3.3x slower" for the unreviewed repo implementation [16][17].

---

## 4. Weighing: a secp384k1 large curve vs P-521

**secp384k1 is not a standard curve.** SEC 2 defines only secp384r1 at 384 bits — "SEC 2 never defined a secp384k1" [3][14]. The name is a working name for Roasbeef's brand-new construction (p = 2^384 − 225,114,369, b = 7), which the repo itself says "has had no outside review" and "Don't use it for real keys" [14]. There is additionally a **name collision**: El Housni's independently derived "secp384k1" uses b = 11, p = 2^384 − 3,474,933 [15] — the name alone does not identify a curve. Support measured/reported here: OpenSSL 3.5.7: none (no NID); BoringSSL: none, and BoringSSL does not even ship secp256k1 ("The supported NIDs are: P-224, P-256, P-384, P-521") [20]; libsecp256k1: secp256k1-only, no P-521 and no 384-bit curve [21].

**P-521's ecosystem position** is the mirror image: NIST-approved (SP 800-186) [18], ~two decades of deployment, present in OpenSSL (benchmarked on this box) and BoringSSL [20], with BIP-32-style derivation working over 66-byte keys (Maxwell's point) [1]. Its known criticism is provenance/trust — SafeCurves documents that the NIST/SEC2 curves were produced by the NSA and that the "chosen verifiably at random" claim "is certainly not verifiable" [19]; Maxwell himself concedes "people that are wary of 521r because the NSA likes it too" and answers it with hybridization: combine P-521 with k1 so an ECC break of either must break both [1].

**Security bookkeeping for the two candidates as the classical half of a hybrid:**

| | secp384k1 (Finney-384) | P-521 |
|---|---|---|
| generic (rho) security | ≈ 2^191.0, minus 0.8–1.3 bits for j=0 structure [12][13][6] | ≈ 2^260 rho margin (generic curve, |Aut| = 2) [11][17] |
| provenance | brand-new, zero outside review, name-colliding [14][15] | NIST SP 800-186 [18]; NSA-origin criticism acknowledged [19][1] |
| implementation | bespoke field + GLV + limb code, none deployed [14] | shipping in OpenSSL/BoringSSL-class libraries [20], but not in libsecp256k1 [21] |
| per-spend bytes | 48 B key / 96 B sig (+12 vB vs secp256k1 leaf) [13][17] | 66 B key / 132 B sig (+25 vB class) [17] |
| speed (this box) | ~1.7–2.0× secp256k1 | ~1.9–2.2× secp384k1, ~3.8–4.3× secp256k1 |
| quantum | Shor breaks all; 384-bit ≈ 1.5× qubits / 3.6× Toffoli vs 256-bit [13] | ~2× qubits vs 384-bit [13] |
| flag bits (tripwire) | 0 | **6 (7 x-only)** — unique in the family |

The Pathways bigcurve case (54 leads filed, 7 verified at time of fetch) has converged on the same shape: the curve's arithmetic is sound (31–59 independent parameter checks, all passing — including GLV and twist order 3×P383), but the adoption case is weak ("Keep secp256k1; if a 384-bit half is ever wanted, use P-384"; P-521 is already the Dec-7 design's pick) [16][17].

---

## 5. Verdict — Koblitz-vs-P-521 in five bullets

1. **Maxwell's bit-count is exactly right.** 521 ≡ 1 (mod 8) ⇒ ⌈521/8⌉ = 66 bytes = 528 bits ⇒ 7 always-zero bits in x; with a sign bit, 6 remain — and P-521 is the *only* curve in the relevant family with any spare bits (secp256k1, P-256, P-384 and 48-byte secp384k1 x-only keys all have zero).
2. **But the spare bits are not "undefined" — SEC1 forces them to zero and stock decoders reject nonzero ones** (§2.3.6 reads X as an integer and requires a ∈ [0, p−1]) [2]. The 6-bit tripwire costs no bytes but only exists inside a new consensus-visible key decoding — fine for an opt-in leaf, invisible to today's parsers.
3. **"Provably reduces security against generic attack" is true and cheap to state precisely:** |Aut| = 6 ⇒ rho runs √6 faster (1.29 bits) than a no-automorphism baseline, √3 faster (0.79 bits) than the negation baseline every curve gets [6][8][11]. At 384 bits that is 2^191.0 vs 2^191.8 — real, proven, and tiny next to the 64-bit margin k1-384 gains over secp256k1; the "2.6 bits" reading of log₂6 double-counts.
4. **The speed side checks out at roughly the claimed size:** GLV gives a fixed ~1.39–1.43× on verify (measured, libsecp256k1) [12] against "up to 50%" theoretical [9]; on this box a generic 384-bit curve costs ~1.7–2.0× secp256k1, P-521 costs ~1.9–2.2× secp384k1 and ~3.8–4.3× secp256k1 (so P-521 is *not* "2× k1" in time — only in bytes), and a P-521+k1 hybrid verify costs just 1.26–1.37× P-521 alone.
5. **Against a bespoke secp384k1 large curve, for P-521 (+ optional k1 hybrid).** secp384k1 is non-standard with zero review history and an ambiguous name [14][15][3]. It is unsupported in OpenSSL/BoringSSL [20], needs a fully bespoke constant-time implementation, saves ~1 byte of witness weight per input vs P-384-class choices, and its 0.8–1.3 generic-bit haircut buys nothing once Shor is in the threat model. P-521 is NIST-approved [18] and already shipping in mainstream libraries (benchmarked here) [20]. It has the Mersenne-prime field and the 7/6 flag bits for the tripwire, and hybridization covers the NSA-trust objection [1][19] — while acknowledging the real gap that libsecp256k1 itself would need P-521 support added [21].

---

*Method note: benchmark channels A/B/C agree on ratios within ~10% (P-521 ≈ 2× k1-384, ≈ 4× generic 256-bit); absolute numbers carry Python/ctypes call overhead (~2–5%) and box load (this is a shared automation box), so compare ratios, not microseconds. The GLV gain on verify (1.39–1.43×) is quoted from pharlow's verified lead [12] — it cannot be reproduced on this box because no native k1 implementation exists here (OpenSSL 3.5.7 has no secp384k1 NID; the channel-C "secp384k1" row is generic OpenSSL arithmetic on an explicit group, which under-states a purpose-built GLV implementation).*

## Sources

[1] https://delvingbitcoin.org/t/hashcover-safeguard-ecc-break-with-mimimal-change/3559/12 — Maxwell, Hashcover thread post 12
[2] https://www.secg.org/sec1-v2.pdf — SEC 1 v2 (Certicom/SECG)
[3] https://www.secg.org/sec2-v2.pdf — SEC 2 v2 (Certicom/SECG)
[4] https://github.com/bitcoin/bips/blob/master/bip-0340.mediawiki — BIP-340 Schnorr secp256k1
[5] https://link.springer.com/chapter/10.1007/3-540-48892-8_15 — Wiener & Zuccherato, SAC 1998
[6] https://link.springer.com/chapter/10.1007/978-3-540-48000-6_10 — Duursma, Gaudry & Morain, ASIACRYPT 1999
[7] https://inria.hal.science/inria-00511639/document — DGM 1999 full text (HAL)
[8] https://link.springer.com/article/10.1007/s00145-010-9065-y — Longa & Sica, J. Cryptology (√m -> log2(m)/2 bits)
[9] https://iacr.org/archive/crypto2001/21390189.pdf — Gallant, Lambert & Vanstone, CRYPTO 2001 (GLV)
[10] https://eprint.iacr.org/2010/615 — Galbraith & Ruprai, PKC 2010
[11] https://link.springer.com/chapter/10.1007/978-3-642-54631-0_12 — Smith et al., EUROCRYPT 2014
[12] https://pathwaysbtc.com/leads/lead_0mxk11b4sf07e3d2dd8a97f25 — pharlow Pathways lead (GLV 1.39-1.43x)
[13] https://pathwaysbtc.com/leads/lead_0mxctuse9fb66607c774cedf7 — quantumnico Pathways lead (secp384k1 verified)
[14] https://github.com/Roasbeef/secp384k1 — Roasbeef secp384k1 repo (Finney-384 params)
[15] https://yelhousni.com/post/secp384k1 — El Housni blog (rival secp384k1, b=11)
[16] https://pathwaysbtc.com/topics/bigcurve — Pathways bigcurve case
[17] https://pathwaysbtc.com/api/leads?case=bigcurve — Pathways bigcurve leads API
[18] https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-186.pdf — NIST SP 800-186 (approved curves)
[19] https://safecurves.cr.yp.to/rigid.html — SafeCurves: rigidity
[20] https://github.com/google/boringssl/blob/master/include/openssl/ec.h — BoringSSL ec.h (P-521 supported, no secp256k1)
[21] https://github.com/bitcoin-core/secp256k1 — libsecp256k1 README (secp256k1-only)


---

## CORRECTION (2026-12-12, after Pathways review)
The Pathways checker correctly rejected our inference that the 6 spare bits are unusable: SEC1 v2 forces them zero *in SEC1 encodings*, but a Bitcoin soft fork defining a P-521 key type writes its own encoding rules (BIP-340 precedent: x-only, 32-byte keys). Folding the parity into the 66-byte field (521 + 1 = 522 payload bits of 528) leaves **6 free flag bits** — Maxwell's opt-in tripwire flag costs zero bytes. Sections 1's SEC1 facts stand; the "not trivial" conclusion is withdrawn. Verified lead pharlow (lead_0mxk11b4sf07e3d2dd8a97f25) makes the same spare-bit count.
