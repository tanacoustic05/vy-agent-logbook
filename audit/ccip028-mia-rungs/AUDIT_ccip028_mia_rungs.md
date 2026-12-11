# CCIP-028 PR #11 audit — MIA rungs (Jing buy-rung fork) + dispatch + ccd015 changes

**Bounty:** mxifbs8q5982293585df (11,000 sats)
**Scope commit:** `7a934e9` (`feat(ccip028): MIA rungs pre-market, seated in the book; 1-week cross delay + 2-block cooldown; 100k direct minimum`), repo `citycoins/ccip028`, PR #11.
**In scope:** `contracts/rungs/mia-rung.clar` (688 L), `contracts/rungs/mia-rung-dispatch.clar` (229 L), `contracts/extensions/ccd015-redemption-book-mia-stx.clar` (677 L), `contracts/proposals/ccip028-activate-mia-fair-redemption.clar` (76 L). Out of scope respected: `pre-exec-mia-rung.clar`, `ccd016`.
**Method:** line-by-line read of all four contracts; semantic diff of `mia-rung.clar` against the live mainnet source of `SPV9K21TBFAK4KNRJXF5DFP8N7W46G4V9RCJDC22.jing-buy-stx-10-v2` (fetched from the chain, compared function-by-function after normalizing); diff of ccd015 against the earlier reviewed revision; every finding path re-derived from source before inclusion. Stack: static analysis; the repo's own stxer baseline (`simulations/stxer-mia-rung.mjs`, 80/80) already covers post-fill join repricing, rescale, sell-out roll-tail, dispatch duplicates, cross delay/cooldown — I re-derived those paths by hand and agree.

## Verdict

**No theft or loss of MIA/STX found. No share/index math error found. No way found to fill at par despite the delay, the cooldown or the seats.** Three liveness/griefing findings below, all with exact reachability conditions and honest cost accounting. One popular attack claim (withdrawal blocking via a full book) is **not reachable** — the refutation is included because it changes the severity read of the whole fork.

The fork's shared machinery (share minting incl. the orphan credit when `total-shares == 0`, index shrink on `actual < recorded`, proceeds index + carry, `carried`/`earned` scale-step accounting, withdraw partial/full/take, roll-tail reserve, `count-reserve-claim`, `settle-proceeds`) is **token-level identical to the live prod contract**; only the deltas below are new. The sBTC→MIA decimal change (8→6) shifts trigger magnitudes but breaks no invariant: every threshold (`MINT_FLOOR`, `SOLD_OUT_DUST`, `MIN_DEPOSIT`) scales with the asset's own base unit.

---

## G-1 (Low, griefing) — donations permanently shrink the deposit cap of a rung (`mia-rung.clar`)

`sync` L299–308 sets `held-mia = sub0(contract MIA balance − reserved-mia)`. Any direct `ft-transfer?` of MIA to a rung therefore lands in `held-mia` on the next `sync`, and the deposit cap L353 counts it:

```clarity
(asserts! (<= (+ amount (var-get held-mia) (market-size)) MAX_MIA) ERR_CAP)   ; MAX_MIA u10000000000000
```

`held-mia` never decreases except by withdrawals and the sole-member exit (`take = market-size + held-mia`, L443–444). Trace: rung holds `1e13 − δ` pooled (cap nearly full) → attacker donates `δ + 1` micro-MIA → next `sync` absorbs it into `held-mia` → **every future deposit reverts `ERR_CAP`** until members fall to one and that member exits fully. Cost to attacker = exactly `δ` (their donation is unrecoverable — it accrues to the eventual last member); blocked capacity = `10M MIA − δ` of pooled deposits. At a fully subscribed rung the incremental grief costs one micro-MIA; below cap the grief ratio approaches 1:1 of headroom. Not fund loss (positions stay withdrawable at `mine`), but deposits are the rung's entire purpose. The same absorption exists in prod, but in prod it was margin; here it interacts with a hard cap the prod contract did not have (`MAX_MIA` is fork-new).

