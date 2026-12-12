#!/usr/bin/env python
# sizes.py -- witness bytes / vbytes for single-key P2MR leaf spends across 5 signature
# types, with every arithmetic step printed. Original arithmetic; sources cited in QUANT.md.
#
# Sources for constants:
#  [B360] BIP-360 draft v0.12.1 (bitcoin/bips bip-0360.mediawiki):
#         - P2MR = segwit v2, scriptPubKey = OP_2 OP_PUSHBYTES_32 <root> (34 bytes)
#         - control block = 1 + 32*m bytes (NO internal key, unlike P2TR's 33 + 32*m)
#         - depth-0 trees are anyone-can-spend -> real leaves sit at depth m>=1
#         - canonical depth-1 k1 witness example: 135 bytes
#  [B141] BIP-141 segwit: weight = base_size*3 + total_size; vbytes = ceil(weight/4)
#  [B342] BIP-342: tapscript x-only 32-byte secp256k1 keys, 64-byte BIP-340 sigs,
#         optional sighash byte (default omitted)
#  [SHR]  SHRINCS.md draft (github.com/SHRINCS/shrincs-bip, PR bitcoin/bips#2407):
#         public key 48 bytes; stateful signature 548..4619 bytes; stateless 5777 bytes
#         (indicator byte included; optional sighash byte per hashcover/delving 3567)
#  [SEC1] SEC1/NIST SP 800-186: P-521 field = 521 bits -> x-coord = 66 bytes;
#         compressed pubkey = 0x02/0x03 + x = 67 bytes; uncompressed = 1+2*66 = 133.
#         ECDSA r,s each <= 66 bytes (521-bit scalars): fixed r||s = 132 bytes.
from math import ceil

def sep(t): print("\n" + "=" * 78 + "\n" + t + "\n" + "=" * 78)

# ---------- primitive sizes ----------
K1_XONLY_KEY      = 32          # BIP-342 tapscript secp256k1 x-only key
K1_COMP_KEY       = 33          # SEC1 compressed secp256k1 key (33 = 1 + 32)
K1_SCHNORR_SIG    = 64          # BIP-340
P521_KEY_COMP     = 67          # 0x02/0x03 + 66-byte x  (SEC1)
P521_SIG_FIXED    = 132         # ECDSA fixed r||s, 66+66
SHRINCS_KEY       = 48          # pk_seed(16) + sl_root(16) + sf_root(16)  [SHR]
SHRINCS_SF_SIG    = 548         # stateful, depth-1 UXMSS minimum          [SHR]
SHRINCS_SL_SIG    = 5777        # stateless, always                        [SHR]

# P-521 ECDSA DER statistics: r,s uniform in [1,n), n ~= 2^521
P521_N = int("01FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
             "FA51868783BF2F966B7FCC0148F709A5D03BB5C9B8899C47AEBB6FB71E91386409", 16)
def expected_der_sig():
    # E[DER] = 3-byte SEQUENCE header (content 132..138 > 127 -> long form 0x30 0x81 LL)
    #          + E[INT(r)] + E[INT(s)], INT = 2 + content + P(lead 0x00)
    total_bits = 521
    e = 3.0
    for which in ("r", "s"):
        e_int = 0.0
        for b in range(1, 522):
            lo = 1 << (b - 1); hi = min(P521_N - 1, (1 << b) - 1)
            if lo > hi: continue
            p = (hi - lo + 1) / (P521_N - 1)
            c = (b + 7) // 8
            base = 1 << (8 * c - 1)
            p_pad = max(0, min(1, (hi - base + 1))) / (hi - lo + 1) if hi >= base else 0.0
            e_int += p * (2 + c + p_pad)
        e += e_int
        print(f"  E[INTEGER {which}] = {e_int:.3f} bytes")
    # max DER: r and s both 66-byte with top bit set -> INT = 2+67 = 69 each
    max_der = 3 + (2 + 67) + (2 + 67)
    min_der = 3 + (2 + 65) + (2 + 65)   # r,s < 2^513 (astronomically rare)
    return e, max_der, min_der

sep("A. P-521 ECDSA DER size statistics (521-bit scalars)")
e_der, max_der, min_der = expected_der_sig()
print(f"  E[full DER sig]      = {e_der:.2f} bytes")
print(f"  max DER sig          = {max_der} bytes  (r,s: 0x02 len=0x43 + 0x00 + 66B)")
print(f"  min DER sig          = {min_der} bytes  (theoretical)")
print(f"  fixed r||s           = {P521_SIG_FIXED} bytes")

# ---------- witness construction helpers ----------
def witness(items):
    """items: list of payload byte lists. Returns (witness_bytes, per-item detail).
    Witness serialization: 1 varint count + per item: 1-byte length (compact_size,
    all items here < 253) + payload."""
    n = len(items)
    overhead = 1 + n          # count varint + one length byte per item
    total = overhead + sum(len(i) for i in items)
    detail = " + ".join(f"{len(i)}" for i in items)
    print(f"    items: {n}, overhead: 1(count) + {n}(item lengths) = {overhead}")
    print(f"    witness bytes = {overhead} + ({detail}) = {total}")
    return total

