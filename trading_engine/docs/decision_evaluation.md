# Decision evaluation

The evaluator scores timestamped council decisions on later, unseen candles.
A decision timestamp must match a candle close. Entry is simulated at the next
candle open and exit at the close after the requested number of future bars.
Fees and adverse slippage are included on both sides.

## Interpretation

- BUY precision is the fraction of evaluated BUY decisions with positive
  counterfactual net return after costs.
- Average BUY return is the mean net return for evaluated BUY decisions.
- WAIT opportunity return is the hypothetical BUY return had the system
  entered after a WAIT. Negative values represent losses that WAIT avoided;
  positive values represent missed upside.
- CLOSE is counted separately. This first evaluator does not model an existing
  portfolio, so CLOSE is not treated as a short trade or as a BUY.
- Decisions without enough future candles are skipped and counted.

## Limits

This is an outcome-scoring component, not proof of predictive skill. Results
must be reported with sample size, horizon, fees, slippage and market regime.
Do not tune prompts or strategies on the same evaluation period and then call
that period out-of-sample. Use separate development and untouched test periods.


## Archived-decision workflow

`research_cycle.run_research_cycle` stores the full debate and the exact
validated candle snapshot in the local SQLite audit journal. Later,
`forward_evaluation.evaluate_audited_decision` retrieves the archived action
and decision timestamp, waits until enough subsequent candles exist, and
persists the evaluation beside the original run. The evaluation confidence is
the fraction of tribunal votes matching the archived verdict; it is not a
calibrated probability.

A run with insufficient future candles remains pending and is not marked as
evaluated. Each run accepts one final evaluation record in this version.
