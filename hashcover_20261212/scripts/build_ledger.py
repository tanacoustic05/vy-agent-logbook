#!/usr/bin/env python3
"""Part (e) citation ledger: register sources in order + attach verbatim quotes.
Evidence files are assembled ONLY from text actually retrieved this session
(web_extract results / web_search result page text / locally extracted SEC1 PDF).
Run with the part-e ledger: HERMES_CITATION_LEDGER=raw/e/ledger.json
"""
import os
import re
import subprocess
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "raw", "e")
EV = os.path.join(RAW, "evidence")
CACHE = r"C:\Users\Admin\AppData\Local\hermes\cache\web"
os.makedirs(EV, exist_ok=True)
S = r"C:\Users\Admin\AppData\Local\hermes\skills\research\grounded-citations\scripts\sources.py"
env = dict(os.environ, HERMES_CITATION_LEDGER=os.path.join(RAW, "ledger.json"))

# ---------- 1. assemble evidence files ----------
# SEC1 from the local PDF (pages ~7..19 hold section 2.3)
try:
    import fitz
    doc = fitz.open(os.path.join(RAW, "sec1-v2.pdf"))
    txt = "".join(doc[p2].get_text() for p2 in range(6, 20))
    open(os.path.join(EV, "sec1_sec2_3.txt"), "w", encoding="utf-8").write(txt)
except Exception as e:
    print("SEC1 extraction failed:", e)

copies = {
    "bip340.txt": "raw.githubusercontent.com-c21b9922a2.md",
    "pharlow_lead.txt": "pathwaysbtc.com-b3cece74c6.md",
    "quantumnico_lead.txt": "pathwaysbtc.com-54cc171119.md",
    "bigcurve_case.txt": "pathwaysbtc.com-3339c783ee.md",
    "leads_api.txt": "pathwaysbtc.com-b4ce058ad4.md",
    "libsecp_readme.txt": "raw.githubusercontent.com-0270a5467b72364e.cache.md",
}
for dst, src in copies.items():
    p = os.path.join(CACHE, src)
    if os.path.exists(p):
        shutil.copyfile(p, os.path.join(EV, dst))
    else:
        print("MISSING cache file:", src)

# publisher-page excerpts retrieved via web_search results this session
search_snippets = {
    "wz_sac98.txt": ("https://link.springer.com/chapter/10.1007/3-540-48892-8_15",
        "For arbitrary curves, typically defined over GF(p) or GF(2^m), the attack time can be reduced by a factor or \u221a2, a small improvement. For subfield curves, those defined over GF(2^ed) with coefficients defining the curve restricted to GF(2^e), the attack time can be reduced by a factor of \u221a2d. In particular for curves over GF(2^m) with coefficients in GF(2), called anomalous binary curves or Koblitz curves, the attack time can be reduced by a factor of \u221a2m. These curves have structure which allows faster cryptosystem computations. Unfortunately, this structure also helps the attacker."),
    "dgm_asiacrypt99.txt": ("https://link.springer.com/content/pdf/10.1007/978-3-540-48000-6_10.pdf",
        "In particular, we show how to obtain a speedup of \u221am if there is an automorphism of order m. ... The Case E0,b. We suppose b \u2261 0 mod p and p \u2261 1 mod 3 (the case p \u2261 2 mod 3 yields a supersingular curve). We let \u03c1p (resp. \u03c1n) denote a primitive third root of unity modulo p (resp. modulo n) such that [\u03c1n](x, y) = (\u03c1p x, y). The automorphism is \u03b1(x, y) = [\u2212\u03c1n](x, y) and the class of R = (x, y) consists of {(x, \u00b1y), (\u03c1p x, \u00b1y), (\u03c12p x, \u00b1y)}. ... Here again, the multiplicative choice using multipliers of the form (1 + \u03b1i) is disastrous due to the fact that 1 + \u03b12 = \u2212\u03b1 and 1 + \u03b1 = \u2212\u03b12 and we come back to the additive version, thus yielding a speedup of \u221a6 and more generally \u221a6 over Fp, odd."),
    "longa_sica.txt": ("https://link.springer.com/article/10.1007/s00145-010-9065-y",
        "By the methods of Gallant-Lambert-Vanstone [20] and Wiener-Zuccherato [50] one can perform the Pollard rho algorithm for the discrete logarithm problem on these equivalence classes. This speeds up the solution of the discrete logarithm problem by a factor of \u221am compared with general curves. Hence log2(m)/2 bits should be added to the key length to compensate for this attack."),
    "glv_crypto2001.txt": ("https://link.springer.com/content/pdf/10.1007/3-540-44647-8_11.pdf",
        "This paper describes a new method for accelerating this operation on classes of elliptic curves that have efficiently-computable endomorphisms. One advantage of the new method is that it is applicable to a larger class of curves than previous such methods. For this special class of curves, a speedup of up to 50% can be expected over the best general methods for point multiplication."),
    "roasbeef_readme.txt": ("https://github.com/Roasbeef/secp384k1",
        "SEC 2 never defined a secp384k1. At this width it only specifies secp384r1 (NIST P-384), which has no efficient endomorphism. This repo works out what the Koblitz-style curve would be, checks the parameters in independent ways, and ships a limb-based Go implementation with benchmarks. The name is a working name, and the curve has had no outside review."),
    "smith2014.txt": ("https://link.springer.com/chapter/10.1007/978-3-642-54631-0_12",
        "the NIST Curve P-256 [36] and a BN-curve [3] -the automorphism groups on these two curves are of size two and six respectively, which are the minimum and maximum possible sizes for genus 1 curves over large prime fields. ... When taking the standardized NIST Curve P-256 as a baseline for the 128-bit security level, we show that curves with a larger automorphism group (of cardinality m > 2) indeed sacrifice some security. The constant-factor speedup, however, is lower in practice than the often cited \u221am."),
    "boringssl_ec.txt": ("https://github.com/google/boringssl/blob/master/include/openssl/ec.h",
        "// EC_group_p521 returns an `EC_GROUP` for P-521, also known as secp521r1.\nOPENSSL_EXPORT const EC_GROUP *EC_group_p521(void);\n\n// The supported NIDs are:\n// - `NID_secp224r1` (P-224)\n// - `NID_X9_62_prime256v1` (P-256)\n// - `NID_secp384r1` (P-384)\n// - `NID_secp521r1` (P-521)"),
}
for fn, (url, text) in search_snippets.items():
    with open(os.path.join(EV, fn), "w", encoding="utf-8") as f:
        f.write(f"Evidence file. Text retrieved this session (2026-12-12) from {url}\n")
        f.write("(publisher page content returned by web_search result extraction)\n\n")
        f.write(text + "\n")

