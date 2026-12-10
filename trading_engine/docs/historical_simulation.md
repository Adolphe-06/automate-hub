# Historical simulation

The first simulator is intentionally small and deterministic. It uses a
long-only moving-average regime as a test strategy, not as a recommendation
or a claim of profitability.

## Execution assumptions

- A signal at candle index *i* uses only candles with indices less than *i*.
- Orders are simulated at candle *i* open, never at the close used to form
  the signal. This avoids same-candle look-ahead.
- Entry and exit both include configurable fees and adverse slippage.
- Any remaining position is liquidated at the final candle close, with costs.
- No leverage, short selling, borrowing, exchange orders, or live endpoints.

## Metrics

The result reports ending quote balance, total return, maximum observed
drawdown using interim mark-to-market values and final realized liquidation costs, win rate, trade count, trades, and an equity curve.
These are simulation outputs, not forecasts. A single strategy and a short
history are not evidence of an edge. Before considering any live use, the
engine needs out-of-sample evaluation, multiple market regimes, realistic
exchange filters, and sensitivity tests for fees/slippage.


## Historical candle retrieval

The Binance Spot Demo REST client exposes `klines` for a single bounded page
and `historical_klines` for paginated history. Both use the public
`GET /api/v3/klines` endpoint and do not require API credentials.

- Timestamps are Unix milliseconds.
- The caller must provide a start and end time for historical pagination.
- The page size is capped at 1,000 and the total download has a hard cap.
- Pagination advances from the previous candle close time plus one millisecond,
  avoiding repeated candles between pages.
- Retrieved candles must still pass the independent market-data quality gate
  before they are used for a model debate.
