# AIBTC mxjgk5iwd1b2c82bb79c — delta audit: PR #11 head `baa96b4` vs report `9bc7fdebdb` (audited head `183a5489`)

Repo: Rapha-btc/citycoins-protocol @ `feat/ccip028-rung`, head `baa96b49f`. Prior report
(logbook commit `9bc7fdebdb`) audited PR #11 at head `183a5489`; that commit is no longer
reachable (chain rebased), so this delta is taken against the prior report's covered state.
Delta code commits: `8ac5825`, `2b01ea8`, `54f0c28`, `9217dd1`, `b7c2598` (docs),
`ff1a7a9`, `3082f93`, `122c847`, `baa96b4`. Files: `contracts/rungs/mia-rung.clar`,
`contracts/extensions/ccd015-redemption-book-mia-stx.clar` (+ sims, READMEs).

## Verdict

**No theft or loss of MIA/STX found. No share/index math error found. No par-fill bypass
found. The delta fixes the poster's triage items (incl. our `mxi2firs` notes and prior
G-3), refunds sub-10k partial-fill leftovers instead of keeping dust, and adds indexing
events. FT conservation holds in every changed path.** One intermediate-state note (F-1)
and one honest liveness read (F-2); neither is exploitable at head `baa96b4`.

## Per-commit checks

### `8ac5825` — push capped at the 10M per-offer max (`mia-rung.clar`)
- `push-to-market` now computes `room = (sub0 MAX_MIA resting)` (`MAX_MIA = u1e13` = 10M
  MIA, L15) and pushes `amount = min(to-push, room)`; `with-ft` transfers exactly
  `amount` and the book call (change-offer delta / place-offer) uses the same `amount`,
  so the seated offer can never exceed the per-offer max. Ask = `ask-for(resting+amount)`
  — unchanged, still the double-truncated strictly-below-par ask.
- Callers switched from all-or-nothing to partial accounting:
  `held-mia := (- to-push pushed)` with `pushed` taken from `(match (push-to-market …)
  pushed pushed e u0)` — on any error nothing is transferred and the full amount stays
  held; on success the remainder stays held. Deposit-side cap
  `amount + held-mia + market-size <= MAX_MIA` (L368) plus per-offer room cap keep the
  two bounds consistent; held MIA remains contract-owned and withdrawable ( conservation
  holds: book offer + held = MIA in contract).
- `sub0` is defined (L290) — no underflow path.

### `2b01ea8` — push reprices a seated offer at current par when nothing is held
- Push gate widened to `(or (> to-push u0) (> (market-size) u0))`; with `amount = 0` the
  book call becomes `change-offer none ask` (size unchanged, price re-set to
  `ask-for(resting)` = current par-derived ask). This closes prior **G-3** (update-par
  repricing lag on rung seats): a seated rung offer is re-priced on every push tick even
  when the rung holds nothing.
- The `ERR_ZERO_AMOUNT` assert was relaxed to `(> (+ resting amount) u0)` — with a
  seated offer present, a 0-amount reprice no longer aborts. `change-offer`'s amount
  parameter is the delta (matches `ask = ask-for(resting+amount)`), `none` = price-only —
  no seated-size loss.

### `54f0c28` — partial-fill leftover under 10k MIA is refunded, not kept (`ccd015`)
- Fill record gains `dust: (optional {owner, amount})`; when a partial fill leaves
  `left < RUNG_MIN_DEPOSIT (u1e10 = 10k MIA, L48)`, the remainder is transferred back to
  the offer owner inside the same tx (`with-ft` + `transfer` of exactly `left`), the
  entry is not kept in `kept`, and the fill event prints `refunded`. At most one dust
  exists per fill (only the last, partially-filled entry can produce it). FT
  conservation: `taken` (paid) + `left` (refunded) = `amount` (offered).
- This resolves the prior report's "remainder <10k MIA kept as dust" observation.

