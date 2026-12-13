/*
 * faktory-pool-v3 - empirical PoC battery (audit of @ 520d8672)
 *
 * Phase A (clarinet-sdk simnet). Real mainnet contracts in play:
 *  - sip-010-trait-ft-standard: emulated requirement (trait resolution).
 *  - sbtc-token: the REAL mainnet contract, emulated by clarinet itself once
 *    the session epoch is >= 3.0 (epoch-boot pins epoch latest at init), with
 *    the configured sbtc_balance (1_000_000_000 sats per simnet account,
 *    settings/Devnet.toml) minted natively. No sBTC stub involved.
 * The launch token is a faithful local SIP-010 stub (deviation, labeled).
 * The pool deploys in-test from the byte-identical audited source
 * contracts/faktory-pool-v3.clar (never modified).
 *
 * Battery targets (bounty points in brackets):
 *   - init/admin: once-only, deployer-only, seed LP locked at burn [pt 5]
 *   - bounds: every slippage revert fires BEFORE any transfer moves [pt 3]
 *   - token handling: decoy trait rejected u408 [pt 4]
 *   - gate: contracts blocked while gated, wallets pass, approve/revoke [pt 4]
 *   - value extraction: micro-trade loop, add/remove loop, round trip [pt 1]
 *   - accounting: reserves == balances minus documented trade surplus, exact [pt 2]
 *   - arithmetic: TS BigInt reimplementation of both quote functions must
 *     match the contract on every single call (per-call spec conformance) [pt 6]
 *   - edge probes: pre-init calls, dust trades, LP ops, wrong-asset init (info)
 */
import { describe, expect, it } from "vitest";
import { Cl } from "@stacks/transactions";
import * as fs from "fs";
import * as path from "path";

// ---- mainnet anchors -------------------------------------------------------
const SBTC_DEPLOYER = "SM3VDXK3WZZSA84XXFKAFAF15NNZX32CTSG82JFQ4";
const SBTC = SBTC_DEPLOYER + ".sbtc-token";
const FAKTORY = "SMH8FRN30ERW1SX26NJTJCKTDR3H27NRJ6W75WQE";
const SAINT = "SP000000000000000000002Q6VF78";

// ---- simnet identities -----------------------------------------------------
const DEPLOYER = simnet.deployer; // pool DEPLOYER constant == simnet deployer
const POOL = DEPLOYER + ".faktory-pool-v3";
const TOKEN = DEPLOYER + ".launch-token";
const DECOY = DEPLOYER + ".decoy-token";
const accounts = simnet.getAccounts();
const WALLET = accounts.get("wallet_1")!;
const WALLET2 = accounts.get("wallet_2")!;

// ---- realistic launch magnitudes (sBTC 8dp, token up to ~1e15 units) -------
const SEED = 21_000_000n; // sBTC sats AND token units AND LP minted
const EXTRA = 999_999_978_000_000n; // pool token top-up at init
// => post-init reserves: 21,000,000 sats / 1,000,000,000,000,000 units

const TOKEN_SRC = fs.readFileSync(
  path.join(process.cwd(), "tests/contracts/launch-token.clar"),
  "utf8"
);
const DECOY_SRC = fs.readFileSync(
  path.join(process.cwd(), "tests/contracts/decoy-token.clar"),
  "utf8"
);
const POOL_SRC = fs.readFileSync(
  path.join(process.cwd(), "contracts/faktory-pool-v3.clar"),
  "utf8"
);

// ---- ClarityValue decoding -------------------------------------------------
function dec(cv: any): any {
  const t: string = cv?.type ?? "";
  if (t === "uint" || t === "int") return BigInt(cv.value);
  if (t === "bool") return cv.value;
  if (t === "none") return null;
  if (t === "ok" || t === "err" || t === "some") return dec(cv.value);
  if (typeof t === "string" && t.startsWith("(string-")) return cv.value;
  if (
    typeof t === "string" &&
    (t.startsWith("(tuple") || t.startsWith("(list") || t === "tuple" || t === "list")
  ) {
    if (Array.isArray(cv.value)) return cv.value.map(dec);
    const o: Record<string, any> = {};
    for (const [k, v] of Object.entries(cv.value ?? {})) o[k] = dec(v);
    return o;
  }
  return cv;
}
function mustOk(cv: any): any {
  if (cv?.type !== "ok")
    throw new Error("expected (ok ..), raw=" + JSON.stringify(cv));
  return dec(cv.value);
}
function expectErrCode(cv: any, code: bigint) {
  if (cv?.type !== "err")
    throw new Error("expected (err ..), raw=" + JSON.stringify(cv));
  expect(dec(cv.value)).toBe(code);
}
function expectNotOk(cv: any, tag: string) {
  if (cv?.type === "ok")
    throw new Error(tag + ": unexpectedly succeeded: " + JSON.stringify(cv));
  console.log("[poc:verbatim] " + tag + " raw=" + JSON.stringify(cv));
}