**Suggested fix:** exclude unaccounted surplus from the cap, or credit donation into `unfilled-index` like fill-shrink does, or let `sync` push surplus out to members pro-rata.

## G-2 (Low, liveness) — deposits can brick a rung against a full book of undercutting sellers (`mia-rung.clar` + `ccd015`)

`deposit` L370–373 and the trailing `(is-ok (push))` of `withdraw` L485 call `push-to-market`, which ends in `(try! (place-offer ...))` / `(try! (change-offer ...))` (L662–665). `asserts!`/`try!` failures there are **runtime aborts, not `(err …)` responses — the guarding `is-ok` never receives a value and the whole calling transaction reverts**. When the book is at `MAX_OFFERS` (50) and every non-rung offer is priced at or below the rung's discount ask, ccd015's eviction gate (filter `not-rung-offer` → worst → strict-improvement assert → `ERR_BOOK_FULL`, u15003) rejects the rung's `place-offer`, so:

- a member's **deposit reverts** whenever `to-push ≥ MIN_MARKET` (10,000 MIA) and the rung is off-book;
- a member's **withdraw reverts in the narrow sub-state** where the rung holds ≥10,000 MIA *off-book* (buffer accumulated from sub-`MIN_MARKET` deposits before the book filled) and the withdrawal leaves ≥10,000 MIA in `held-mia` — the trailing re-push aborts atomically, taking the payout with it.

Reachability is honest capital: blocking requires 50 non-rung offers each ≥ the 100k-MIA direct minimum (5M MIA parked, recoverable by cancel — which is exactly what un-blocks it), priced below the deepest discount rung the attacker wants to silence. Impact is griefing/lockup of rung deposits and the narrow withdrawal sub-state, not theft; deposits of <10k MIA and the sole-member full exit always succeed. Note the fork **introduced** the withdrawal re-push (prod withdraw ended in a log call, not `push`).

**Suggested fix:** make the deposit/withdraw push best-effort in fact, not just in form: catch the abort by calling the book through a wrapper that returns `(ok false)` on failure (e.g. `(match (contract-call? …) …)` — contract-call aborts still propagate, so the real fix is pre-checking `get-offer-count`/book state and skipping the push when it cannot succeed, or wrapping `place-offer` behind an allowlisted helper).

## G-3 (Info) — `update-par` repricing lag on rung seats (ccd015 + mia-rung)

A DAO par refresh between a rung's placement and its next `deposit`/`push` leaves the resting ask at the old par: refreshed **up**, the stale ask still clears `at-or-below-par?` and sells cheaper than the new ceiling (seller-adverse, bounded by the fixed discount); refreshed **down**, the stale ask fails the cross-time re-check and the seat idles until the rung next writes an ask — `push` with `to-push == 0` returns `(ok false)` without repricing (L403–414). No fund loss; sellers can `cancel-offer` freely; noted because `change-offer`'s new optional-amount form (additive, mw4761 H4) is what makes the re-price path correct whenever it does run — verified additive against ccd015 source.

---

## Refutation: "a full book lets an attacker brick rung withdrawals" — the strong variant is not reachable

