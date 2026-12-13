;; TEST SUPPORT ONLY - not part of the audited code.
;; Faithful standard SIP-010 token: exact-amount moves, no fee-on-transfer,
;; no rebasing (matches the bounty's stated token assumptions).
;; Open faucet-mint exists only to fund simnet wallets.
(impl-trait 'SP3FBR2AGK5H9QBDH3EEN6DF8EK8JY7RX8QJ5SVTE.sip-010-trait-ft-standard.sip-010-trait)

(define-fungible-token launch-token)
(define-constant ERR_NOT_TOKEN_OWNER (err u4))

(define-public (transfer (amount uint) (sender principal) (recipient principal) (memo (optional (buff 34))))
  (begin
    (asserts! (is-eq tx-sender sender) ERR_NOT_TOKEN_OWNER)
    (try! (ft-transfer? launch-token amount sender recipient))
    (match memo to-print (print to-print) 0x00)
    (ok true)
  )
)

(define-read-only (get-name) (ok "launch-token"))
(define-read-only (get-symbol) (ok "LTKN"))
(define-read-only (get-decimals) (ok u6))
(define-read-only (get-balance (who principal)) (ok (ft-get-balance launch-token who)))
(define-read-only (get-total-supply) (ok (ft-get-supply launch-token)))
(define-read-only (get-token-uri) (ok none))

;; test-only faucet (standard mint semantics; simnet has no signer abstraction)
(define-public (faucet-mint (amount uint) (recipient principal))
  (ft-mint? launch-token amount recipient)
)
