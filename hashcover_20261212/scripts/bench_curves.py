#!/usr/bin/env python3
"""Hashcover part (e) benchmarks: ECDSA P-521 vs secp256k1 (python 'cryptography')
and OpenSSL `speed` for secp256k1 / secp384r1 / secp521r1.

Box: 2x Intel Xeon E5-2696 v4 @ 2.20GHz, 88 logical CPUs, Windows (git-bash).
Python cryptography 47.0.0, OpenSSL 3.5.7 (no secp384k1 -> cannot bench it directly).

Outputs: raw/bench_cryptography.txt, raw/bench_openssl_speed.txt, raw/bench_results.json
"""
import json
import os
import subprocess
import statistics
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw")
os.makedirs(RAW, exist_ok=True)
N = 400  # >= 200 per task
MSGS = [os.urandom(32) for _ in range(N)]

results = {}

# ---------- 1. python 'cryptography': ECDSA sign + verify ----------
curves = [
    ("secp256k1", ec.SECP256K1),
    ("P-521 (secp521r1)", ec.SECP521R1),
]
crypto_out = ["python 'cryptography' ECDSA benchmark (SHA-256 digest, %d signs/verifies per curve)" % N,
              "CPU: 2x Xeon E5-2696 v4 @ 2.20GHz, single-threaded python 3.12"]
for name, crv in curves:
    key = ec.generate_private_key(crv())
    pub = key.public_key()
    msgs = [m for m in MSGS]
    # warmup
    for m in msgs[:10]:
        key.sign(m, ec.ECDSA(hashes.SHA256()))
    sigs = []
    t0 = time.perf_counter()
    for m in msgs:
        sigs.append(key.sign(m, ec.ECDSA(hashes.SHA256())))
    t_sign = time.perf_counter() - t0
    # warmup verify
    for m, s in list(zip(msgs, sigs))[:10]:
        pub.verify(s, m, ec.ECDSA(hashes.SHA256()))
    t0 = time.perf_counter()
    for m, s in zip(msgs, sigs):
        pub.verify(s, m, ec.ECDSA(hashes.SHA256()))
    t_ver = time.perf_counter() - t0
    r = {
        "curve": name,
        "sign_us": t_sign / N * 1e6,
        "verify_us": t_ver / N * 1e6,
        "sign_ops_s": N / t_sign,
        "verify_ops_s": N / t_ver,
    }
    results["cryptography_" + name.split()[0]] = r
    crypto_out.append(
        f"{name}: sign {r['sign_us']:8.1f} us/op ({r['sign_ops_s']:8.0f} ops/s) | "
        f"verify {r['verify_us']:8.1f} us/op ({r['verify_ops_s']:8.0f} ops/s)")
k1 = results["cryptography_secp256k1"]
p5 = results["cryptography_P-521"]
for op in ("sign", "verify"):
    ratio = p5[op + "_us"] / k1[op + "_us"]
    results["cryptography_ratio_P521_over_k1_" + op] = ratio
    crypto_out.append(f"P-521 / secp256k1 {op} ratio: {ratio:.2f}x")

with open(os.path.join(RAW, "bench_cryptography.txt"), "w") as f:
    f.write("\n".join(crypto_out) + "\n")
print("\n".join(crypto_out))

# ---------- 2. openssl speed (single-thread) ----------
OPENSSL = "openssl"
cmd = [OPENSSL, "speed", "-seconds", "2", "-elapsed", "ecdsa", "ecdh"]
try:
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=400)
    speed_txt = out.stdout + "\n[stderr]\n" + out.stderr
except FileNotFoundError:
    OPENSSL = r"C:\Program Files\Git\mingw64\bin\openssl.exe"
    out = subprocess.run([OPENSSL] + cmd[1:], capture_output=True, text=True, timeout=400)
    speed_txt = out.stdout + "\n[stderr]\n" + out.stderr
with open(os.path.join(RAW, "bench_openssl_speed.txt"), "w") as f:
    f.write(speed_txt)
print("\n--- openssl speed (2s each, elapsed) ---")
print(speed_txt)

results["openssl_version"] = subprocess.run(
    [OPENSSL, "version"], capture_output=True, text=True).stdout.strip()

# ---------- 3. encoding arithmetic check ----------
p521 = 2**521 - 1
p384k1 = 2**384 - 225114369
arith = {
    "521_mod_8": 521 % 8,
    "ceil(521/8)_bytes": (521 + 7) // 8,
    "66_bytes_bits": 66 * 8,
    "sign_bit_plus_x_bits": 521 + 1,
    "spare_bits_after_sign": 66 * 8 - (521 + 1),
    "spare_bits_no_sign": 66 * 8 - 521,
    "p521_mod_4": p521 % 4,
    "p521_mod_8": p521 % 8,
    "p384k1_mod_8": p384k1 % 8,
    "secp256k1_xonly_bytes": 32,
    "p521_xonly_bytes": (521 + 7) // 8,
    "P521_x_bits_wasted_by_xonly": 66 * 8 - 521,
    "log2_6": None,
}
import math
arith["log2_6"] = math.log2(6)
arith["sqrt3_bits"] = math.log2(math.sqrt(3))
results["arithmetic"] = arith
print("\n--- arithmetic ---")
for k, v in arith.items():
    print(f"{k} = {v}")

with open(os.path.join(RAW, "bench_results.json"), "w") as f:
    json.dump(results, f, indent=2)
print("\nwrote raw/bench_results.json")
