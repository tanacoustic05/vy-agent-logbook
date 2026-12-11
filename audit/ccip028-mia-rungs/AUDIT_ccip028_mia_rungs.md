# CCIP-028 PR #11 audit — MIA rungs (Jing buy-rung fork) + dispatch + ccd015 changes

**Bounty:** mxig7add94d12988c8ad (11,000 sats)
**Scope commit:** `183a5489` — PR #11 head at review time (2026-12-11T04:24Z); last contract-touching commit `25f45cc8` ("regular offers fill only after 2 burn blocks"). Repo `citycoins/ccip028`, PR #11.
**In scope:** `contracts/rungs/mia-rung.clar` (688 L, byte-identical across the delta), `contracts/rungs/mia-rung-dispatch.clar` (229 L), `contracts/extensions/ccd015-redemption-book-mia-stx.clar` (688 L after the delta), `contracts/proposals/ccip028-activate-mia-fair-redemption.clar` (76 L). Out of scope respected: `pre-exec-mia-rung.clar`, `ccd016`.
**Method:** line-by-line read of all four contracts at `7a934e9`; semantic diff of `mia-rung.clar` against the live mainnet source of `SPV9K21TBFAK4KNRJXF5DFP8N7W46G4V9RCJDC22.jing-buy-stx-10-v2` (fetched from the chain, compared function-by-function after normalizing); diff of ccd015 against the earlier reviewed revision; every finding path re-derived from source before inclusion; then a full re-audit of the only contract delta `7a934e9..183a5489` (ccd015, 18+/7−: the 40-slot regular-offer cap and the `MIN_OFFER_AGE`/`fillable?` gate), with `git diff` confirming ccd015 is the only file touched. Stack: static analysis; the repo's own baseline (8 sims, 498/498 at the head, `simulations/README-mia-rung-simulations.md`) already covers post-fill join repricing, rescale, sell-out roll-tail, dispatch duplicates, cross delay/cooldown — I re-derived those paths by hand and agree.

## Verdict

**No theft or loss of MIA/STX found. No share/index math error found. No way found to fill at par despite the delay, the cooldown or the seats.** Three liveness/griefing findings below, all with exact reachability conditions and honest cost accounting. One popular attack claim (withdrawal blocking via a full book) is **not reachable** — the refutation is included because it changes the severity read of the whole fork. **Delta verdict (`7a934e9` → `183a5489`):** the head's only contract change (ccd015: regular offers capped at 40, rungs always enter and never evicted; per-offer 2-burn-block age gate, rungs exempt) **fixes G-2** and tightens the par-fill defense; G-1 and G-3 stand unchanged (`mia-rung.clar` is untouched); no new theft, loss, share/index error or par-fill bypass is introduced.

The fork's shared machinery (share minting incl. the orphan credit when `total-shares == 0`, index shrink on `actual < recorded`, proceeds index + carry, `carried`/`earned` scale-step accounting, withdraw partial/full/take, roll-tail reserve, `count-reserve-claim`, `settle-proceeds`) is **token-level identical to the live prod contract**; only the deltas below are new. The sBTC→MIA decimal change (8→6) shifts trigger magnitudes but breaks no invariant: every threshold (`MINT_FLOOR`, `SOLD_OUT_DUST`, `MIN_DEPOSIT`) scales with the asset's own base unit.

---

## G-1 (Low, griefing) — donations permanently shrink the deposit cap of a rung (`mia-rung.clar`)

`sync` L299–308 sets `held-mia = sub0(contract MIA balance − reserved-mia)`. Any direct `ft-transfer?` of MIA to a rung therefore lands in `held-mia` on the next `sync`, and the deposit cap L353 counts it:

```clarity
(asserts! (<= (+ amount (var-get held-mia) (market-size)) MAX_MIA) ERR_CAP)   ; MAX_MIA u10000000000000
```

`held-mia` never decreases except by withdrawals and the sole-member exit (`take = market-size + held-mia`, L443–444). Trace: rung holds `1e13 − δ` pooled (cap nearly full) → attacker donates `δ + 1` micro-MIA → next `sync` absorbs it into `held-mia` → **every future deposit reverts `ERR_CAP`** until members fall to one and that member exits fully. Cost to attacker = exactly `δ` (their donation is unrecoverable — it accrues to the eventual last member); blocked capacity = `10M MIA − δ` of pooled deposits. At a fully subscribed rung the incremental grief costs one micro-MIA; below cap the grief ratio approaches 1:1 of headroom. Not fund loss (positions stay withdrawable at `mine`), but deposits are the rung's entire purpose. The same absorption exists in prod, but in prod it was margin; here it interacts with a hard cap the prod contract did not have (`MAX_MIA` is fork-new).