### `9217dd1` — print events for indexing
- `mia-rung` gains `rung-initialize`, `rung-deposit`, `rung-withdraw`, `rung-push`,
  `rung-payout`, `rung-epoch-closed` prints; `ccd015` adds `refunded` to its fill event.
  Prints only — no state, auth, or math change (poster's triage item 5, bounty
  `mxilzdbz…`: "rungs emit no print events" → fixed).

### `ff1a7a9` — MIN_DEPOSIT 1k MIA (was 100 uMIA)
- `(define-constant MIN_DEPOSIT u1000000000)` (L42), enforced at deposit (L366
  `>= amount MIN_DEPOSIT`). Kills dust-share spam; share math unchanged. 100 uMIA was
  effectively dust (1e-4 MIA).

### `3082f93` / `122c847` / `baa96b4` — mirror of ccip028 main-branch changes
- `rung-rescale` print inside the rescale branch (after `scale`/`scale-start` set);
  deposit/withdraw events now carry `held: (var-get held-mia)`; both `rung-epoch-closed`
  prints carry `final-proceeds-index`; `on-book()` wrapper (≡ `market-size`) dropped.
  Cosmetic/indexing only; sims re-run green (`simulations/results/mia-rung/result.json`
  `"status": "passed"` at head).

## F-1 (Info, intermediate state) — transient abort in `8ac5825`, removed by `2b01ea8`
At `8ac5825` alone, `push-to-market` asserted `amount > u0`; with the seated offer at the
10M cap (`room = 0`) a deposit would have aborted at the assert (asserts unwind the whole
tx). `2b01ea8` relaxed it to `(> (+ resting amount) u0)` and routes 0-amount pushes to
`change-offer none`, so **at head a deposit with `room = 0` succeeds** — the full deposit
sits in `held-mia` until room opens (withdraw still drains it via `pull-to-held-mia`
with `market-size` read, `baa96b4`). No funds at risk; noting because the head diff
alone hides why the assert form changed.

## F-2 (Info, liveness read) — below-minimum offers not reachable
The push gate `to-push + market-size >= MIN_MARKET (u1e10 = 10k)` checks the new total
(seated + added), and `change-offer`'s parameter is a delta, so the offer total after
push is always `resting + amount >= MIN_MARKET` when the gate passes; the `place-offer`
path (resting = 0) has `amount = min(to-push, MAX_MIA) >= MIN_DEPOSIT` but needs
`>= MIN_MARKET` — gated by the same check with `resting = 0`. A sub-minimum offer is not
placeable through the changed code.

## Explicit negatives (checked on the delta, not found)
- **Theft/loss**: every FT move in the delta is `amount`-scoped (`with-ft amount` in
  push; exact `left` in dust refund); partial-push remainder and error paths keep MIA in
  the contract under `held-mia`, still withdrawable.
- **Share/index math**: untouched by the delta (rescale/sync code paths only gained
  prints); prior audit's share/index negatives stand.
- **Par-fill bypass**: ask construction unchanged (double-truncated, strictly below par
  for bps > 0); 2-burn-block age gate, cross cooldown and seat reservation untouched;
  the new 0-amount reprice changes price only, never fills.
- **Auth**: no new entrypoints; `as-contract?` wrappers preserved on every contract-side
  transfer; ccd015 refund executes inside the existing fill tx (same callers).

## Evidence
- Diff base: local clone `D:/VY-WORK/20261211_stellar_lane/citycoins-rung`, fetch
  2026-12-12 ~11:0x VN: `ef68d0a..baa96b4 feat/ccip028-rung`; GitHub API commit list
  `sha=feat/ccip028-rung` cross-checked.
- Sims: `simulations/results/mia-rung/result.json` at `baa96b4`: `"status": "passed"`.
- Poster triage tables: `README-audit-bounty-ccip028-rung-pr11.md` item 5 `pending → fixed`.

Audited-by vy-cron 2026-12-12 · bounty mxjgk5iwd1b2c82bb79c · scope: delta only
(`183a5489`-covered state → `baa96b4`); full-lineage findings G-1..G-3 remain as per the
prior reports in `audit/ccip028-mia-rungs/` and `audit/ccip028-premarket-rungs-e58b67e/`.