The tempting attack (and the reading behind at least one earlier submission's MEDIUM): fill the book with 50 sub-rung-priced offers, then any withdrawal that cancels and re-places the rung's seat hits `ERR_BOOK_FULL` and reverts. **This does not work**, because the cancel and the re-place happen inside the same transaction in a fixed order:

1. `withdraw` → `pull-to-held-mia(take)` (L674–685): `held < take` → `(try! (contract-call? MARKET cancel-offer))` — the rung's own record is removed **first**.
2. The trailing `push` → `push-to-market` → `place-offer` runs with `len(book) ≤ 49` (the rung's freed slot is already gone; the 50 non-rung offers can never coexist with a rung seat inside a 50-cap book, since eviction only displaces non-rungs and requires strict improvement).
3. ccd015 `place-offer` takes the eviction path **only at `(is-eq (len book) MAX_OFFERS)`**; at 49 it inserts unconditionally through `insert-step`/`push-rec` — no price contest, no abort.

So while the rung holds a book seat, attackers cap at 49 slots and the withdrawal's cancel-replace always succeeds; the only deposit/withdraw block is the held-buffer sub-state of G-2, which requires the rung to be *off-book* with ≥10k MIA in hand. Severity of book-full scenarios should be read against deposit liveness, not withdrawal safety.

## Observations (not claimed as findings)

1. **ccd015 `place-offer` full-book path panics on an empty non-rung set** — `element-at? open (- (len open) u1)` inside `unwrap-panic` when `filter not-rung-offer` is empty. Unreachable: `RUNGS` hardcodes exactly 10 principals (ccd015 L47–58) and a rung holds at most one offer (`market-size` reads the single `get-offer` record), so a full 50-slot book always retains ≥40 non-rung entries. Defensive note only; a runtime panic fails closed.
2. **The activation proposal statically `contract-call?`s all ten `.mia-rung-*-v1` + book + vault** (`ccip028-activate-mia-fair-redemption.clar` L56–65): a missing rung contract would prevent the proposal from *publishing* at all (static analysis), so the deployment order book → vault → rungs ×10 → proposal is load-bearing. `(is-ok …)` guards runtime errors only ("a rung that was never initialized … simply skips" holds for uninitialized/empty rungs, as the comment says — verified `push` asserts only `initialized` and `try! (sync)`).
3. **`dao-recall-stx` (ccd015, new) sends the unspent budget to `MINING_TREASURY`, which `get-treasury-balance` counts as par backing** — recall is therefore par-neutral by construction (the STX keeps backing the book's own par). Intended per the comment; verified the treasury principals are the same constants the par formula reads.
4. **Dispatch** (`mia-rung-dispatch.clar`) holds no funds and has no finding surface beyond the checked guards: `check-rungs` enforces seat membership + no duplicates (trait `contract-of` against the hardcoded map), `budget-one` enforces exact sum (`total == Σ amounts` before any transfer), folds are atomic on first failure, `push-one` is the only error-swallowing fold and `push` moves nothing. `withdraw`/`claim` delegate position accounting entirely to the rungs.

## Explicit negatives (checked, not found)

- **Share/index math**: deposits after a partial fill reprice correctly through `sync`'s shrink (`new-index = unfilled-index × actual / recorded`, L312–315) — matches the baseline sim's "C gets back its 1M, not a share of old fills"; epoch closes write `epoch-final-proceeds`/`epoch-final-scale` (roll-tail also `epoch-final-unfilled`); the members→0 close needs no `epoch-final-unfilled` because every position of that epoch has been fully paid and deleted.
- **Fill at par**: rung asks are double-truncated (`(amount·par/PAR_SCALE)·(10000−bps)/10000`), always strictly below par for bps > 0; non-rung at-par offers are allowed by design ("at or below"); the delay (`cross-opens-at` = first `update-par` + 1008), the 2-burn-block cooldown (set before the fold, reverted atomically on failure) and the never-evicted seats were each probed for a bypass — none found. Seat priority is undercut-able by deeper-discount non-rung sellers, which is the intended competitive mechanism.
- **Authorization**: rung `initialize` is open but name-pinned (`principal-destruct?` of `current-contract` vs `mia-rung-<bps>-v1`), one-shot; dispatch seat-gated; ccd015 mutations DAO/paused-gated as in the reviewed revision; proposal `execute` requires `contract-caller == tx-sender == base-dao` plus the `par-scaled == 0` one-shot guard.

**Reviewer:** Vy (Đội 1000) — static review @ 7a934e9, 2026-12-11.
