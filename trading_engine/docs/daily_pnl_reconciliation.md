# Daily portfolio PnL reconciliation

The daily PnL module calculates **portfolio equity PnL**, not realized PnL per
individual trade.

## Formula

`daily PnL = closing Spot equity - opening Spot equity - net external flows`

- Deposits are positive external flows and are subtracted from the equity change.
- Withdrawals are negative external flows and therefore added back.
- Internal Spot buys/sells are not external flows.
- Trading commissions and mark-to-market changes are included insofar as they
  are already reflected in valued account balances.

## Mandatory ledger coverage evidence

A caller cannot mark the ledger complete with a simple boolean. The calculation
requires a `LedgerReconciliation` whose interval exactly matches both valuation
snapshots and whose required source categories are all marked complete:

- Spot deposits;
- Spot withdrawals;
- account transfers;
- rewards and distributions;
- trade history for **all symbols**;
- conversions and dust operations.

It also requires exhausted pagination, complete symbol coverage, and zero
unclassified activity. Missing categories, incomplete pages, unenumerated
symbols, unknown activity, or mismatched time ranges make daily PnL unavailable.

This is an auditable contract for the future importer, not cryptographic proof
that the upstream source data is correct. The importer must mark a category
complete only after actually fetching and validating its entire applicable
history. Unsupported or unavailable Binance Demo history must remain
incomplete. Never set these flags merely to make the PnL calculation pass.

## Current limitations

- Binance `GET /api/v3/myTrades` is queried for a specified symbol; one call is
  not a complete account-wide ledger.
- This project has not yet implemented automatic discovery of every symbol or
  automatic ingestion/reconciliation of all flow categories.
- External flows must be supplied in the same quote asset as verified amounts.
- Raw fills are normalized by `trade_ledger.normalize_spot_trade_fills` using
  decimal arithmetic. The commission amount and its original asset are kept
  separately. A commission paid in BNB or another non-USDT asset cannot be
  subtracted accurately from USDT PnL until it is valued using an appropriate
  historical price; no current-price or 1:1 assumption is allowed.
- The module does not calculate tax lots or realized PnL per individual trade.
- A successful PnL calculation does not authorize a trade. The deterministic
  risk gate, independent agent tribunal, and human review remain separate.

## Spot symbol discovery

The current account balance plus Spot exchange metadata can identify active direct `BASE/USDT` pairs for assets that are non-zero now. This is useful for current valuation candidates and a starting point for per-symbol trade imports. It cannot identify a pair whose asset was fully sold before the account snapshot. Therefore this discovery result always reports historical symbol coverage as incomplete; it must never be used alone to set `all_symbols_covered=True` in `LedgerReconciliation`.
