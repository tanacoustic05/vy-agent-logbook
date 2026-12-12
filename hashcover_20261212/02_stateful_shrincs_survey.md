# Stateful SHRINCS Safety — What It Demands from Wallets/HSMs, and Who Could Do It Today

**Part (d) of the Pathways "hashcover" research bounty** · Research date: 2026-12-12 · Research only; no postings.

Subject: Gregory Maxwell's claim in the Hashcover thread ([10]): *"The smaller stateful shrincs will be relatively unsafe to use for some time because it requires HSM (/hardware wallet) support to not be a phenomenal footgun. This means initially almost all shrincs usage will (and should) be the stateless kind."* The thread, opened by James O'Beirne on 2026-12-11, proposes a deliberately minimal subset — P2MR + SHRINCS verification only, nothing else — of the December 7 working-group cryptography-upgrade design [7][8]; trade press covered the exchange same-day [41].

---

## 1. What a stateful SHRINCS signer must track, and what breaks on reuse

The SHRINCS spec (draft BIP, [1]; filed as bitcoin/bips PR #2407 on 2026-12-10, [2]; staging repo [3]; earlier Blockstream Research draft [5]) is a composite: a **stateful** Flexible-XMSS (FXMSS) component over WOTS+C one-time signatures, plus a **stateless** SLH-DSA fallback (non-standard parameter set, 5,777-byte signatures). Either signature alone verifies.

### 1.1 The state

Per spec section **"On Managing State"** [1]:

- The signer tracks **one integer per key pair, the *state counter*** — "the number of signatures previously issued by the keypair." It "increments once for every stateful FXMSS signature created, and *must never decrement*." Signing picks the WOTS+C leaf from the counter and the FXMSS tree structure.
- The spec calls management of this counter "**absolutely critical for security**" and mandates: counters must not be backed up/restored, must not live in unprotected storage, must not be exported/imported into other software, no concurrent signing, and the counter must be incremented **in persistent storage before** the FXMSS signature is computed (store-then-sign). If incrementing the last usable counter would exceed range, exhaustion must be recorded in persistent storage *before* that final signature.
- Companion guide `docs/state.md` [42] states the failure consequence plainly: "Sign two different messages with the same key and state counter, and an adversary who observed both signatures gains the ability to forge."
- Budgets are small: UXMSS depth 31 → 32 stateful signatures; UXMSS depth 255 → 256; BXMSS depth 5 → 25 (spec keygen table [1]). The state.md guide [42] notes a consumer wallet using one key per address might impose ~4 signatures per key, i.e. **~2 bits of state per key** — but across hundreds of derived addresses.

### 1.2 Why one reuse is catastrophic

The stateful path signs with **WOTS+C, a one-time (Winternitz) hash-chain signature** (spec, "WOTS Schemes" + "Why use WOTS+C in the stateful path?" [1]). Each leaf reveals, for each of 32 chains, the chain value at the step indexed by the message digit. Two distinct messages signed under the *same leaf/counter* reveal chain values at two different points of the same chains; an attacker can then complete the chains to forge a signature on any third message whose digits are ≥ the observed minima. This is textbook Winternitz reuse forgery — the same structure NIST warns about for LMS/XMSS, whose careful-state-management requirement is why NIST calls stateful schemes unsuitable for general use [29], demonstrated practically by a deliberate reuse attack that found a working forgery after ~30,000 tries with four signatures [35]. The spec's own "Isn't statefulness unsafe?" section [1]: "Reusing a state counter value under the same key pair can enable anyone who observes the resulting signatures to produce forgeries."

Crucially, reuse exposure is not limited to on-chain observation: a signature that was created, shared off-chain (partially signed TX, message auth), and never broadcast still consumed the slot [6].

### 1.3 What backup/restore implies

- **Restore must never roll the counter back.** The spec [1] forbids backing up and restoring state counters by any mechanism, and: "If correct state is not available for any reason, such as when restoring from a static backup, then a SHRINCS implementation MUST refuse to sign with the stateful path, and utilize only the stateless signing path."
- The BIP authors themselves note that wallet UX, "for example around backups and recovery after state loss," is "still at an early stage" [4].
- Ledger's CTO analysis [6] (2026-09-16) agrees: the counter "must never move backwards… must not be restored from a backup," and "After a restore, you cannot know that a one-time leaf was never used. A signature may have been created and never broadcast. Scanning the chain is not enough." State loss "does not mean loss of funds. It means loss of efficiency" — the wallet permanently reverts to 5,777-byte stateless signatures for that key.
- This is exactly the regime NIST SP 800-208 imposes on LMS/XMSS: key generation and signing inside a FIPS-140-certified module that does not allow secret keying material to be exported, with no cloning and no backup/restore of stateful keys [28][29].

---

## 2. Requirements profile for a stateful SHRINCS signer

Synthesized from the spec's "On Managing State" [1], the State Management Guide [42], Ledger's analysis [6], and the conformance regime of NIST SP 800-208 as summarized by NIST CSRC [29]:

1. **Persistent, monotonic counter per key pair**, surviving power loss, crashes, and process restarts; never decremented; never restored from backup.
2. **Atomic store-then-sign commit**: counter (+1, or exhaustion record) committed to durable storage *before* the signature exists; commit to *all* redundant media before signing [42].
3. **Rollback resistance**: protection against firmware-level or filesystem-level reversion (wear-leveling flash, snapshots, VM images). Empirical failover work on stateful HBS finds that "runtime failures cause OTS reuse when redundant controllers operate from overlapping signing state," and that "lifecycle recovery can reintroduce previously consumed signing state unless the returning controller is restricted to capacity established as unspent" [33].
4. **Crash-recovery semantics**: on uncertain state (crash between commit and signature, restored device, unknown off-chain signature), the signer MUST refuse the stateful path and fall back to stateless [1].
5. **No concurrency**: one signing context per key; simultaneous signing must be impossible [1][6].
6. **Scale handling**: hundreds of counters across derived addresses — either dedicated secure storage for all counters, or the spec's **Merkle-commitment offloading** (device stores only the root; host supplies counter + opening proof; device verifies and atomically updates the root before signing) [42][6].
7. **Redundancy without cloning**: multiple media authenticated (HMAC/AE) and reconciled by taking the *highest authentic* counter, exhaustion record taking precedence [42]. This is why SP 800-208-style designs use disjoint leaf ranges per device instead of key copies [33].

**What current hardware wallets/HSMs lack**: Bitcoin hardware wallets today treat wallet state (counts, metadata) as reconstructible application data, not rollback-critical cryptographic state. None ships (a) a per-key monotonic counter in secure storage with store-then-sign semantics exposed to wallet hosts, (b) the FXMSS/WOTS+C signing path, or (c) the Merkle-commitment host/device protocol state.md describes. Secure elements are also computationally weak for hash-based signing — "Current secure elements have no post-quantum accelerator" [12] — though Blockstream's benchmarks show the math itself is feasible on existing device MCUs (stateful SHRINCS in seconds to ~42 s) [24], and Coldcard demonstrated 0.12–11.32 s using its chip's SHA-256 engine [22][23]. NIST's stateful-HBS regime shows the counter problem is solvable *only* by giving up backup/restore/cloning [28] — which collides with the Bitcoin seed-backup model [29].

---

## 3. Product survey — who could do stateful hash-based signing today (2026-12-12)

Legend: **SUPPORTS** = documented, shipping stateful hash-based signing with enforced state. **COULD-WITH-WORK** = credible public evidence of feasibility or a roadmap; stateful path not shipping. **NO-EVIDENCE** = nothing public supporting the capability.

| Product | (a) Strict monotonic counter | (b) Hash-chain (stateful HBS) signing | (c) Public evidence (dated) | Verdict |
|---|---|---|---|---|
| **Thales Luna T-Series / Luna 7+ HSM** | Yes — in-module leaf index, no clone/no backup/restore by design [28] | Yes — **LMS/HSS ships** (Luna 7 firmware 7.8.9 and newer; T-Series), SP 800-208 & PKCS#11 v3 compliant [28] | Thales Luna LMS/HSS documentation [28] | **SUPPORTS** (LMS/HSS — the existence proof that HSMs can enforce stateful-HBS state; not FXMSS/SHRINCS) |
| **Utimaco u.trust Se/CSe-Series** | Per SP 800-208 packaging ("Quantum Protect" package) | XMSS, HSS, LMS, ML-DSA listed | PQCA readiness tracking table [16] | **SUPPORTS** (vendor package per third-party tracker; secondhand) |
| **Foundation Passport Prime** | Not shown; demo included "stateful signing variants" in KeyOS apps | SHRINCS-family constructions demonstrated on-device | Demo by CEO Zach Herbert 2026-12-07, experimental PQSB/SHRINCS overlay, mainnet-relayed; open-source repos [25]; SHRINCSnet signing <15 s on 2026-12-10 [26] | **COULD-WITH-WORK** (leading edge — only device shown doing stateful variant signing; experimental, no shipping state-management product) |
| **Ledger (consumer)** | No — secure elements have no PQ accelerator; counter architecture only *described* as a possible Merkle-commitment design [6] | No shipping hash-based signing; SHRINCS/SLH-DSA/XMSS benchmark PoCs by Blockstream [24]; SHRINCSnet demo ~1 min/sig [26] | Ledger CTO SHRINCS analysis 2026-09-16 [6]; PQ roadmap 2026-12-03 (ML-DSA/ML-KEM experimental SDK since 2026-06, hardware PQ accelerator "Ledger Atom" in 2027) [12][37] | **COULD-WITH-WORK** (best-articulated state architecture on paper; nothing stateful shipping) |
| **Ledger Enterprise (HSM custody)** | Not documented for hash-based keys | "Feasible, but signing is slower" — explicitly not shipping; new schemes via signed OS updates planned [36] | Ledger Enterprise PQ guidance page [36] | **COULD-WITH-WORK** |
| **Trezor (Safe 7)** | No product; Safe 7 design philosophy explicitly prefers stateless ("Stateless design – avoids the risk of failure from mismanaging state") [13] | No shipping coin signing; SLH-DSA used only in boot/attestation; PQ secure-boot PR open and "not enabled on any shipping model" as of 2026-12-02; Blockstream benchmark PoC (branch) [13][14][24] | Trezor Safe 7 quantum-readiness guide [13]; third-party status review 2026-12-02 [14] | **COULD-WITH-WORK** (hardware PQ-ready, vendor deliberately stateless-leaning) |
| **Coldcard (Coinkite)** | No — PR #882 explicitly "does not… solve the state-management requirements of XMSS and SHRINCS" [23] | Experimental benchmark branch (PR #882, "DO NOT MERGE", not in release firmware): SHRINCS-L 0.12 s, SHRINCS-B 0.96 s, XMSS 1.82 s [22][23] | Coinkite blog 2026-12-08 + coverage [22][23] | **COULD-WITH-WORK** (fastest device benchmarks; state problem openly deferred) |
| **BitBox02 / BitBox02 Nova (Shift Crypto)** | No evidence of counter architecture | Blockstream benchmark PoC on BitBox02 Nova branch only [24]; no vendor statement on stateful HBS found | Blockstream benchmarks 2026-08-19 [24] | **NO-EVIDENCE** (vendor-level) / math COULD-WITH-WORK |
| **YubiHSM 2 (all editions incl. FIPS 140-3)** | No | No — "supports only RSA, ECC, EdDSA, HMAC and AES key wrap, with no ML-DSA, ML-KEM, SLH-DSA or LMS support"; firmware not updatable, PQC "can never be added to a deployed unit" [15] | DeployOpen check of Yubico product pages and release notes through 2026.04, 2026-12-03 [15] | **NO-EVIDENCE** (device replacement required) |
| **AWS KMS / CloudHSM** | N/A — no stateful HBS keys | ML-DSA-44/65/87 GA in KMS (FIPS 140-3 L3 HSMs) and CloudHSM (FIPS mode on hsm2m.medium from 2026-09-01); no LMS/XMSS/SHRINCS [18][19] | AWS PQC migration page; cloud comparison updated 2026-12 [18][19] | **NO-EVIDENCE** for stateful hash-based (lattice ≠ stateful HBS) |
| **Azure Key Vault / Managed HSM** | N/A | No PQ asymmetric key types at all as of 2026-12-04 [20][21] | Microsoft Learn key-types table (upd. 2026-05-22) [20]; tracker 2026-12-08 [21] | **NO-EVIDENCE** |

Notes: Google Cloud KMS offers GA SLH-DSA/ML-DSA but at the *software* protection level, not Cloud HSM [19] — omitted as it wasn't in scope. SHRIMPS [9] is a separate multi-device stateful proposal, not a shipping product.

**Summary**: zero consumer Bitcoin wallets/HSMs ship stateful hash-based signing with enforced state today. The only shipping stateful-HBS enforcers are specialized code-signing HSMs (Thales Luna, Utimaco) whose design *forbids* the backup/restore and multi-device flows Bitcoin wallets require [28][16][29]. Several wallets have shown the *math* is feasible (Blockstream [24], Coinkite [22], Foundation [25]) — feasibility is not the gap; state enforcement is.

---

## 4. Is Maxwell's "requires HSM support to not be a phenomenal footgun" fair?

**Yes — it is well supported on all three legs: the spec's own requirements, the product landscape, and incident history.**

1. **The spec itself concedes the operational burden.** It mandates store-then-sign, no backup/restore, no concurrency, persistent-only counters, and MUST-refuse-on-uncertainty [1]; its companion guide says misuse means forgery and recommends secure elements/TPMs as the only suitable primary media [42]. These are HSM-class properties that no shipping Bitcoin wallet provides (§3). Maxwell's claim is arguably *milder* than the spec's.
2. **The reuse failure is silent and unrecoverable.** A signature forged from a reused OTS leaf validates against the genuine public key, so verifiers — including Bitcoin nodes — cannot distinguish it from an honest signature; the demonstrated reuse forgery produces exactly such a signature [35], and the spec treats any single counter reuse as a forgery capability [1][29].

**Incident evidence that one-time-secret reuse is a real, exploited failure class:**

- **Sony PS3 (2010)**: ECDSA code-signing used a constant nonce k; fail0verflow recovered Sony's private signing key by simple algebra from any two signed binaries; the key was baked into unpatchable boot ROMs [30]. Identical structure to OTS reuse: one repeated one-time secret → permanent, unrotatable forgery capability.
- **Android SecureRandom / Bitcoin wallets (2013)**: repeated PRNG values caused ECDSA nonce reuse; "attackers scanned the transaction block chain" and swept funds (~$5,700 in one documented heist) [39]. This is the closest real-world precedent: ordinary software signing on consumer devices, mass reuse, direct Bitcoin loss.
- **Stateful-HBS engineering studies (2026)**: redundant-controller failover experiments found that "runtime failures cause OTS reuse when redundant controllers operate from overlapping signing state," and that "lifecycle recovery can reintroduce previously consumed signing state unless the returning controller is restricted to capacity established as unspent" [33]. These are lab demonstrations rather than production breaches, but they quantify how easily routine operations (backup, snapshot, failover, restore) produce reuse even in engineered systems.

Two honest caveats to Maxwell's framing: (i) SHRINCS's stateless fallback means state loss degrades to 5,777-byte signatures rather than theft [1][6] — the footgun is specifically resuming *stateful* signing from rolled-back or chain-scanned state, which is exactly what the spec forbids; and (ii) the spec's "fresh addresses" defense (unique key per address, tiny per-key budgets) shrinks the blast radius for ordinary consumer wallets [42] — though it cannot cover address reuse, RBF re-signing, or unpublished signatures [6][42]. Maxwell's own companion position — that anti-footgun protections belong in wallets rather than in consensus rules — points the same direction: the compact path is safe to use only once the wallet layer earns it [11].

---

## 5. Bottom line (5 bullets)

- A stateful SHRINCS signer must maintain a per-key monotonic counter committed to durable, rollback-resistant storage *before* each signature, must never restore it from backup, and MUST fall back to the stateless 5,777-byte path whenever state is uncertain [1][42][6].
- Reuse of one counter/leaf exposes a WOTS+C one-time hash chain and enables forgery by any observer of the two signatures — silent, unrotatable, and demonstrable in practice [1][35].
- As of 2026-12-12, **no Bitcoin wallet or general-purpose HSM ships enforced stateful hash-based signing** — every public artifact is an experimental benchmark, branch, or demo [22][24][25]. The only shipping stateful-HBS enforcers are specialized code-signing HSMs (Thales Luna LMS/HSS; Utimaco XMSS), whose no-export/no-backup regime conflicts with Bitcoin's seed-backup model [28][16].
- Feasibility of the math is proven on shipping hardware (SHRINCS in 0.12–42 s across Coldcard, Ledger, Trezor, BitBox02, Jade, Passport Prime) — the missing piece is exclusively state enforcement [22][24][25][26].
- Maxwell's claim is fair and, if anything, conservative: the spec's own MUST-level requirements define the HSM-class properties he invokes [1][10]. Real incidents corroborate the reuse risk: Sony's PS3 code-signing key fell to a repeated ECDSA nonce in 2010 [30], Android Bitcoin wallets were swept after PRNG nonce reuse in 2013 [39], and 2026 failover experiments reproduced OTS reuse under routine operations [33]. Initial stateless-dominant usage is the rational expectation; P2MR+SHRINCS deployments should treat stateful signing as unavailable until a device with enforced monotonic state exists.

---

## Sources

[1] https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md — SHRINCS BIP draft (SHRINCS/shrincs-bip SHRINCS.md)
[2] https://github.com/bitcoin/bips/pull/2407 — BIP draft: SHRINCS semi-stateful scheme (PR 2407, opened 2026-12-10)
[3] https://github.com/SHRINCS/shrincs-bip — SHRINCS/shrincs-bip staging repo
[4] https://nickler.ninja/blog/2026/08/26/bip-shrincs — Jonas Nick: BIP SHRINCS announcement (2026-08-26)
[5] https://github.com/BlockstreamResearch/shrincs-specification — BlockstreamResearch/shrincs-specification (2026-04-16)
[6] https://www.ledger.com/blog-shrincs-bitcoin-post-quantum-migration — Ledger CTO on SHRINCS and Bitcoin post-quantum migration
[7] https://delvingbitcoin.org/t/hashcover-safeguard-ecc-break-with-mimimal-change/3559 — Delving: Hashcover thread (2026-12-11)
[8] https://delvingbitcoin.org/t/design-for-a-bitcoin-cryptography-upgrade/3338 — Delving: Design for a Bitcoin cryptography upgrade (2026-12-07)
[9] https://delvingbitcoin.org/t/shrimps-2-5-kb-post-quantum-signatures-across-multiple-stateful-devices/2355 — Delving: SHRIMPS multiple stateful devices
[10] https://delvingbitcoin.org/t/hashcover-safeguard-ecc-break-with-mimimal-change/3559/12 — gmaxwell post #12, Hashcover thread (2026-12-12)
[11] https://citadelwire.com/posts/2026-12-12-030859 — CitadelWire editor wire on Maxwell posts #12/#14 (2026-12-12)
[12] https://www.ledger.com/blog-preparing-post-quantum-cryptography — Ledger: What Ledger Is Doing To Prepare for PQC (2026-12-03)
[13] https://trezor.io/guides/trezor-devices/trezor-safe-7/going-quantum-our-choices-for-trezor-safe-7-s-quantum-readiness — Trezor Safe 7 quantum readiness guide
[14] https://qdaycountdown.com/crypto/is-trezor-quantum-safe — qdaycountdown: Trezor PQ signing status (reviewed 2026-12-02)
[15] https://deployopen.com/post-quantum/readiness/hardware-security-modules/yubihsm/requirements — DeployOpen: YubiHSM PQ requirements (checked 2026-12-03)
[16] https://github.com/PQCA/wg-readiness-tracking/blob/main/hsm.md — PQCA wg-readiness-tracking HSM table
[18] https://aws.amazon.com/security/post-quantum-cryptography/migrating-to-post-quantum-cryptography — AWS migration to PQC page (KMS/CloudHSM ML-DSA)
[19] https://postquantumfield.com/blog/aws-vs-azure-vs-google-cloud-post-quantum-cryptography — PostQuantumField: AWS vs Azure vs Google PQ support (updated 2026)
[20] https://learn.microsoft.com/en-us/azure/key-vault/managed-hsm/about-keys-details — Azure Managed HSM key types (updated 2026-05-22)
[21] https://www.postquantumfield.com/blog/azure-post-quantum-support-2026 — PostQuantumField: Azure PQ support (updated 2026-12-08)
[22] https://blog.coinkite.com/coldcard-post-quantum-signature-benchmarks — Coinkite: Coldcard PQ signature benchmarks (2026-12-08)
[23] https://crypto.world/news/coinkite-coldcard-post-quantum-signature-benchmarks — crypto.world: Coinkite benchmarks, PR 882 experimental (2026-12-08)
[24] https://blog.blockstream.com/hardware-wallets-post-quantum-signatures — Blockstream: PQ signatures on 4 hardware wallets (2026-08-19)
[25] https://cryptobriefing.com/hardware-wallet-quantum-resistant-bitcoin-transactions — Crypto Briefing: Passport Prime PQ signing demo (2026-12-07)
[26] https://www.tokenpost.com/news/technology/72717 — TokenPost: Ledger+Foundation PQ signing on SHRINCSnet (2026-12-10)
[28] https://www.thalesdocs.com/gphsm/luna/7/docs/network/Content/sdk/extensions/pqc/LMS_and_HSS.htm — Thales Luna docs: LMS and HSS mechanisms (firmware 7.8.9+)
[29] https://csrc.nist.gov/projects/stateful-hash-based-signatures — NIST CSRC: Stateful Hash-Based Signatures (SP 800-208)
[30] https://arstechnica.com/gaming/2010/12/ps3-hacked-through-poor-implementation-of-cryptography — Ars Technica: PS3 hacked through poor cryptography (2010-12)
[33] https://arxiv.org/html/2612.06728 — arXiv 2612.06728: Stateful PQ sigs under failover (Dec 2026)
[35] https://laoutaris.cc/blog/xmss_lms_guide — Laoutaris: XMSS/LMS guide, deliberate OTS-reuse forgery demo
[36] https://enterprise.ledger.com/news/why-the-nsas-post-quantum-guidance-matters-when-choosing-custody-technology-what-to-ask-your-vendor — Ledger Enterprise: NSA PQ guidance, custody vendor questions
[37] https://www.ledger.com/blog-post-quantum-cryptography-ledger-sdk — Ledger SDK: ML-KEM & ML-DSA implementation guide (2026-06-07)
[39] https://arstechnica.com/information-technology/2013/08/google-confirms-critical-android-crypto-flaw-used-in-5700-bitcoin-heist — Ars Technica: Android crypto flaw used in $5,700 Bitcoin heist (2013-08)
[41] https://onchainbeat.com/news/2026/12/james-o-beirne-s-hashcover-bitcoin-quantum-plan-drops-p-521-and-tripwire — OnchainBeat: Hashcover drops P-521 and tripwire (2026-12-12)
[42] https://github.com/SHRINCS/shrincs-bip/blob/main/docs/state.md — SHRINCS State Management Guide (docs/state.md)