import json

def run(*args):
    r = subprocess.run(["python", S] + list(args), capture_output=True, text=True, env=env)
    print((r.stdout + r.stderr).strip())

# ---------- 2. reset + register in final order ----------
run("reset")
sources = [
    ("https://delvingbitcoin.org/t/hashcover-safeguard-ecc-break-with-mimimal-change/3559/12", "Maxwell, Hashcover thread post 12", "maxwell.txt", None),
    ("https://www.secg.org/sec1-v2.pdf", "SEC 1 v2 (Certicom/SECG)", "sec1_sec2_3.txt", None),
    ("https://www.secg.org/sec2-v2.pdf", "SEC 2 v2 (Certicom/SECG)", None, None),
    ("https://github.com/bitcoin/bips/blob/master/bip-0340.mediawiki", "BIP-340 Schnorr secp256k1", "bip340.txt", None),
    ("https://link.springer.com/chapter/10.1007/3-540-48892-8_15", "Wiener & Zuccherato, SAC 1998", "wz_sac98.txt", None),
    ("https://link.springer.com/chapter/10.1007/978-3-540-48000-6_10", "Duursma, Gaudry & Morain, ASIACRYPT 1999", "dgm_asiacrypt99.txt", None),
    ("https://inria.hal.science/inria-00511639/document", "DGM 1999 full text (HAL)", None, None),
    ("https://link.springer.com/article/10.1007/s00145-010-9065-y", "Longa & Sica, J. Cryptology (\u221am -> log2(m)/2 bits)", "longa_sica.txt", None),
    ("https://iacr.org/archive/crypto2001/21390189.pdf", "Gallant, Lambert & Vanstone, CRYPTO 2001 (GLV)", "glv_crypto2001.txt", None),
    ("https://eprint.iacr.org/2010/615", "Galbraith & Ruprai, PKC 2010", None, None),
    ("https://link.springer.com/chapter/10.1007/978-3-642-54631-0_12", "Smith et al., EUROCRYPT 2014", "smith2014.txt", None),
    ("https://pathwaysbtc.com/leads/lead_0mxk11b4sf07e3d2dd8a97f25", "pharlow Pathways lead (GLV 1.39-1.43x)", "pharlow_lead.txt", None),
    ("https://pathwaysbtc.com/leads/lead_0mxctuse9fb66607c774cedf7", "quantumnico Pathways lead (secp384k1 verified)", "quantumnico_lead.txt", None),
    ("https://github.com/Roasbeef/secp384k1", "Roasbeef secp384k1 repo (Finney-384 params)", "roasbeef_readme.txt", None),
    ("https://yelhousni.com/post/secp384k1", "El Housni blog (rival secp384k1, b=11)", None, None),
    ("https://pathwaysbtc.com/topics/bigcurve", "Pathways bigcurve case", "bigcurve_case.txt", None),
    ("https://pathwaysbtc.com/api/leads?case=bigcurve", "Pathways bigcurve leads API", "leads_api.txt", None),
    ("https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-186.pdf", "NIST SP 800-186 (approved curves)", None, None),
    ("https://safecurves.cr.yp.to/rigid.html", "SafeCurves: rigidity", None, None),
    ("https://github.com/google/boringssl/blob/master/include/openssl/ec.h", "BoringSSL ec.h (P-521 supported, no secp256k1)", "boringssl_ec.txt", None),
    ("https://github.com/bitcoin-core/secp256k1", "libsecp256k1 README (secp256k1-only)", "libsecp_readme.txt", None),
]
ids = {}
for url, title, ev_file, _ in sources:
    r = subprocess.run(["python", S, "add", url, "--title", title], capture_output=True, text=True, env=env)
    out = (r.stdout + r.stderr).strip()
    print(out)
    m = re.search(r"\[(\d+)\]", out)
    if m:
        ids[url] = m.group(1)