def script_push_key_checksig(key_len, opcode_last=0xAC, extra=None):
    """<key push> OP_CHECKSIG[VERIFY] tapscript; returns script byte length."""
    parts = [1 + key_len]           # pushdata opcode + key
    if extra: parts.append(extra)
    parts.append(1)                 # final opcode
    s = sum(parts)
    print(f"    script = {' + '.join(map(str, parts))} = {s} bytes")
    return s

sep("B. Control block (depth-1 leaf; depth-0 is anyone-can-spend per BIP-360)")
CONTROL = 1 + 32 * 1
print(f"  control block = 1 (control byte) + 32*1 (merkle path) = {CONTROL} bytes")
print("  [P2MR has no internal key: control = 1+32m, vs P2TR's 33+32m]")

# ---------- transaction frame (1-in / 1-out, new output = P2MR 34-byte spk) ----------
sep("C. Transaction frame, 1 input -> 1 P2MR output")
base = (4          # nVersion
        + 2        # marker + flag (segwit)
        + 1        # vin count
        + 32 + 4   # prevout txid + vout
        + 1        # scriptsig length = 0
        + 4        # nSequence
        + 1        # vout count
        + 8        # value
        + 1 + 34   # spk length + OP_2 PUSH32 <32-byte root>
        + 4)       # nLockTime
print(f"  base = 4+2+1+36+1+4+1+8+35+4 = {base} bytes non-witness")
print(f"  base weight = {base} * 4 = {base*4} WU")
print(f"  note: P2MR spk = OP_2 OP_PUSHBYTES_32 <root> = 34 bytes [B360]")

# ---------- the five types ----------
sep("D. Witness construction per signature type")
types = {}

print("\n-- 1. secp256k1 Schnorr (BIP-340, tapscript x-only) --")
s_k1 = script_push_key_checksig(K1_XONLY_KEY)
w_k1 = witness([bytes(K1_SCHNORR_SIG), bytes(s_k1), bytes(CONTROL)])
types["k1"] = dict(sig=K1_SCHNORR_SIG, key=K1_XONLY_KEY, script=s_k1, witness=w_k1)

print("\n-- 2. P-521 ECDSA, fixed r||s (132 B) --")
s_521 = script_push_key_checksig(P521_KEY_COMP)
w_521 = witness([bytes(P521_SIG_FIXED), bytes(s_521), bytes(CONTROL)])
types["p521"] = dict(sig=P521_SIG_FIXED, key=P521_KEY_COMP, script=s_521, witness=w_521)

print("\n-- 2b. P-521 ECDSA, DER (max 141 B, expected ~%d B) --" % round(e_der))
DER_USED = max_der  # conservative worst case for table; expected shown separately
s_521d = s_521
w_521d = witness([bytes(DER_USED), bytes(s_521d), bytes(CONTROL)])
types["p521_der"] = dict(sig=DER_USED, key=P521_KEY_COMP, script=s_521d, witness=w_521d)

print("\n-- 3. P-521 / secp256k1 hybrid (two sigs, one tapscript) --")
# <67B key> OP_CHECKSIGVERIFY <32B key> OP_CHECKSIG ; witness [sig521][sigk1][script][ctl]
s_hyb = (1 + P521_KEY_COMP) + 1 + (1 + K1_XONLY_KEY) + 1
print(f"    script = (1+{P521_KEY_COMP}) + 1 + (1+{K1_XONLY_KEY}) + 1 = {s_hyb} bytes")
w_hyb = witness([bytes(P521_SIG_FIXED), bytes(K1_SCHNORR_SIG), bytes(s_hyb), bytes(CONTROL)])
types["hybrid"] = dict(sig=P521_SIG_FIXED + K1_SCHNORR_SIG, key=P521_KEY_COMP + K1_XONLY_KEY,
                       script=s_hyb, witness=w_hyb)

print("\n-- 4. stateful SHRINCS (548 B, depth-1 UXMSS minimum) --")
s_shr = script_push_key_checksig(SHRINCS_KEY, opcode_last=0xD2)
w_shr = witness([bytes(SHRINCS_SF_SIG), bytes(s_shr), bytes(CONTROL)])
types["shr_sf"] = dict(sig=SHRINCS_SF_SIG, key=SHRINCS_KEY, script=s_shr, witness=w_shr)

print("\n-- 5. stateless SHRINCS (5777 B, always) --")
w_shl = witness([bytes(SHRINCS_SL_SIG), bytes(s_shr), bytes(CONTROL)])
types["shr_sl"] = dict(sig=SHRINCS_SL_SIG, key=SHRINCS_KEY, script=s_shr, witness=w_shl)

