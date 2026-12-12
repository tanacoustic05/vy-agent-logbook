#!/usr/bin/env python3
"""Native OpenSSL benchmark of secp384k1 (Finney-384, Roasbeef proposal) via an
EXPLICIT EC group built through libcrypto ctypes (OpenSSL has no NID for it),
side-by-side with named groups secp256k1 / secp384k1-not-available / secp384r1 /
secp521r1. All curves use OpenSSL's GENERIC arithmetic -> clean field-size
comparison (no P-256-style hand-written assembly artifacts).

Also: pure-Python sanity check of the published GLV constants (beta^3=1 mod p,
lambda^3=1 mod n, lambda*G = (beta*Gx, Gy)) before benchmarking.

Box: 2x Xeon E5-2696 v4 @ 2.20GHz, single thread, OpenSSL 3.5.7 (Git mingw64).
Output: raw/e/bench_384k1.txt, raw/e/bench_384k1.json
"""
import ctypes
import json
import os
import time

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw", "e")
os.makedirs(RAW, exist_ok=True)
DLL = r"C:\Program Files\Git\mingw64\bin\libcrypto-3-x64.dll"

P384K1 = {
    "p": 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF29506FF,
    "n": 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFE267AD6B9071C17330362EA374CBD1D5136432C91592E0C71,
    "b": 7,
    "gx": 0x1,
    "gy": 0x74CA6FBA6612E219B7E2E1100CA93B9CA808C90A692DF81D671C842FCEEAED9422614BEE9AECE32569BD9F8E6EEF0065,
    "beta": 0x7096ECCEFA2057C85292100CF31E330D82BA2E5A7FA3ED0D44A178F27282F01B4B1AC1A17616E57647A1CF30EFA78CFC,
    "lambda": 0x1ED8C9E3EE45B84875020EEA10BAB47A8688231FF136628392FCFBFE630B58519D3A4D5BD879C1D4C5C7F45BB95B0608,
}

# ---------- 0. pure-python sanity of GLV constants ----------
def ec_mul(k, P, p, a=0):
    R = None; Q = P
    while k:
        if k & 1:
            R = Q if R is None else ec_add(R, Q, p)
        Q = ec_dbl(Q, p)
        k >>= 1
    return R

def ec_add(P, Q, p):
    if P is None: return Q
    if Q is None: return P
    x1, y1 = P; x2, y2 = Q
    if x1 == x2 and (y1 + y2) % p == 0: return None
    if P != Q:
        m = (y2 - y1) * pow(x2 - x1, -1, p) % p
    else:
        m = (3 * x1 * x1) * pow(2 * y1, -1, p) % p
    x3 = (m * m - x1 - x2) % p
    y3 = (m * (x1 - x3) - y1) % p
    return (x3, y3)

def ec_dbl(P, p):
    return ec_add(P, P, p)

c = P384K1
p, n = c["p"], c["n"]
assert pow(c["beta"], 3, p) == 1 and c["beta"] != 1, "beta^3 != 1 mod p"
assert pow(c["lambda"], 3, n) == 1 and c["lambda"] != 1, "lambda^3 != 1 mod n"
G = (c["gx"], c["gy"])
assert (c["gy"] * c["gy"] - (c["gx"] ** 3 + 7)) % p == 0, "G not on curve"
lG = ec_mul(c["lambda"], G, p)
betaGx = (c["beta"] * c["gx"]) % p
assert lG[0] == betaGx and lG[1] == c["gy"] % p, "lambda*G != (beta*Gx, Gy)"
print("[sanity] beta^3==1 mod p, lambda^3==1 mod n, G on curve, lambda*G=(beta*Gx,Gy): ALL PASS")

# ---------- 1. libcrypto ctypes ----------
lc = ctypes.CDLL(DLL)
for fn, rest, args in [
    ("BN_new", ctypes.c_void_p, []),
    ("BN_bin2bn", ctypes.c_void_p, [ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p]),
    ("BN_free", None, [ctypes.c_void_p]),
    ("BN_CTX_new", ctypes.c_void_p, []),
    ("BN_CTX_free", None, [ctypes.c_void_p]),
    ("EC_GROUP_new_curve_GFp", ctypes.c_void_p, [ctypes.c_void_p] * 4),
    ("EC_GROUP_new_by_curve_name", ctypes.c_void_p, [ctypes.c_int]),
    ("EC_GROUP_free", None, [ctypes.c_void_p]),
    ("EC_GROUP_set_generator", None, [ctypes.c_void_p] * 4),
    ("EC_GROUP_check", ctypes.c_int, [ctypes.c_void_p, ctypes.c_void_p]),
    ("EC_POINT_new", ctypes.c_void_p, [ctypes.c_void_p]),
    ("EC_POINT_free", None, [ctypes.c_void_p]),
    ("EC_POINT_set_affine_coordinates", ctypes.c_int, [ctypes.c_void_p] * 4 + [ctypes.c_void_p]),
    ("EC_KEY_new", ctypes.c_void_p, []),
    ("EC_KEY_free", None, [ctypes.c_void_p]),
    ("EC_KEY_set_group", ctypes.c_int, [ctypes.c_void_p, ctypes.c_void_p]),
    ("EC_KEY_generate_key", ctypes.c_int, [ctypes.c_void_p]),
    ("ECDSA_do_sign", ctypes.c_void_p, [ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p]),
    ("ECDSA_do_verify", ctypes.c_int, [ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]),
    ("ECDSA_SIG_free", None, [ctypes.c_void_p]),
    ("OBJ_sn2nid", ctypes.c_int, [ctypes.c_char_p]),
]:
    f = getattr(lc, fn)
    f.restype = rest
    f.argtypes = args