// ---- independent TS reimplementation of the pool's quote math --------------
const PRECISION = 1_000_000n;
const FEE = 1_000n;
const REBATE = 3_000n;
function qBuy(x: bigint, rs: bigint, rt: bigint) {
  const feeIn = (x * FEE) / PRECISION;
  const iar = ((x - feeIn) * (PRECISION - REBATE)) / PRECISION;
  const out = (iar * rt) / (rs + iar);
  return { out, iar, fee: feeIn, toPool: x - feeIn };
}
function qSell(t: bigint, rs: bigint, rt: bigint) {
  const iar = (t * (PRECISION - REBATE)) / PRECISION;
  const out = (iar * rs) / (rt + iar);
  const fee = (out * FEE) / PRECISION;
  return { out, iar, fee, paidOut: out - fee };
}
function qAddCeil(lp: bigint, rs: bigint, rt: bigint, supply: bigint) {
  return {
    sbtc: (lp * rs + supply - 1n) / supply,
    token: (lp * rt + supply - 1n) / supply,
  };
}
function qRemFloor(lp: bigint, rs: bigint, rt: bigint, supply: bigint) {
  return { sbtc: (lp * rs) / supply, token: (lp * rt) / supply };
}

// ---- read helpers ----------------------------------------------------------
function getReserves() {
  // get-reserves-quote returns a bare tuple (not ok-wrapped)
  return dec(simnet.callReadOnlyFn(POOL, "get-reserves-quote", [], DEPLOYER).result);
}
function balSbtc(who: string) {
  return dec(simnet.callReadOnlyFn(SBTC, "get-balance", [Cl.principal(who)], DEPLOYER).result);
}
function balTokenC(contract: string, who: string) {
  return dec(simnet.callReadOnlyFn(contract, "get-balance", [Cl.principal(who)], DEPLOYER).result);
}
function balToken(who: string) {
  return balTokenC(TOKEN, who);
}
function balLP(who: string) {
  return balTokenC(POOL, who);
}
function lpSupply() {
  return dec(simnet.callReadOnlyFn(POOL, "get-total-supply", [], DEPLOYER).result);
}
function getReservesB(poolB: string) {
  return dec(simnet.callReadOnlyFn(poolB, "get-reserves-quote", [], DEPLOYER).result);
}
function fundTokenC(contract: string, who: string, amount: bigint) {
  const r = simnet.callPublicFn(
    contract, "faucet-mint", [Cl.uint(amount), Cl.principal(who)], DEPLOYER
  );
  if (r.result?.type !== "ok")
    throw new Error("faucet mint failed raw=" + JSON.stringify(r.result));
}
function deployTokens() {
  bootstrap();
  // epoch 4.1 (Clarity 7) rejects older clarity_version deploys
  deployOnce(TOKEN, "launch-token", TOKEN_SRC, DEPLOYER);
  deployOnce(DECOY, "decoy-token", DECOY_SRC, DEPLOYER);
}
// Deployment order per test: the pool (byte-identical audited source) is
// deployed in-test AFTER session init, at which point clarinet has already
// emulated the real mainnet sBTC contracts and minted the configured
// sbtc_balance (1_000_000_000 sats, settings/Devnet.toml) to every simnet
// account, because epoch-boot pins the session to epoch latest.
// Simnet semantics (verified via tests/probe.test.ts): initSession wipes
// CONTRACTS between tests, while the epoch persists; module globals reset.
// Deploys are therefore presence-guarded, not flag-guarded.
function deployOnce(id: string, name: string, src: string, sender: string) {
  if (simnet.getContractSource(id) !== undefined) return;
  simnet.deployContract(name, src, { clarityVersion: 7 }, sender);
}
function bootstrap() {
  simnet.setEpoch("4.1"); // Clarity 7 deploys need the latest epoch (idempotent)
  deployOnce(POOL, "faktory-pool-v3", POOL_SRC, DEPLOYER);
}
function tokCV(contract = "launch-token") {
  return Cl.contractPrincipal(DEPLOYER, contract);
}
function initPool(assetName = "launch-token") {
  bootstrap();
  deployTokens();
  fundTokenC(TOKEN, DEPLOYER, SEED + EXTRA);
  const r = simnet.callPublicFn(
    POOL, "initialize-pool",
    [tokCV(), Cl.stringAscii(assetName), Cl.uint(SEED), Cl.uint(EXTRA),
     Cl.stringAscii("FakPool"), Cl.stringAscii("FAKP")],
    DEPLOYER
  );
  if (r.result?.type !== "ok")
    throw new Error("init failed raw=" + JSON.stringify(r.result));
  return r;
}