# ---------- weights and vbytes ----------
sep("E. Weight and vbytes (weight = 4*base + witness; vB = ceil(weight/4))")
order = ["k1", "p521", "p521_der", "hybrid", "shr_sf", "shr_sl"]
labels = {"k1": "secp256k1 Schnorr", "p521": "P-521 ECDSA (fixed 132)",
          "p521_der": "P-521 ECDSA (DER max 141)", "hybrid": "P-521 + k1 hybrid",
          "shr_sf": "SHRINCS stateful (548)", "shr_sl": "SHRINCS stateless (5777)"}
for k in order:
    t = types[k]
    weight = 4 * base + t["witness"]
    vb = ceil(weight / 4)
    t["weight"], t["vb"] = weight, vb
    frac = (t["witness"] / 4) % 1
    print(f"  {labels[k]:<28} W={t['witness']:>5}  weight={4*base}+{t['witness']}={weight:>5} WU"
          f"  vB=ceil({weight}/4)=ceil({weight/4:.2f})={vb:>5}  (witness frac {frac:.2f})")

# ---------- ratio bases ----------
sep("F. Ratio bases")
print("  BASIS 1: sig+key payload bytes (what Maxwell's 2x/3x/29x/20x most plausibly counts)")
for k in order:
    t = types[k]
    t["sk"] = t["sig"] + t["key"]
    print(f"    {labels[k]:<28} {t['sig']:>5} + {t['key']:>3} = {t['sk']:>5} B")
sk_k1 = types["k1"]["sk"]; sk_521 = types["p521"]["sk"]; sk_hyb = types["hybrid"]["sk"]
sk_sl = types["shr_sl"]["sk"]; sk_sf = types["shr_sf"]["sk"]
print(f"    521r/k1            = {sk_521}/{sk_k1}  = {sk_521/sk_k1:.3f}x   [claim: 2x]")
print(f"    hybrid/k1          = {sk_hyb}/{sk_k1}  = {sk_hyb/sk_k1:.3f}x   [claim: 3x]")
print(f"    stateless/521r     = {sk_sl}/{sk_521} = {sk_sl/sk_521:.3f}x  [claim: ~29x]")
print(f"    stateless/hybrid   = {sk_sl}/{sk_hyb} = {sk_sl/sk_hyb:.3f}x  [claim: 20x]")
print(f"    stateful/521r      = {sk_sf}/{sk_521} = {sk_sf/sk_521:.3f}x")
print(f"    stateful/k1        = {sk_sf}/{sk_k1} = {sk_sf/sk_k1:.3f}x")
print(f"    DER variant: stateless/(DER sig+key) = {sk_sl}/{DER_USED+P521_KEY_COMP}"
      f" = {sk_sl/(DER_USED+P521_KEY_COMP):.3f}x")

print("\n  BASIS 2: full 1-in-1-out leaf spend vbytes")
for k in order:
    t = types[k]
    print(f"    {labels[k]:<28} {t['vb']:>5} vB   ratio vs k1 = {t['vb']/types['k1']['vb']:.2f}x"
          f"   ratio vs P-521 = {t['vb']/types['p521']['vb']:.2f}x")

print("\n  BASIS 3: marginal migration block space per output (batched migration)")
print("    marginal = input frame(41 B) + witness/4 + new output(43 B), all in vB")
print("    input frame = 36(prevout)+1(len)+4(nSequence) = 41 B -> 164 WU -> 41 vB")
print("    new output  = 8(value)+1(len)+34(spk) = 43 B -> 172 WU -> 43 vB")
marg = {}
for k in order:
    t = types[k]
    marg[k] = 41 + t["witness"] / 4 + 43
for k in order:
    t = types[k]
    m = marg[k]
    print(f"    {labels[k]:<28} 41 + {t['witness']}/4 + 43 = {m:.2f} vB"
          f"   ratio vs k1 = {m/marg['k1']:.2f}x  vs P-521 = {m/marg['p521']:.2f}x")

print("\n  Cross-check: P2TR key-path spend (reference):")
w_p2tr = 2 + K1_SCHNORR_SIG
weight_p2tr = 4 * (base - 1 - 34 + 1 + 34) + w_p2tr  # same frame (P2TR spk also 34 B)
vb_p2tr = ceil(weight_p2tr / 4)
print(f"    witness = 1(count)+1(len)+64 = {w_p2tr} B; weight={weight_p2tr}; vB={vb_p2tr}")

sep("G. Canonical BIP-360 check")
print(f"  BIP-360 canonical depth-1 k1 witness = 135 bytes; computed here = {w_k1} -> "
      f"{'MATCH' if w_k1 == 135 else 'MISMATCH'}")
print(f"  mailing-list cross-ref (SHRINCS stateless P2MR witness,JonasNick post): 5857 B"
      f" [their script framing differs]; ours = {w_shl} with <48B key> OP_CHECKSHRINCS + 33B ctl")
