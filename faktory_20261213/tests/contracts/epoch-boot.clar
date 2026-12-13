;; TEST SUPPORT ONLY - advancing the simnet session epoch to latest at
;; initSession time. This makes clarinet deploy the real mainnet sBTC
;; contracts and mint the configured sbtc_balance (1_000_000_000 sats, see
;; settings/Devnet.toml) to every simnet account, so the battery runs against
;; the real sBTC code with no stub. See FINDINGS.md deviations.
(define-read-only (epoch-probe) u42)
