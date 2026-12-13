# faktory-pool-v3 - empirical PoC battery (clarinet-sdk)

Target: `contracts/faktory-pool-v3.clar` @ 520d8672 (410 lines, clarity_version 7, epoch latest).
Contract sha256 (unchanged, never modified): `02582cca1fd96abdbbf9b255ec0b60fac8af71802db8d493e667b8883524aa49`

## Verdict

**does NOT reproduce (value extraction / accounting / bounds / token handling / init-admin / arithmetic all hold)**

No Critical, High, or exploitable Medium finding. Every adversarial sequence the brief asks about
leaves the attacker strictly negative, reserves match actual transfers exactly on every call, all
bounds reverts are atomic, and an independent TS BigInt reimplementation of both quote functions
matches the contract on every single call in the battery. Three Info findings below.

## Results

- 22 battery tests + 1 scaffold example: **23 passed** - identical across 5 consecutive runs
  (`env -u PYTHONPATH npx vitest run` from the repo root; node v26.7.0, clarinet-sdk-wasm 4.3.0, vitest 5.1.2).
- Full verbatim probe output: `battery-verbatim.log`.

## Bounty-point mapping (all empirically executed)

| Brief point | Battery evidence (verbatim numbers in battery-verbatim.log) |
|---|---|
| 1. value extraction | 60-trade micro-loop: spent 60,000 sBTC-sats, recovered 59,552, net **-448**. Buy+sell round trip of 1,000,000 sats: out 992,292, net **-7,708**, Faktory fees exactly 1,993 (1,000 buy + 993 sell). 20x add/remove loop at a shifted ratio with odd LP size: net **(-20,-20)** on both assets (ceil/floor spread). |
| 2. accounting | Pool sBTC balance == reserve-sbtc and pool token balance == reserve-token **exactly** after every step of a mixed buy/sell/add/remove sequence; per call, reserve delta == actual transferred amounts; FAKTORY fee payout == returned fee exactly. The 0.3% LP rebate is charged through the curve pricing (trader receives fewer tokens than pro-rata), NOT as untracked balance - reserves track full receipts. |
| 3. bounds | buy (min-token-out+1), sell (min-sbtc-out+1), add (max-sbtc-1), remove (min-sbtc+1) all revert (err u407) with **zero balance movement and unchanged reserves** (atomic). |
| 4. token handling | decoy SIP-010 on buy/sell/add-liquidity -> err u408, nothing moves. with-ft allowances are consumed exactly (declared amount == transferred amount on all as-contract paths). Gate: contract caller blocked (err u403) while gated, direct wallet passes, approve-caller/revoke-caller cycle enforced, admin fns deployer-only (u403). |
| 5. init/admin | non-deployer initialize-pool -> u403; second init -> u403; entire LP supply (21,000,000) held by the burn address SP000000000000000000002Q6VF78; deployer retains 0 LP; reserves after init exactly (21,000,000 sBTC-sats, 999,999,999,000,000 token units). |
| 6. arithmetic | TS BigInt reimplementation of get-exchange-quote (buy and sell), get-liquidity-quote-ceil and -floor asserted **per call** (~200 calls) against the contract's returned values. No path overflows u128 at realistic magnitudes (1e15-token supplies); Clarity overflow panics are safe (revert, not wrap). |

## Findings (all Info)

### F1 - Info: uninitialized-pool dust buy panics DivisionByZero in the read-only quote
`buy` evaluates `(get-exchange-quote sbtc-in true)` in its `let` BEFORE check-token. With reserves
(0,0) and sbtc-in <= 1, in-after-rebate floors to 0 and the curve denominator is 0:

```
Runtime(DivisionByZero, Some([FunctionIdentifier { identifier: "...faktory-pool-v3:buy" },
FunctionIdentifier { identifier: "_native_:special_let" },
FunctionIdentifier { identifier: "...faktory-pool-v3:get-exchange-quote" },
FunctionIdentifier { identifier: "_native_:special_let" },
FunctionIdentifier { identifier: "_native_:native_div" }]))
```