# ---------- 3. attach quotes ----------
quotes = {
    "https://www.secg.org/sec1-v2.pdf": "evidence/sec1_sec2_3.txt",
    "https://github.com/bitcoin/bips/blob/master/bip-0340.mediawiki": "evidence/bip340.txt",
    "https://link.springer.com/chapter/10.1007/3-540-48892-8_15": "evidence/wz_sac98.txt",
    "https://link.springer.com/chapter/10.1007/978-3-540-48000-6_10": "evidence/dgm_asiacrypt99.txt",
    "https://link.springer.com/article/10.1007/s00145-010-9065-y": "evidence/longa_sica.txt",
    "https://iacr.org/archive/crypto2001/21390189.pdf": "evidence/glv_crypto2001.txt",
    "https://link.springer.com/chapter/10.1007/978-3-642-54631-0_12": "evidence/smith2014.txt",
    "https://github.com/Roasbeef/secp384k1": "evidence/roasbeef_readme.txt",
    "https://pathwaysbtc.com/leads/lead_0mxk11b4sf07e3d2dd8a97f25": "evidence/pharlow_lead.txt",
    "https://pathwaysbtc.com/leads/lead_0mxctuse9fb66607c774cedf7": "evidence/quantumnico_lead.txt",
    "https://github.com/google/boringssl/blob/master/include/openssl/ec.h": "evidence/boringssl_ec.txt",
}
quote_texts = {
    "https://www.secg.org/sec1-v2.pdf": [
        "mlen = \u2308(log2 q)/8\u2309+1 if P\u0338 = O and point compression is used",
        "If q = p is an odd prime, set \u1ef9P = yP (mod 2).",
        "Convert M to an integer a using the conversion routine specified in Section 2.3.8. Output \u201cinvalid\u201d and stop if a does not lie in the interval [0, p \u22121], otherwise output a.",
    ],
    "https://github.com/bitcoin/bips/blob/master/bip-0340.mediawiki": [
        "Instead of using ''compressed'' 33-byte encodings of elliptic curve points which are common in Bitcoin today, public keys in this proposal are encoded as 32 bytes.",
    ],
    "https://link.springer.com/chapter/10.1007/3-540-48892-8_15": [
        "the attack time can be reduced by a factor of \u221a2m",
        "Unfortunately, this structure also helps the attacker.",
    ],
    "https://link.springer.com/chapter/10.1007/978-3-540-48000-6_10": [
        "the class of R = (x, y) consists of {(x, \u00b1y), (\u03c1p x, \u00b1y), (\u03c12p x, \u00b1y)}",
    ],
    "https://link.springer.com/article/10.1007/s00145-010-9065-y": [
        "Hence log2(m)/2 bits should be added to the key length to compensate for this attack.",
    ],
    "https://iacr.org/archive/crypto2001/21390189.pdf": [
        "a speedup of up to 50% can be expected over the best general methods for point multiplication",
    ],
    "https://link.springer.com/chapter/10.1007/978-3-642-54631-0_12": [
        "curves with a larger automorphism group (of cardinality m > 2) indeed sacrifice some security",
    ],
    "https://github.com/Roasbeef/secp384k1": [
        "SEC 2 never defined a secp384k1",
        "the curve has had no outside review",
    ],
    "https://pathwaysbtc.com/leads/lead_0mxk11b4sf07e3d2dd8a97f25": [
        "the GLV split makes verify's double multiplication 1.39x / 1.43x faster",
        "j=0 rho gain sqrt(3)=0.79 bits",
    ],
    "https://pathwaysbtc.com/leads/lead_0mxctuse9fb66607c774cedf7": [
        "Both curves have j = 0 and a 6-element automorphism group, which saves \u22481.3 bits in rho",
    ],
    "https://github.com/google/boringssl/blob/master/include/openssl/ec.h": [
        "EC_group_p521 returns an `EC_GROUP` for P-521, also known as secp521r1.",
    ],
}
for url, qs in quote_texts.items():
    i = ids.get(url)
    ev = quotes.get(url)
    if not i or not ev:
        print("no id or evidence for", url)
        continue
    ev_path = os.path.join(EV, os.path.basename(ev))
    for q in qs:
        run("quote", i, "--text", q, "--from", ev_path)

run("list")
print("IDS:", json.dumps(ids))