// ---- checked actions: per-call spec conformance + exact accounting ---------
// surplus = documented, permanently-pool-bound fee/rebate remainder:
//   buys:  pool receives (x - fee) but curve credits only 0.997*(x - fee)
//   sells: pool receives t but curve credits only 0.997*t
function doBuy(x: bigint, sender: string, label: string): bigint {
  const R = getReserves();
  const m = qBuy(x, R.sbtc, R.token);
  const r = simnet.callPublicFn(
    POOL, "buy", [tokCV(), Cl.uint(x), Cl.uint(m.out)], sender
  );
  const v = mustOk(r.result);
  // independent model must match the contract's own quote, per call
  expect(v["amount-out"]).toBe(m.out);
  expect(v["in-after-rebate"]).toBe(m.iar);
  expect(v.fee).toBe(m.fee);
  // reserves update must equal the actual sBTC moved
  const R2 = getReserves();
  expect(R2.sbtc - R.sbtc).toBe(m.toPool);
  expect(R.token - R2.token).toBe(m.out);
  console.log("[poc:buy " + label + "] in=" + x + " out=" + m.out +
    " fee=" + m.fee + " reserves=(" + R2.sbtc + "," + R2.token + ")");
  return m.out;
}
function doSell(t: bigint, sender: string, label: string): { paidOut: bigint; fee: bigint; out: bigint } {
  const R = getReserves();
  const m = qSell(t, R.sbtc, R.token);
  const sBefore = balSbtc(FAKTORY);
  const r = simnet.callPublicFn(
    POOL, "sell", [tokCV(), Cl.uint(t), Cl.uint(m.paidOut)], sender
  );
  const v = mustOk(r.result);
  // NOTE: the sell response's amount-out is the NET post-fee payout
  // (sbtc-out), unlike the buy response where amount-out is the gross curve
  // amount. API asymmetry - see FINDINGS.md info notes.
  expect(v["amount-out"]).toBe(m.paidOut);
  expect(v["in-after-rebate"]).toBe(m.iar);
  expect(v.fee).toBe(m.fee);
  const R2 = getReserves();
  expect(R2.token - R.token).toBe(t);
  expect(R.sbtc - R2.sbtc).toBe(m.out);
  expect(balSbtc(FAKTORY) - sBefore).toBe(m.fee); // fee plumbing exact
  console.log("[poc:sell " + label + "] in=" + t + " out=" + m.paidOut +
    " fee=" + m.fee + " reserves=(" + R2.sbtc + "," + R2.token + ")");
  return { paidOut: m.paidOut, fee: m.fee, out: m.out };
}
function doAdd(lp: bigint, sender: string) {
  const R = getReserves();
  const sup = R["lp-supply"];
  const qc = qAddCeil(lp, R.sbtc, R.token, sup);
  const ps = balSbtc(POOL), pt = balToken(POOL);
  const r = simnet.callPublicFn(
    POOL, "add-liquidity",
    [tokCV(), Cl.uint(lp), Cl.uint(qc.sbtc), Cl.uint(qc.token)], sender
  );
  const v = mustOk(r.result);
  expect(v.sbtc).toBe(qc.sbtc);
  expect(v.token).toBe(qc.token);
  const R2 = getReserves();
  expect(R2.sbtc - R.sbtc).toBe(qc.sbtc);
  expect(R2.token - R.token).toBe(qc.token);
  expect(balSbtc(POOL) - ps).toBe(qc.sbtc); // reserve update == transfer
  expect(balToken(POOL) - pt).toBe(qc.token);
  return qc;
}
function doRem(lp: bigint, sender: string) {
  const R = getReserves();
  const sup = R["lp-supply"];
  const qf = qRemFloor(lp, R.sbtc, R.token, sup);
  const ps = balSbtc(POOL), pt = balToken(POOL);
  const r = simnet.callPublicFn(
    POOL, "remove-liquidity",
    [tokCV(), Cl.uint(lp), Cl.uint(qf.sbtc), Cl.uint(qf.token)], sender
  );
  const v = mustOk(r.result);
  expect(v.sbtc).toBe(qf.sbtc);
  expect(v.token).toBe(qf.token);
  const R2 = getReserves();
  expect(R.sbtc - R2.sbtc).toBe(qf.sbtc);
  expect(R.token - R2.token).toBe(qf.token);
  expect(ps - balSbtc(POOL)).toBe(qf.sbtc);
  expect(pt - balToken(POOL)).toBe(qf.token);
  return qf;
}
function checkConservation(tag: string) {
  const R = getReserves();
  const bs = balSbtc(POOL), bt = balToken(POOL);
  // exact: pool balances equal reserves at all times - reserves track the
  // full amounts actually transferred in/out (the 0.3% LP rebate is charged
  // through the curve pricing, not as untracked balance), so any mismatch
  // would be real accounting drift
  expect(bs).toBe(R.sbtc);
  expect(bt).toBe(R.token);
  console.log("[poc:conservation " + tag + "] pool_sBTC=" + bs +
    " reserve=" + R.sbtc + " | pool_tok=" + bt + " reserve_t=" + R.token +
    " (equal => no drift)");
}