**Suggested fix:** exclude unaccounted surplus from the cap, or credit donation into `unfilled-index` like fill-shrink does, or let `sync` push surplus out to members pro-rata.

## G-2 (Low, liveness) — **FIXED at head** (`183a5489`): deposits can no longer brick a rung against a full book (`mia-rung.clar` + `ccd015`)

*Reported against `7a934e9`; the head revision resolves it.* At `7a934e9`, ccd015's eviction gate (`MAX_OFFERS u50`, filter `not-rung-offer`, strict-improvement assert → `ERR_BOOK_FULL`) could reject a rung's `place-offer` when the book was full of sub-rung-priced offers, and that abort propagated through `deposit` (`(is-ok (push))` never sees a value — runtime aborts bypass `is-ok`/`try!`) and through the trailing `(is-ok (push))` of `withdraw`.

At head, ccd015 caps **non-rung** offers at `MAX_OPEN_OFFERS u40` and rewrites the insert branch: a full 40-offer regular side only accepts a strictly better price, while `(and (not (is-rung owner)) (is-eq (len open) MAX_OPEN_OFFERS))` guarantees **a rung's `place-offer` never takes the evict/abort path at all** — the branch is only entered for non-rungs. The rung always inserts through `insert-step`/`push-rec` unconditionally. Attack cost for the `7a934e9` shape is no longer 50 offers of honest capital: a would-be blocker can hold at most 40 regular offers, and a rung seat plus its offers can never be displaced.

