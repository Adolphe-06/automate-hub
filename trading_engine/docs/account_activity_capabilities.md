# Binance account activity capability registry

## Why this exists

A complete daily PnL calculation needs more than trades and current balances.
Deposits, withdrawals, transfers, rewards, conversions, dust operations, and
the full historical symbol inventory can all affect reconciliation.

The registry in `account_activity_capabilities.py` deliberately separates:

- `demo_verified`: a controlled read-only request has succeeded against the
  Demo environment and its response has been validated;
- `documented_not_demo_verified`: an endpoint is documented, but Demo support
  has not been demonstrated;
- `not_tested`: no safe capability conclusion is available;
- `unsupported`: the integration explicitly does not support the source.

Only `demo_verified` is eligible to be counted as Demo source capability.
Even that status alone is not ledger evidence: each requested interval still
needs complete pagination, record validation, and symbol coverage.

## Current conservative status

| Ledger source | API family | Status | Limitation |
|---|---|---|---|
| Spot trade history | Spot REST `GET /api/v3/myTrades` | documented_not_demo_verified | Per-symbol endpoint; no complete historical symbol inventory |
| Spot deposits | Wallet SAPI | not_tested | Demo support and permission requirements not verified |
| Spot withdrawals | Wallet SAPI | not_tested | Demo support and permission requirements not verified |
| Account transfers | Wallet SAPI | not_tested | Transfer direction/types and Demo coverage not verified |
| Rewards/distributions | Wallet SAPI | not_tested | Multiple products may have separate history endpoints |
| Conversions/dust | Wallet SAPI | not_tested | Separate history and pagination behavior not verified |

The official Spot Demo guide instructs users to use the Spot API documentation
with the Demo REST base URL. It does not, by itself, prove that every Wallet
SAPI endpoint is available in Demo. The official Spot REST API documents
`/api/v3/myTrades` as a symbol-specific account trade-history endpoint.
Therefore this project does not infer SAPI support from the Spot Demo base URL.

## Safe verification sequence

1. Confirm endpoint family and current official parameter/response schema.
2. Confirm the Demo API key has read permission only; never enable withdrawals
   or trading for ledger verification.
3. Send a bounded, signed GET request to the Demo host only.
4. Treat permission errors, unknown endpoints, malformed responses, and
   incomplete pagination as unavailable evidence.
5. Validate timestamps, asset identifiers, amounts, page boundaries, duplicate
   records, and source-specific semantics.
6. Mark a capability `demo_verified` only after the controlled test passes.
7. Create interval-specific `SourceCoverageEvidence` only after all pages
   for that exact interval have been retrieved and validated.

No withdrawal, transfer, conversion, dust, or order-creation endpoint should
ever be called by this verification workflow.

## Historical symbol inventory limitation

`/api/v3/myTrades` requires a symbol. Current balances cannot reveal symbols
that were completely sold in the past. Until an independently complete
historical symbol inventory is available, trade-history coverage must remain
incomplete and daily PnL must remain unavailable rather than fabricated.

## References

- Binance Spot Demo Mode guide:
  https://github.com/binance/binance-spot-api-docs/blob/master/demo-mode/general-info.md
- Binance Spot REST API:
  https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md
- Binance Wallet API documentation:
  https://developers.binance.com/en/docs/wallet