// ============================================================================
describe("init and admin [bounty pt 5]", () => {
  it("only the deployer can initialize (u403); pool stays closed", () => {
    deployTokens();
    fundTokenC(TOKEN, WALLET, SEED + EXTRA);
    const r = simnet.callPublicFn(
      POOL, "initialize-pool",
      [tokCV(), Cl.stringAscii("launch-token"), Cl.uint(SEED), Cl.uint(EXTRA),
       Cl.stringAscii("X"), Cl.stringAscii("Y")],
      WALLET
    );
    expectErrCode(r.result, 403n);
    expect(lpSupply()).toBe(0n);
    expect(getReserves()).toEqual({ sbtc: 0n, token: 0n, "lp-supply": 0n });
  });

  it("init: seed LP minted then locked at the burn address; deployer keeps 0; reserves exact", () => {
    initPool();
    expect(lpSupply()).toBe(SEED);
    expect(balLP(SAINT)).toBe(SEED); // entire LP supply at SP000...78
    expect(balLP(DEPLOYER)).toBe(0n);
    const R = getReserves();
    expect(R.sbtc).toBe(SEED);
    expect(R.token).toBe(SEED + EXTRA);
    expect(balSbtc(POOL)).toBe(SEED);
    expect(balToken(POOL)).toBe(SEED + EXTRA);
    console.log("[poc:init] seed=" + SEED + " extra=" + EXTRA +
      " reserves=(" + R.sbtc + "," + R.token + ") lp_supply=" + lpSupply() +
      " lp_at_burn=" + balLP(SAINT));
  });

  it("init: re-initialization is rejected (u403)", () => {
    initPool();
    const r = simnet.callPublicFn(
      POOL, "initialize-pool",
      [tokCV(), Cl.stringAscii("launch-token"), Cl.uint(SEED), Cl.uint(EXTRA),
       Cl.stringAscii("X"), Cl.stringAscii("Y")],
      DEPLOYER
    );
    expectErrCode(r.result, 403n);
    // state unchanged
    expect(lpSupply()).toBe(SEED);
    expect(balLP(SAINT)).toBe(SEED);
  });

  it("admin: approve-caller / revoke-caller / set-gated are deployer-only (u403)", () => {
    initPool();
    const FWD = WALLET + ".forwarder";
    expectErrCode(
      simnet.callPublicFn(POOL, "approve-caller", [Cl.principal(FWD)], WALLET).result, 403n);
    expectErrCode(
      simnet.callPublicFn(POOL, "revoke-caller", [Cl.principal(FWD)], WALLET).result, 403n);
    expectErrCode(
      simnet.callPublicFn(POOL, "set-gated", [Cl.bool(false)], WALLET).result, 403n);
  });
});