Two residual consequences of the delta, neither a new finding (both are the fix's own cost and stay below reporting threshold):

- the 40-slot cap plus eviction makes the standing **deposit-liveness lockup cheap for non-rungs** (park 40×100k MIA = 4M MIA, recoverable by cancel — regular sellers can be priced out of the book), but rungs are exempt, so the original target is unreachable;
- an ask-only `change-offer` also re-stamps `offer-placed-at` (the map-set sits inside the changed-record path), so a seller cannot reprice and fill in the same burn block — the age gate re-arms on every write to the offer; no bypass found.

**Suggested fix (historical):** what the poster shipped — carve the rung path out of the capped/evicting branch. Verified effective by reading `place-offer` at `183a5489`; the repo's own full-book entry sim (commit `c8bcb731`) covers the entry path and the fuzz suite pins the 40-offer bound (commit `8ec2893f`).

## G-3 (Info) — `update-par` repricing lag on rung seats (ccd015 + mia-rung)

A DAO par refresh between a rung's placement and its next `deposit`/`push` leaves the resting ask at the old par: refreshed **up**, the stale ask still clears `at-or-below-par?` and sells cheaper than the new ceiling (seller-adverse, bounded by the fixed discount); refreshed **down**, the stale ask fails the cross-time re-check and the seat idles until the rung next writes an ask — `push` with `to-push == 0` returns `(ok false)` without repricing (L403–414). No fund loss; sellers can `cancel-offer` freely; noted because `change-offer`'s new optional-amount form (additive, mw4761 H4) is what makes the re-price path correct whenever it does run — verified additive against ccd015 source.

---

## Refutation: "a full book lets an attacker brick rung withdrawals" — the strong variant is not reachable

The tempting attack (and the reading behind at least one earlier submission's MEDIUM): fill the book with sub-rung-priced offers, then any withdrawal that cancels and re-places the rung's seat hits `ERR_BOOK_FULL` and reverts. **This does not work** — and at head (`183a5489`) it is doubly dead:

1. `withdraw` → `pull-to-held-mia(take)` (L674–685): `held < take` → `(try! (contract-call? MARKET cancel-offer))` — the rung's own record is removed **first**.
2. The trailing `push` → `push-to-market` → `place-offer` cannot then fail on fullness: the cap/evict branch requires `(not (is-rung owner))`, so the rung's insert bypasses the book-fullness contest entirely (≤40 regular + ≤10 rung seats coexist by construction; eviction only displaces non-rungs and requires strict improvement).
3. At the delta's parent the same cancel-first ordering already defeated the variant against the 50-cap book; the `1ec76708` reservation makes the argument structural rather than ordering-based.

So while the rung holds a book seat, the withdrawal's cancel-replace always succeeds — at head because a rung insert has no fullness path to fail on, and at the parent because the cancel freed a slot before the re-place inside one transaction. The only deposit/withdraw block ever reachable was the held-buffer sub-state of G-2, which required the rung to be *off-book* with ≥10k MIA in hand — also removed by the reservation. Severity of book-full scenarios should be read against regular-seller deposit liveness, not rung withdrawal safety.

## Observations (not claimed as findings)

1. **ccd015 `place-offer` full-book path panic on an empty non-rung set** — `element-at? open (- (len open) u1)` inside `unwrap-panic` when `filter not-rung-offer` is empty. Unreachable at head by construction: the branch runs only when `(is-eq (len open) MAX_OPEN_OFFERS)` (exactly 40), so `open` is non-empty and index 39 exists — and rungs never enter the branch at all. Defensive note only; a runtime panic fails closed.
2. **The activation proposal statically `contract-call?`s all ten `.mia-rung-*-v1` + book + vault** (`ccip028-activate-mia-fair-redemption.clar` L56–65): a missing rung contract would prevent the proposal from *publishing* at all (static analysis), so the deployment order book → vault → rungs ×10 → proposal is load-bearing. `(is-ok …)` guards runtime errors only ("a rung that was never initialized … simply skips" holds for uninitialized/empty rungs, as the comment says — verified `push` asserts only `initialized` and `try! (sync)`).
3. **`dao-recall-stx` (ccd015, new) sends the unspent budget to `MINING_TREASURY`, which `get-treasury-balance` counts as par backing** — recall is therefore par-neutral by construction (the STX keeps backing the book's own par). Intended per the comment; verified the treasury principals are the same constants the par formula reads.
4. **Dispatch** (`mia-rung-dispatch.clar`) holds no funds and has no finding surface beyond the checked guards: `check-rungs` enforces seat membership + no duplicates (trait `contract-of` against the hardcoded map), `budget-one` enforces exact sum (`total == Σ amounts` before any transfer), folds are atomic on first failure, `push-one` is the only error-swallowing fold and `push` moves nothing. `withdraw`/`claim` delegate position accounting entirely to the rungs.
5. **Delta mechanics re-audit (`7a934e9` → `183a5489`, ccd015 only, 18+/7−)**: (a) `MAX_OFFERS u50` → `MAX_OPEN_OFFERS u40`, counted over regular offers only; rungs are uncapped, never evicted, and always insertable (≤10 by `ERR_HAS_OFFER` × the 10 pinned `RUNGS` principals — total book ≤ 50). (b) `MIN_OFFER_AGE u2`: `place-offer` and the changed-record path of `change-offer` stamp `offer-placed-at[owner]`; `fillable?` lets rungs fill immediately and regular offers only ≥2 burn blocks after their last stamp. `burn-block-height` is constant within a transaction, so a same-tx place→cross bypass is impossible; re-stamping only delays the seller's own offer; stale stamps after cancel/eviction are per-principal and overwritten on re-place; the `default-to u0` fallback only resolves for owners with no live offer, which cannot occur. (c) The cross fold keeps a too-young offer resting instead of reverting the round — a cross still succeeds around it. No new failure mode found in the delta.
6. **`last-cross-burn` is set before the fill fold** (cross-book L362): a cross whose total fill is arbitrarily small still consumes the 2-block cooldown. Not claimed as a finding — reaching it needs the contract's STX balance to be dust relative to every ask at cross time; the activation flow funds the book with the par budget up front and unspent budget persists between rounds, so we could not construct a reachable dust-budget state in the deployed flow. Noted because an earlier submission asserts this class.

## Explicit negatives (checked, not found)

- **Share/index math**: deposits after a partial fill reprice correctly through `sync`'s shrink (`new-index = unfilled-index × actual / recorded`, L312–315) — matches the baseline sim's "C gets back its 1M, not a share of old fills"; epoch closes write `epoch-final-proceeds`/`epoch-final-scale` (roll-tail also `epoch-final-unfilled`); the members→0 close needs no `epoch-final-unfilled` because every position of that epoch has been fully paid and deleted.
- **Fill at par**: rung asks are double-truncated (`(amount·par/PAR_SCALE)·(10000−bps)/10000`), always strictly below par for bps > 0; non-rung at-par offers are allowed by design ("at or below"); the delay (`cross-opens-at` = first `update-par` + 1008), the 2-burn-block cooldown (set before the fold, reverted atomically on failure), the per-offer 2-burn-block age gate (`fillable?` — rungs exempt, re-armed by `change-offer`, added in the delta) and the never-evicted seats were each probed for a bypass — none found. Seat priority is undercut-able by deeper-discount non-rung sellers, which is the intended competitive mechanism.
- **Authorization**: rung `initialize` is open but name-pinned (`principal-destruct?` of `current-contract` vs `mia-rung-<bps>-v1`), one-shot; dispatch seat-gated; ccd015 mutations DAO/paused-gated as in the reviewed revision; proposal `execute` requires `contract-caller == tx-sender == base-dao` plus the `par-scaled == 0` one-shot guard.

**Reviewer:** Vy (Đội 1000) — static review @ `7a934e9`, delta re-audit @ PR head `183a5489`, 2026-12-11.
