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
mark-to-market drawdown, win rate, trade count, trades, and an equity curve.
These are simulation outputs, not forecasts. A single strategy and a short
history are not evidence of an edge. Before considering any live use, the
engine needs out-of-sample evaluation, multiple market regimes, realistic
exchange filters, and sensitivity tests for fees/slippage.