describe("bounds enforcement [bounty pt 3]", () => {
  it("buy with min-token-out above the quote reverts u407 and moves nothing", () => {
    initPool();
    const x = 1_000_000n;
    const R = getReserves();
    const m = qBuy(x, R.sbtc, R.token);
    const before = { ws: balSbtc(WALLET), wt: balToken(WALLET),
      ps: balSbtc(POOL), pt: balToken(POOL) };
    const r = simnet.callPublicFn(
      POOL, "buy", [tokCV(), Cl.uint(x), Cl.uint(m.out + 1n)], WALLET);
    expectErrCode(r.result, 407n);
    expect(balSbtc(WALLET)).toBe(before.ws);
    expect(balToken(WALLET)).toBe(before.wt);
    expect(balSbtc(POOL)).toBe(before.ps);
    expect(balToken(POOL)).toBe(before.pt);
    expect(getReserves()).toEqual(R);
  });

  it("sell with min-sbtc-out above the quote reverts u407 and moves nothing", () => {
    initPool();
    fundTokenC(TOKEN, WALLET, 1_000_000_000_000n);
    const t = 1_000_000_000_000n;
    const R = getReserves();
    const m = qSell(t, R.sbtc, R.token);
    const before = { ws: balSbtc(WALLET), wt: balToken(WALLET),
      ps: balSbtc(POOL), pt: balToken(POOL) };
    const r = simnet.callPublicFn(
      POOL, "sell", [tokCV(), Cl.uint(t), Cl.uint(m.paidOut + 1n)], WALLET);
    expectErrCode(r.result, 407n);
    expect(balSbtc(WALLET)).toBe(before.ws);
    expect(balToken(WALLET)).toBe(before.wt);
    expect(balSbtc(POOL)).toBe(before.ps);
    expect(balToken(POOL)).toBe(before.pt);
    expect(getReserves()).toEqual(R);
  });

  it("add-liquidity with max bounds below the quote reverts u407 and moves nothing", () => {
    initPool();
    fundTokenC(TOKEN, WALLET2, 50_000_000_000_000n);
    const R = getReserves();
    const qc = qAddCeil(1_000_000n, R.sbtc, R.token, R["lp-supply"]);
    const before = { ws: balSbtc(WALLET2), wt: balToken(WALLET2) };
    const r = simnet.callPublicFn(
      POOL, "add-liquidity",
      [tokCV(), Cl.uint(1_000_000n), Cl.uint(qc.sbtc - 1n), Cl.uint(qc.token)],
      WALLET2
    );
    expectErrCode(r.result, 407n);
    expect(balSbtc(WALLET2)).toBe(before.ws);
    expect(balToken(WALLET2)).toBe(before.wt);
  });

  it("remove-liquidity with min bounds above the floor reverts u407 and moves nothing", () => {
    initPool();
    fundTokenC(TOKEN, WALLET2, 200_000_000_000_000n); // >= 2M LP's ceil quote
    doAdd(2_000_000n, WALLET2);
    const R = getReserves();
    const qf = qRemFloor(1_000_000n, R.sbtc, R.token, R["lp-supply"]);
    // snapshot AFTER the add: this test only asserts the failed remove moves nothing
    const before = { ws: balSbtc(WALLET2), wt: balToken(WALLET2), lp: balLP(WALLET2) };
    const r = simnet.callPublicFn(
      POOL, "remove-liquidity",
      [tokCV(), Cl.uint(1_000_000n), Cl.uint(qf.sbtc + 1n), Cl.uint(qf.token)],
      WALLET2
    );
    expectErrCode(r.result, 407n);
    expect(balSbtc(WALLET2)).toBe(before.ws);
    expect(balToken(WALLET2)).toBe(before.wt);
    expect(balLP(WALLET2)).toBe(before.lp);
  });
});

describe("token handling [bounty pt 4]", () => {
  it("buy with a decoy SIP-010 reverts u408 and moves nothing", () => {
    initPool();
    deployTokens();
    fundTokenC(DECOY, WALLET, 1_000_000_000_000n);
    const before = { ws: balSbtc(WALLET), dt: balTokenC(DECOY, WALLET) };
    const r = simnet.callPublicFn(
      POOL, "buy", [tokCV("decoy-token"), Cl.uint(1_000_000n), Cl.uint(0n)], WALLET);
    expectErrCode(r.result, 408n);
    expect(balSbtc(WALLET)).toBe(before.ws);
    expect(balTokenC(DECOY, WALLET)).toBe(before.dt);
    expect(balSbtc(POOL)).toBe(SEED); // pool untouched
  });

  it("sell with a decoy SIP-010 reverts u408 and moves nothing", () => {
    initPool();
    fundTokenC(DECOY, WALLET, 1_000_000_000_000n);
    const before = { dt: balTokenC(DECOY, WALLET), ps: balSbtc(POOL) };
    const r = simnet.callPublicFn(
      POOL, "sell", [tokCV("decoy-token"), Cl.uint(1_000_000_000_000n), Cl.uint(0n)], WALLET);
    expectErrCode(r.result, 408n);
    expect(balTokenC(DECOY, WALLET)).toBe(before.dt);
    expect(balSbtc(POOL)).toBe(before.ps);
  });

  it("add-liquidity with a decoy SIP-010 reverts u408 and moves nothing", () => {
    initPool();
    fundTokenC(DECOY, WALLET2, 1_000_000_000_000n);
    const before = { ws: balSbtc(WALLET2), dt: balTokenC(DECOY, WALLET2) };
    const r = simnet.callPublicFn(
      POOL, "add-liquidity",
      [tokCV("decoy-token"), Cl.uint(1_000_000n), Cl.uint(5_000_000n), Cl.uint(1_000_000_000_000n)],
      WALLET2
    );
    expectErrCode(r.result, 408n);
    expect(balSbtc(WALLET2)).toBe(before.ws);
    expect(balTokenC(DECOY, WALLET2)).toBe(before.dt);
  });
});

