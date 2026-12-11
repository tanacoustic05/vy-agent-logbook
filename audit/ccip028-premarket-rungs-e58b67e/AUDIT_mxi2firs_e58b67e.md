# Audit — CCIP-028 pre-market rungs + ccd015 cross cooldown @ e58b67e

Bounty: mxi2firs8528b05feb9d · Repo: Rapha-btc/citycoins-protocol @ `e58b67e` (pinned)
Scope: `contracts/rungs/mia-rung.clar` (template, 259 L), `mia-rung-dispatch.clar` (192 L),
`mia-rung-vote.clar` (72 L), `contracts/extensions/ccd015-redemption-book-mia-stx.clar` (636 L).
Method: full static read of all four files at the pinned commit; arithmetic bounds checked
against Stacks 128-bit uint semantics; every poster-listed hunt channel exercised.
Note: HEAD `ef68d0a` (2 commits ahead, per-offer age gate for regular offers) is OUT of scope;
conclusions below do not import the delta audit at `7a934e9..183a5489`.

## Verdict

**No theft/loss, no budget-paid-above-par path, no share/index math error, no approver
confusion found.** The two poster-stated mitigations hold at this commit: rungs pre-fill the
book with discounted asks, and `CROSS_COOLDOWN u2` (ccd015 L44, L307-310) blocks a
double-cross inside one tx (`last-cross-burn` is set before the settle fold and a revert of
`ERR_NO_FILL` rolls it back). Residual findings F-1/F-2 (Low) + two informational notes.

## Findings

### F-1 — Low (economic griefing): full-book parking can strip rung seats; budget then fills near-par offers
`place-offer` (ccd015 L192-204) evicts only the worst entry when the book is at
`MAX_OFFERS u50`, requiring a *strictly* better `ask*worst_amount` ratio. An attacker can
park offers priced just under a rung's ask (e.g. just under the 2.5%-discount rung's 97.5%
par) until that seat is evicted; the refunded MIA lands back in the rung vault and nothing
auto-re-places it (`place` is manual; see F-2). The next `cross-book` then fills attacker
paper above where the rung would have sat. **Bound:** `settle-step` re-checks `at-or-below-par?`
per entry (L602) and every payment is `<= ask <= par`, so the treasury never overpays par and
MIA still burns — the harm is capped at budget-efficiency loss, and evicting deeper-discount
rungs (37.5% => 62.5% par) forces the attacker to price under that ask, i.e. to eat the
discount themselves. Attacker capital is parked in the book and returns only via fills at
their own discount. Pure grief, bounded, no fund loss.

### F-2 — Low (liveness): `leave` re-place silently dies when `mia-held < min-deposit`; seat loss is permanent
Rung `leave` (mia-rung.clar L200-258) cancels the book seat, pays the leaver, then
`(and was-in-book (not is-last) (is-ok (offer-in-book (mia-held))))` — a failed re-place is
swallowed. `offer-in-book -> BOOK place-offer` asserts `>= min-deposit` (ccd015 L183,
default 100k MIA), but the rung's own `deposit` (L161-191) has **no** minimum and
`(asserts! (not (var-get placed)) ERR_CLOSED)` latches deposits shut forever after the first
`place` (L149, `placed` is never reset). A vault whose holders deposited in total less than
100k MIA therefore places nothing; and once any re-place fails on this size check the seat is
gone permanently with no way to top the vault back over the book minimum. Remaining holders
keep a dead vault (no book fills => no STX accrual); `leave` still exits fine, so funds are
recoverable. Not a loss bug — a silent-degradation liveness gap. (The ERR_BOOK_FULL variant is
**not** reachable: `leave` cancels first, so `base` has `<= 49` entries at insert time.)

### F-3 — Informational: `contract-hash?` whitelist semantics decide clone-resistance
`mia-rung-dispatch` and `mia-rung-vote` gate rungs by `contract-hash? who ∈ RUNG_HASHES`.
If `contract-hash?` hashes **code only**, an identical redeploy at an attacker principal
matches the whitelist. Impact stays bounded even then: the clone runs the same logic, the
victim's MIA sits in a separate vault, and `leave` pays `tx-sender` (dispatch passes the
caller through), so the depositor can still exit via dispatch — phishing/confusion, not
theft. If the hash binds the deployer, the whitelist is exact. Poster may want to state the
intended semantics; nothing to exploit by a passive caller either way.

### F-4 — Informational: `vote-and-place` reports `placed` as a best-effort count
`place-one` folds with `(if (is-ok ...) (+ acc u1) acc)` (vote.clar L48-56, L69); offers that
already exist (`ERR_HAS_OFFER`) or fail any book check are swallowed and the vote still lands.
No fund impact; semantics only. `tx-sender` is preserved end-to-end — `ccd001-direct-execute`
counts the actual caller; neither wrapper can mint an approver it didn't get.

## Hypotheses killed (checked, not reachable at e58b67e)

1. **Share/index math (acc-per-share 1e18 + debt):** `sync` runs before every `pay-stx`;
   `debt` is written before the transfer and a failed transfer aborts the tx (map-write
   included). Per-holder floor division keeps `Σ owed <= accounted-stx`; last-leaver takes
   `stx-dust = full balance` and resets `accounted-stx` — no residual anyone can re-claim.
2. **Donation-over-cap:** the cap asserts on `total-shares` only (L173); a direct MIA transfer
   raises `mia-held` without minting shares, which strictly *pumps* every holder's pro-rata
   `mia-out`. (The held-based cap variant seen in the `183a5489` delta does not exist here.)
3. **Empty-book bundle (poster's headline risk):** fuel + place-at-par + cross needs an empty
   or evictable book. Ten rung seats hold discounted asks; eviction requires a full book plus
   strictly-better pricing (F-1 bound), and the cross cooldown kills the two-cross-per-tx
   variant. At this commit the bundle cannot take the budget at par.
4. **Partial-fill remainder re-price:** remainder is stored as `{amount - taken,
   ustx - remaining}` (L622-627) — the price *ratio* is unchanged, so the kept book stays
   sorted and stays `<= par`; `taken` floors so the seller is never paid below their ask.
5. **Overflow:** every cross-multiplication is far below 2^128 — worst case
   `ask 1e15 * amount 1e13 = 1e28`; `par-scaled` is `treasury*1e8/supply`, so
   `amount*par` would need `treasury >= ~3e32 uSTX` to overflow, impossible on-chain.
6. **Dispatch budget drift:** `budget-one` requires allocations to sum to `total` exactly
   (`remaining == 0`, L154); any failing rung deposit aborts the whole dispatch atomically.
7. **Ordering/insert:** `insert-step` strict `<` cross-multiplied compare is stable for equal
   prices; `push-rec` panic is unreachable (`base <= 49` in all three callers).
8. **`change-offer` reprice above par:** gated by the same `at-or-below-par?` assert; the
   min-deposit exemption for pure repricing (L252) matches bounty mw4761 H4 and cannot
   create a fill above par (cross re-checks).

## What would change the verdict

Any of: `contract-hash?` proven code-only *and* a dispatch entrypoint that routes third-party
funds by trait (none exists — deposits/leaves pay `tx-sender`); a ccd016 change that lets
fuel land while every rung seat is simultaneously cancelled (run-bound, not reachable via
dispatch in one tx); a par commit (`update-par`) that can be driven by non-DAO callers.
