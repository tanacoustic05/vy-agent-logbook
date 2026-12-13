;; TEST SUPPORT ONLY - decoy SIP-010 used to prove the pool rejects any token
;; whose contract principal differs from the initialized one (ERR_WRONG_TOKEN).
(impl-trait 'SP3FBR2AGK5H9QBDH3EEN6DF8EK8JY7RX8QJ5SVTE.sip-010-trait-ft-standard.sip-010-trait)

(define-fungible-token decoy-token)
(define-constant ERR_NOT_TOKEN_OWNER (err u4))

(define-public (transfer (amount uint) (sender principal) (recipient principal) (memo (optional (buff 34))))
  (begin
    (asserts! (is-eq tx-sender sender) ERR_NOT_TOKEN_OWNER)
    (try! (ft-transfer? decoy-token amount sender recipient))
    (match memo to-print (print to-print) 0x00)
    (ok true)
  )
)

(define-read-only (get-name) (ok "decoy-token"))
(define-read-only (get-symbol) (ok "DCOY"))
(define-read-only (get-decimals) (ok u6))
(define-read-only (get-balance (who principal)) (ok (ft-get-balance decoy-token who)))
(define-read-only (get-total-supply) (ok (ft-get-supply decoy-token)))
(define-read-only (get-token-uri) (ok none))

(define-public (faucet-mint (amount uint) (recipient principal))
  (ft-mint? decoy-token amount recipient)
)