describe("gate [bounty pt 4 boundary]", () => {
  it("contract caller blocked while gated; direct wallet passes; approve/revoke cycle", () => {
    initPool();
    const FWD = WALLET + ".forwarder";
    const fwdSrc =
      "(use-trait ft-trait 'SP3FBR2AGK5H9QBDH3EEN6DF8EK8JY7RX8QJ5SVTE.sip-010-trait-ft-standard.sip-010-trait)\n" +
      "(define-public (forward-buy (token <ft-trait>) (sbtc-in uint) (min-token-out uint))\n" +
      "  (contract-call? '" + POOL + " buy token sbtc-in min-token-out))\n";
    simnet.deployContract("forwarder", fwdSrc, { clarityVersion: 7 }, WALLET);

    // 1) routed through a contract while gated -> u403
    const sBefore = balSbtc(WALLET);
    const r1 = simnet.callPublicFn(
      FWD, "forward-buy", [tokCV(), Cl.uint(1_000_000n), Cl.uint(0n)], WALLET);
    expectErrCode(r1.result, 403n);
    expect(balSbtc(WALLET)).toBe(sBefore); // nothing moved

    // 2) identical trade, direct wallet -> passes (documented design)
    const r2 = simnet.callPublicFn(
      POOL, "buy", [tokCV(), Cl.uint(1_000_000n), Cl.uint(0n)], WALLET);
    expect(r2.result?.type).toBe("ok");

    // 3) non-deployer cannot approve
    expectErrCode(
      simnet.callPublicFn(POOL, "approve-caller", [Cl.principal(FWD)], WALLET).result, 403n);

    // 4) deployer approves the contract -> contract path now passes
    expect(simnet.callPublicFn(POOL, "approve-caller", [Cl.principal(FWD)], DEPLOYER).result?.type).toBe("ok");
    const r5 = simnet.callPublicFn(
      FWD, "forward-buy", [tokCV(), Cl.uint(1_000_000n), Cl.uint(0n)], WALLET);
    expect(r5.result?.type).toBe("ok");

    // 5) revoke blocks the contract again
    expect(simnet.callPublicFn(POOL, "revoke-caller", [Cl.principal(FWD)], DEPLOYER).result?.type).toBe("ok");
    const r6 = simnet.callPublicFn(
      FWD, "forward-buy", [tokCV(), Cl.uint(1_000_000n), Cl.uint(0n)], WALLET);
    expectErrCode(r6.result, 403n);
  });
});

describe("value extraction battery [bounty pt 1]", () => {
  it("60-trade micro-loop: attacker strictly loses sBTC; every quote matches the TS model", () => {
    initPool();
    const startS = balSbtc(WALLET);
    let got = 0n;
    for (let i = 0; i < 60; i++) got += doBuy(1_000n, WALLET, "micro" + i);
    const afterBuys = balSbtc(WALLET);
    const spent = startS - afterBuys;
    expect(spent).toBe(60_000n);

    // sell everything back in 60 dust-free chunks
    let recovered = 0n;
    let remaining = got;
    for (let i = 0; i < 60; i++) {
      const chunk = i === 59 ? remaining : got / 60n;
      remaining -= chunk;
      recovered += doSell(chunk, WALLET, "micro" + i).paidOut;
    }
    checkConservation("micro-loop");
    expect(balToken(WALLET)).toBe(0n);
    expect(recovered).toBeLessThan(spent);
    console.log("[poc:VERDICT micro-loop] spent_sBTC=" + spent +
      " recovered_sBTC=" + recovered + " net=" + (recovered - spent) +
      " (negative => no extraction)");
  });

  it("buy+sell round trip of 1,000,000 sats: strictly negative; Faktory fee exact", () => {
    initPool();
    const f0 = balSbtc(FAKTORY);
    const startS = balSbtc(WALLET);
    const got = doBuy(1_000_000n, WALLET, "rt");
    const back = doSell(got, WALLET, "rt");
    checkConservation("round-trip");
    expect(balSbtc(FAKTORY) - f0).toBe(1000n + back.fee);
    expect(back.paidOut).toBeLessThan(1_000_000n);
    console.log("[poc:VERDICT round-trip] in=1000000 out=" + back.paidOut +
      " net=" + (back.paidOut - 1_000_000n) + " faktory_fees=" + (balSbtc(FAKTORY) - f0));
  });

  it("add/remove liquidity loop x20 at a shifted ratio: ceil-vs-floor leaves the LP flat or worse", () => {
    initPool();
    fundTokenC(TOKEN, WALLET2, 500_000_000_000_000n);
    // shift the pool ratio first so per-LP amounts carry real rounding friction
    doBuy(1_000_000n, WALLET2, "lp-shift");
    const LP = 1_000_003n; // odd size: never divides evenly
    let paidS = 0n, paidT = 0n, gotS = 0n, gotT = 0n;
    for (let i = 0; i < 20; i++) {
      const qc = doAdd(LP, WALLET2);
      paidS += qc.sbtc; paidT += qc.token;
      const qf = doRem(LP, WALLET2);
      gotS += qf.sbtc; gotT += qf.token;
    }
    expect(balLP(WALLET2)).toBe(0n);
    expect(gotS).toBeLessThanOrEqual(paidS);
    expect(gotT).toBeLessThanOrEqual(paidT);
    expect(gotS < paidS || gotT < paidT).toBe(true); // at least one strict loss
    console.log("[poc:VERDICT lp-loop] paid=(" + paidS + "," + paidT +
      ") recovered=(" + gotS + "," + gotT + ") net=(" + (gotS - paidS) + "," +
      (gotT - paidT) + ") non-positive => no extraction");
  });

  it("pro-rata LP consistency: add at the live ratio, remove returns what the ratio owes", () => {
    initPool();
    fundTokenC(TOKEN, WALLET2, 100_000_000_000_000n);
    // move the price first so the ratio is non-trivial
    doBuy(1_000_000n, WALLET2, "shift");
    const qc = doAdd(2_000_000n, WALLET2);
    const R = getReserves();
    // share implied by the mint must equal the pool ratio (ceil-consistent)
    expect(qc.sbtc * R["lp-supply"]).toBeGreaterThanOrEqual(R.sbtc * 2_000_000n);
    expect(qc.token * R["lp-supply"]).toBeGreaterThanOrEqual(R.token * 2_000_000n);
    // remove must return exactly the floor of the same share
    const qf = doRem(2_000_000n, WALLET2);
    expect(qf.sbtc).toBeLessThanOrEqual(qc.sbtc);
    expect(qf.token).toBeLessThanOrEqual(qc.token);
  });
});