No value loss: the tx reverts, reserves stay (0,0), balances untouched (asserted in the battery).
With sbtc-in >= 2 pre-init, check-token fires first (err u408 - token-contract constant is the burn
address until initialize-pool), so no buyer can donate into an uninitialized pool. Post-init both
reserves are strictly positive until a full LP drain, and even then the same panic only hits the
caller. Suggested fix (cosmetic): move check-token / a pool-opened assert ahead of the quote.

### F2 - Info: wrong-asset-name init bricks the BUY and REMOVE paths, not sell
`initialize-pool` stores `asset` unchecked. On a second pool instance initialized with
asset-name "wrong-asset" (correct token contract): `buy` -> err u128, `remove-liquidity` -> err
u128 (with-ft custody mismatch against the stored name; LP still held, nothing moved - both
asserted), while `add-liquidity` and `sell` keep working (inbound trait transfers; sell's outbound
sBTC uses the correct SBTC allowance). Effect: LPs cannot withdraw (no sweep function), buyers
cannot enter, sellers keep draining sBTC. Deployer-only misconfiguration, self-inflicted -> Info;
at most Medium-conditional on operator error under the brief's "stuck funds" rubric.

### F3 - Info: response schema asymmetry between buy and sell
`buy` returns `amount-out` = gross curve amount; `sell` returns `amount-out` = NET post-fee
payout (sbtc-out) while `fee` is reported separately in both. No accounting or value impact
(reserves, fees and payouts all verified exact); a footgun for router integrations reading the
fields symmetrically.

### F4 - Info: dust sell reverts cleanly
sell of 1,000 token units (curve credits 0 sBTC-out) -> (err u3) with zero balance movement.
No dust-skimming path exists in either direction; rounding in every quote/LP op floors toward the
pool (ceil on add, floor on remove, floor on trade outputs - the only trader-favorable floor is
fee-in, worth < 1 sat per trade).

## SIMULATIONS & DEVIATIONS

1. **Launch token**: local faithful SIP-010 stub (`tests/contracts/launch-token.clar`, impl-trait
   of the mainnet trait, exact-amount moves, open faucet-mint for funding). The real launch token
   does not exist yet; the brief scopes the template to standard exact-amount SIP-010s.
2. **sBTC**: the REAL mainnet sbtc-token, emulated by clarinet itself once the session epoch is
   >= 3.0. Wallets/deployer funded by clarinet's native configured `sbtc_balance` mint
   (1,000,000,000 sats per simnet account, `settings/Devnet.toml`). No sBTC stub, no sBTC code
   modified; every pool-side sBTC move executes the real contract's transfer.
3. **Pool deployment**: deployed in-test via `simnet.deployContract` from the byte-identical
   source `contracts/faktory-pool-v3.clar` (sha256 above) - guarantees deploy-after-sBTC-setup
   and enables the second-instance wrong-asset probe. The audited file is never modified.
4. **epoch-boot** (`tests/contracts/epoch-boot.clar`): trivial read-only contract at
   clarity_version 7 / epoch latest that pins the simnet session to the latest epoch at init
   (required for Clarity 7 deploys and the sBTC emulation).
5. **Clarinet.toml**: pool entry commented out (replaced by the in-test deploy), trait requirement
   kept. The wrong-asset probe uses a second instance deployed from the same source.
6. Permissionless-path note: trades were exercised both directly (wallet) and through a forwarding
   contract (gate cycle test); no authorisation shortcuts were used in the value-extraction or
   accounting runs.

## Reproduce

```
npm install
env -u PYTHONPATH npx vitest run        # Windows box: env -u PYTHONPATH required
# expected: Test Files 2 passed (2), Tests 23 passed (23)
```

Run 5+ times to confirm determinism (block-independent: simnet resets per test; all asserts are
exact BigInt equality, no floating point, no timing).

Files added by this audit: `tests/poc-battery.test.ts`, `tests/contracts/launch-token.clar`,
`tests/contracts/decoy-token.clar`, `tests/contracts/epoch-boot.clar`, `battery-verbatim.log`,
this file. Modified: `Clarinet.toml` (scaffold comments + epoch-boot entry). Untouched:
`contracts/faktory-pool-v3.clar` (sha256 above).