def to_bn(x):
    b = x.to_bytes((x.bit_length() + 7) // 8, "big")
    bn = lc.BN_bin2bn(b, len(b), None)
    assert bn, "BN_bin2bn failed"
    return bn

def build_explicit_group(params):
    ctx = lc.BN_CTX_new()
    bn_p, bn_a, bn_b = to_bn(params["p"]), to_bn(0), to_bn(params["b"])
    grp = lc.EC_GROUP_new_curve_GFp(bn_p, bn_a, bn_b, ctx)
    assert grp, "EC_GROUP_new_curve_GFp failed"
    G_pt = lc.EC_POINT_new(grp)
    bn_gx, bn_gy = to_bn(params["gx"]), to_bn(params["gy"])
    assert lc.EC_POINT_set_affine_coordinates(grp, G_pt, bn_gx, bn_gy, ctx) == 1
    bn_n, bn_h = to_bn(params["n"]), to_bn(1)
    lc.EC_GROUP_set_generator(grp, G_pt, bn_n, bn_h)
    chk = lc.EC_GROUP_check(grp, ctx)
    for b in (bn_p, bn_a, bn_b, bn_gx, bn_gy, bn_n, bn_h):
        lc.BN_free(b)
    lc.EC_POINT_free(G_pt)
    lc.BN_CTX_free(ctx)
    return grp, chk

N = 300
digest = os.urandom(32)  # same 32-byte digest for every curve (ECDSA reduces mod n)
results = {}
out_lines = ["Native OpenSSL 3.5.7 (libcrypto via ctypes), ECDSA_do_sign/ECDSA_do_verify",
             "32-byte digest, generic curve arithmetic for ALL curves (no P-256 asm artifacts)",
             "CPU: 2x Xeon E5-2696 v4 @ 2.20GHz, single thread, %d signs + %d verifies each" % (N, N)]

def bench(name, grp):
    key = lc.EC_KEY_new()
    assert lc.EC_KEY_set_group(key, grp) == 1
    assert lc.EC_KEY_generate_key(key) == 1
    for _ in range(10):
        sig = lc.ECDSA_do_sign(digest, len(digest), key)
        lc.ECDSA_do_verify(digest, len(digest), sig, key)
        lc.ECDSA_SIG_free(sig)
    t0 = time.perf_counter()
    sigs = []
    for _ in range(N):
        sigs.append(lc.ECDSA_do_sign(digest, len(digest), key))
    ts = (time.perf_counter() - t0) / N
    t0 = time.perf_counter()
    for s in sigs:
        assert lc.ECDSA_do_verify(digest, len(digest), s, key) == 1
    tv = (time.perf_counter() - t0) / N
    for s in sigs:
        lc.ECDSA_SIG_free(s)
    lc.EC_KEY_free(key)
    results[name] = {"sign_us": ts * 1e6, "verify_us": tv * 1e6,
                     "sign_ops_s": 1 / ts, "verify_ops_s": 1 / tv}
    out_lines.append(f"{name:12s} sign {ts*1e6:9.1f} us ({1/ts:8.0f}/s) | verify {tv*1e6:9.1f} us ({1/tv:8.0f}/s)")

# named groups
for name in ("secp256k1", "secp384r1", "secp521r1"):
    nid = lc.OBJ_sn2nid(name.encode())
    grp = lc.EC_GROUP_new_by_curve_name(nid)
    assert grp, f"{name} unavailable"
    bench(name, grp)
    lc.EC_GROUP_free(grp)

# explicit secp384k1
grp, chk = build_explicit_group(P384K1)
assert grp
out_lines.append(f"[explicit secp384k1 group built; EC_GROUP_check -> {chk} (1 = ok)]")
bench("secp384k1", grp)
lc.EC_GROUP_free(grp)

# ratios
k1v = results["secp256k1"]; p384 = results["secp384k1"]
r1v = results["secp384r1"]; p521 = results["secp521r1"]
out_lines.append("")
out_lines.append(f"P-521 / secp384k1           verify ratio: {p521['verify_us']/p384['verify_us']:.2f}x | sign: {p521['sign_us']/p384['sign_us']:.2f}x")
out_lines.append(f"secp384k1 / secp256k1       verify ratio: {p384['verify_us']/k1v['verify_us']:.2f}x | sign: {p384['sign_us']/k1v['sign_us']:.2f}x")
out_lines.append(f"secp384r1 / secp384k1       verify ratio: {r1v['verify_us']/p384['verify_us']:.2f}x (GLV would cut k1 by ~1.39-1.43x more)")
glv_k384 = p384["verify_us"] / 1.41  # pharlow-measured GLV gain midpoint
hyb_521_k384 = p521["verify_us"] + glv_k384
hyb_521_k256 = p521["verify_us"] + k1v["verify_us"]
out_lines.append(f"approx hybrid verify (P-521 + k1-384 GLV'd est): {hyb_521_k384/1e3:.2f} ms = {hyb_521_k384/p521['verify_us']:.2f}x P-521 alone")
out_lines.append(f"approx hybrid verify (P-521 + k1-256):           {hyb_521_k256/1e3:.2f} ms = {hyb_521_k256/p521['verify_us']:.2f}x P-521 alone")
print("\n".join(out_lines))
json.dump(results, open(os.path.join(RAW, "bench_384k1.json"), "w"), indent=2)
open(os.path.join(RAW, "bench_384k1.txt"), "w").write("\n".join(out_lines) + "\n")
