# Daily portfolio PnL reconciliation

The daily PnL module is deliberately separate from the trade-history endpoint.
It calculates **portfolio equity PnL**, not realized PnL per individual trade.

## Formula

`daily PnL = closing Spot equity - opening Spot equity - net external flows`

- Deposits are positive external flows and are subtracted from the equity change.
- Withdrawals are negative external flows and therefore added back.
- Internal Spot buys/sells are not external flows.
- Trading commissions and mark-to-market changes are included insofar as they are
  already reflected in the valued account balances.

## Fail-closed requirements

The calculation is unavailable unless all of the following are true:

1. The opening account valuation is complete and timestamped exactly at 00:00 UTC.
2. The closing valuation is complete and falls on the same UTC day.
3. Both valuations use the same quote asset.
4. The caller explicitly confirms that the external-flow history for the entire
   interval is complete.
5. Every external flow is represented in the same quote asset, has a timestamp
   inside the snapshot interval, and has a unique stable reference.

This module does not fetch or infer deposits, withdrawals, transfers, conversions,
rewards, or other wallet activity. A caller must not set
`external_flow_history_complete=True` unless all applicable activity sources
have actually been reconciled. If coverage is uncertain, pass `False`; PnL
remains unavailable.

## Current limitations

- Binance `GET /api/v3/myTrades` returns trade history for a specified symbol;
  it is not a complete account-wide ledger by itself.
- The module currently accepts externally reconciled flows; it does not yet
  discover every account asset, symbol, or wallet transaction automatically.
- It does not calculate tax lots, realized PnL per trade, or a complete
  transfer/conversion ledger.
- A percentage return is omitted when opening equity is zero.
- No trading decision is permitted merely because this calculation succeeds.
  The deterministic risk gate, independent agent tribunal, and human review
  remain separate safeguards.

The result is a conservative accounting building block, not proof that all
Binance account activity has been imported.
