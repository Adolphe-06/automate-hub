# Adversarial multi-agent trading council

The multi-agent debate is a core product requirement. The council must expose disagreement and prefer WAIT when evidence is insufficient. Agreement does not guarantee profit.

## Eight specialist roles
1. **Market Analyst** — market regime, volatility, liquidity and context.
2. **Bullish Analyst** — strongest evidence-based case for BUY.
3. **Bearish Analyst** — strongest case against BUY and for CLOSE when appropriate.
4. **Technical Analyst** — price structure, trend, support/resistance and indicators.
5. **Quant Analyst** — statistical evidence, sample size, uncertainty and out-of-sample performance.
6. **Devil's Advocate** — attacks assumptions, confirmation bias and alternative explanations.
7. **Risk Guardian** — independently checks exposure, drawdown, liquidity, fees and operational risk; may veto every trade.
8. **Chief Judge** — chairs the tribunal; cannot overrule Risk Guardian.

## Battle sequence
1. Evidence briefing: same timestamped market snapshot and data-quality report for all.
2. Independent proposals: specialists submit action, confidence, evidence and invalidation before seeing others' conclusions.
3. Cross-examination: agents challenge named claims, with evidence and severity.
4. Destruction round: Devil's Advocate and opponents search for falsifying evidence and hidden assumptions.
5. Reconstruction: agents defend, weaken, reverse or withdraw positions with reasons.
6. Risk gate: deterministic Risk Guardian veto blocks any trade regardless of votes.
7. Independent tribunal: at least three independent votes; strict majority required. Critical unresolved objections or ties mean WAIT.
8. Audit record: save snapshot, proposals, critiques, revisions, votes, veto and final explanation.

## Actions
- BUY: consider opening/increasing a Spot position, only after separate risk checks and human approval.
- CLOSE: reduce/close an existing Spot position; never open a short.
- WAIT: no action; default when evidence is weak or a critical objection remains.

## First-release safety
- Binance Spot Demo only; no leverage, Futures or live trading.
- No order placement until debate, backtests, risk controls and demo process are validated.
- Human approval for every simulated order initially.
- Agents cannot change risk limits, bypass exchange restrictions or self-authorize execution.
- Confidence is an opinion score, not probability of profit.
- Critiques must cite measurable evidence or explicit assumptions; preserve minority dissent.

## Implementation status
The Python contracts and verdict resolver exist in agents/debate.py. The provider-neutral orchestration layer now exists in agents/orchestrator.py: it requires exactly eight distinct roles, collects independent proposals before cross-examination, gathers critiques, requests revisions, collects four distinct tribunal votes, and applies the Risk Guardian veto. It returns a structured transcript for auditing.

This is an orchestration framework, not yet eight running LLMs. Test doubles currently verify the debate lifecycle. Next: implement a structured-output model adapter, assign separate model/provider configurations, add bounded retries/timeouts and persistent audit storage. No model API credentials are committed and no live trading or order placement is enabled.
