# Step 2 — Spot account history and PnL: implementation status

This document records what the trading engine can and cannot currently prove.
Step 2 must remain **in progress** until the open coverage items below are resolved.

## Implemented foundations

- Read-only Binance Spot Demo account snapshot and conservative USDT valuation.
- Per-symbol `myTrades` retrieval using bounded forward pagination from an explicitly supplied trade ID.
- SQLite persistence for trade fills, per-symbol checkpoints, and normalized account activity.
- Trade-fill normalization that preserves commission amounts in their original asset.
- Daily portfolio-equity PnL, fail-closed unless opening/closing valuations and complete external-flow reconciliation are supplied.
- FIFO realized PnL per symbol for supplied fills. Base-asset and quote-asset commissions are accounted for. A third-asset fee without a historical quote valuation marks the calculation incomplete. The read-only \`trading-engine-realized-pnl\` CLI reports the saved results.
- Read-only local report command: `trading-engine-realized-pnl --database <path>`.

## Verified on Binance Spot Demo

The project preflight has passed these read-only checks against `https://demo-api.binance.com`:

- `GET /api/v3/ping`
- `GET /api/v3/exchangeInfo`
- `GET /api/v3/account`
- `GET /api/v3/myTrades` for the explicitly checked `BTCUSDT` symbol

The checked `BTCUSDT` trade sample was empty. This is a successful permission/response check, not proof that all symbols or the complete account history were imported.

## Important limits — not complete

1. **No complete historical symbol inventory.** `myTrades` is per symbol. The importer requires caller-supplied symbols and starting trade IDs. It does not discover the first-ever fill ID or every symbol ever traded.
2. **Wallet and other account activity are unavailable at the tested Demo routes.** Four signed read-only probes were attempted through `https://demo-api.binance.com`: deposits (`/sapi/v1/capital/deposit/hisrec`), withdrawals (`/sapi/v1/capital/withdraw/history`), asset dividends (`/sapi/v1/asset/assetDividend`), and Convert trade history (`/sapi/v1/convert/tradeFlow`). All four returned HTTP 404. The capability registry records these exact routes as `unsupported` for the tested Demo URL. This is evidence about the tested Demo routes, not a claim that the same endpoints are unavailable on Binance production. Do not switch to the live host. Account transfers and dust history remain untested. Do not mark any of these sources complete.
3. **No verified external-flow ledger.** Until every required source is imported, paginated, classified, and reconciled, daily portfolio PnL must remain unavailable.
4. **FIFO PnL is scoped to supplied fills.** A sell exceeding locally known inventory is incomplete, which may mean opening buys are outside the imported window. PnL is calculated separately in each symbol's quote asset; quote currencies are not combined.
5. **Third-asset commissions need historical pricing.** A commission paid in BNB or another asset cannot be treated as zero. The current FIFO report flags that result as incomplete.

## Demo endpoint caution

Binance's [Spot Demo Mode documentation](https://github.com/binance/binance-spot-api-docs/blob/master/demo-mode/general-info.md) specifies the Demo REST API URL as `https://demo-api.binance.com/api` for the Spot REST API. It does not provide a corresponding Wallet SAPI Demo base URL or explicitly verify the wallet-history endpoints. The four tested Wallet SAPI routes returned HTTP 404 at the Demo host. Therefore, these routes are recorded as unavailable at the tested Demo URL and must not be treated as available merely because their production documentation exists. Do not switch to the live host to fill this gap.

The separate [Spot Testnet documentation](https://github.com/binance/binance-spot-api-docs/blob/master/testnet/general-info.md) says Testnet supports only `/api/*`; that restriction is specific to Testnet and must not be assumed to describe Spot Demo.

## Conditions to close Step 2

- Obtain an authoritative Binance confirmation or documented Demo endpoint route for Wallet history; do not attempt live SAPI or enable privileged permissions as a workaround. If Binance does not expose those sources in Demo, retain an explicit unsupported/unavailable scope and do not label the entire financial ledger complete.
- Establish a trustworthy inventory of every symbol with relevant account history and the earliest covered trade IDs.
- Import and persist each supported source with exhausted pagination and stable deduplication.
- Reconcile deposits, withdrawals, internal transfers, rewards, conversions, and trading fees without double-counting.
- Value all fee assets at the relevant historical time, or keep the affected PnL incomplete.
- Validate daily equity PnL and per-symbol FIFO realized PnL against reconciled history, including missing-history and partial-import cases.

**Latest CI verification:** 353 tests passed on the \`trading-engine-foundation\` branch. This is automated code validation; the local PC has to synchronize the branch and run the Demo import before any real Demo-history result can be asserted.\n\n**Completion rule:** never set account-wide ledger completeness or present PnL as complete while any required source, symbol, history window, fee valuation, or reconciliation check is unresolved.