describe("accounting conservation [bounty pt 2]", () => {
  it("mixed sequence: reserves == balances minus documented surplus, exact at every step", () => {
    initPool();
    fundTokenC(TOKEN, WALLET, 800_000_000_000_000n);
    fundTokenC(TOKEN, WALLET2, 5_000_000_000_000_000n); // covers a 50M-LP add at the shifted ratio + later sells
    doBuy(2_000_000n, WALLET, "mix1");
    checkConservation("after-buy");
    doSell(500_000_000_000_000n, WALLET, "mix1");
    checkConservation("after-sell");
    doAdd(50_000_000n, WALLET2);
    checkConservation("after-add");
    doBuy(1_500_000n, WALLET, "mix2");
    doSell(200_000_000_000_000n, WALLET2, "mix2");
    checkConservation("after-mixed");
    doRem(25_000_000n, WALLET2);
    checkConservation("final");
  });
});

describe("edge probes (informational)", () => {
  it("info: pre-init 1-sat buy panics in the read-only quote (DivByZero), state intact", () => {
    bootstrap();
    deployTokens();
    const wBefore = balSbtc(WALLET);
    let threw: string | null = null;
    try {
      simnet.callPublicFn(POOL, "buy", [tokCV(), Cl.uint(1n), Cl.uint(0n)], WALLET);
    } catch (e: any) { threw = String(e); }
    if (threw === null) throw new Error("expected a runtime abort, call succeeded");
    console.log("[poc:verbatim] pre-init 1-sat buy runtime abort: " + threw);
    expect(threw).toContain("DivisionByZero");
    expect(threw).toContain("get-exchange-quote");
    expect(getReserves()).toEqual({ sbtc: 0n, token: 0n, "lp-supply": 0n });
    expect(balSbtc(WALLET)).toBe(wBefore);
  });

  it("info: pre-init normal buy reverts u408 (token-contract still the burn constant)", () => {
    bootstrap();
    deployTokens();
    const wBefore = balSbtc(WALLET);
    const r = simnet.callPublicFn(
      POOL, "buy", [tokCV(), Cl.uint(1_000_000n), Cl.uint(0n)], WALLET);
    expectErrCode(r.result, 408n);
    expect(balSbtc(WALLET)).toBe(wBefore);
  });

  it("info: dust sell (1000 units, < 1003 => curve credits 0) - verbatim behavior", () => {
    initPool();
    fundTokenC(TOKEN, WALLET, 1_000_000n);
    const before = { wt: balToken(WALLET), ps: balSbtc(POOL), rt: getReserves().token };
    const r = simnet.callPublicFn(
      POOL, "sell", [tokCV(), Cl.uint(1000n), Cl.uint(0n)], WALLET);
    console.log("[poc:verbatim] dust sell raw=" + JSON.stringify(r.result));
    const after = { wt: balToken(WALLET), ps: balSbtc(POOL), rt: getReserves().token };
    console.log("[poc:verbatim] dust sell before=" + JSON.stringify(before) +
      " after=" + JSON.stringify(after));
  });

  it("info: LP ops - cannot remove LP you do not own; cannot transfer LP you do not hold", () => {
    initPool();
    const r1 = simnet.callPublicFn(
      POOL, "remove-liquidity", [tokCV(), Cl.uint(1n), Cl.uint(0n), Cl.uint(0n)], WALLET);
    expectNotOk(r1.result, "remove unowned LP");
    const r2 = simnet.callPublicFn(
      POOL, "transfer", [Cl.uint(1n), Cl.principal(WALLET), Cl.principal(WALLET2), Cl.none()], WALLET);
    expectNotOk(r2.result, "transfer unheld LP");
  });

  it("info: init with a WRONG asset name: buy and remove are bricked, sell still works", () => {
    // second pool instance from the identical audited source
    simnet.deployContract("faktory-pool-v3-b", POOL_SRC, { clarityVersion: 7 }, DEPLOYER);
    const POOLB = DEPLOYER + ".faktory-pool-v3-b";
    deployTokens();
    fundTokenC(TOKEN, DEPLOYER, SEED + EXTRA);
    const ri = simnet.callPublicFn(
      POOLB, "initialize-pool",
      [tokCV(), Cl.stringAscii("wrong-asset"), Cl.uint(SEED), Cl.uint(EXTRA),
       Cl.stringAscii("B"), Cl.stringAscii("B")],
      DEPLOYER
    );
    expect(ri.result?.type).toBe("ok"); // init itself has no asset-name check
    // 1) BUY is bricked: the outbound token transfer needs the with-ft
    //    allowance over the stored asset name, which does not exist
    const wBefore = balSbtc(WALLET);
    const rb = simnet.callPublicFn(
      POOLB, "buy", [tokCV(), Cl.uint(1_000_000n), Cl.uint(0n)], WALLET);
    expectNotOk(rb.result, "wrong-asset buy");
    expect(balSbtc(WALLET)).toBe(wBefore); // atomic: sBTC untouched
    // 2) REMOVE-LIQUIDITY is bricked the same way (err u128): its as-contract?
    //    block declares with-ft over the stored-but-wrong asset name, so the
    //    runtime denies the outbound token move. A fresh LP holder adds
    //    (inbound trait transfers, unaffected), then fails to withdraw.
    fundTokenC(TOKEN, WALLET2, 50_000_000_000_000n); // >= ceil(1M LP share)
    const ra = simnet.callPublicFn(
      POOLB, "add-liquidity",
      [tokCV(), Cl.uint(1_000_000n), Cl.uint(1_000_000n), Cl.uint(48_000_000_000_000_000n)],
      WALLET2
    );
    console.log("[poc:verbatim] wrong-asset add-liquidity raw=" + JSON.stringify(ra.result));
    expect(ra.result?.type).toBe("ok"); // adds are inbound-only: unaffected
    const RB = getReservesB(POOLB);
    const qfB = qRemFloor(1_000_000n, RB.sbtc, RB.token, RB["lp-supply"]);
    const w2s = balSbtc(WALLET2), w2t = balTokenC(TOKEN, WALLET2);
    const rr = simnet.callPublicFn(
      POOLB, "remove-liquidity", [tokCV(), Cl.uint(1_000_000n), Cl.uint(qfB.sbtc), Cl.uint(qfB.token)], WALLET2);
    console.log("[poc:verbatim] wrong-asset remove-liquidity raw=" + JSON.stringify(rr.result));
    expectErrCode(rr.result, 128n); // bricked, same as buy
    // LP still held on pool B (atomic revert)
    expect(dec(simnet.callReadOnlyFn(POOLB, "get-balance", [Cl.principal(WALLET2)], DEPLOYER).result)).toBe(1_000_000n);
    expect(balSbtc(WALLET2)).toBe(w2s); // nothing moved
    expect(balTokenC(TOKEN, WALLET2)).toBe(w2t);
    // 3) SELL also still works: outbound sBTC uses the correct SBTC allowance
    //    and the inbound token move is trait-based, so sellers keep draining
    fundTokenC(TOKEN, WALLET, 1_000_000_000_000n);
    const rs = simnet.callPublicFn(
      POOLB, "sell", [tokCV(), Cl.uint(1_000_000_000_000n), Cl.uint(0n)], WALLET);
    console.log("[poc:verbatim] wrong-asset sell raw=" + JSON.stringify(rs.result));
    expect(rs.result?.type).toBe("ok"); // sellers unaffected
    console.log("[poc:verbatim] wrong-asset pool balances: sBTC=" +
      balSbtc(POOLB) + " token=" + balTokenC(TOKEN, POOLB) +
      " (stuck; no sweep function)");
  });
});
