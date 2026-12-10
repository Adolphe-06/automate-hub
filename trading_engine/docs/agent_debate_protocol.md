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

The orchestration framework is connected to a provider-neutral structured-output adapter, per-role model/provider configuration, a shared per-debate request budget, and strict response validation. Test doubles verify the debate lifecycle; no live model-provider call has been made because no provider credentials or model IDs are configured. Different roles are not genuinely independent models unless distinct providers/models are explicitly assigned.

The `research_cycle.run_research_cycle` entry point now fetches a bounded historical Spot Demo window, validates candle integrity before any model request, gives the same timestamped snapshot to all eight roles, runs the complete debate, and writes the transcript plus provider/model identities to a local SQLite audit journal. The `forward_evaluation` module later scores an archived verdict against subsequent unseen candles and leaves incomplete horizons pending.

The current branch is still under test and review. No API credentials are committed, no model-provider calls have been made, and no live trading or order placement is enabled.


## First model adapter milestone

`agents/llm_adapter.py` adds a provider-neutral adapter for services exposing the
OpenAI-compatible `/chat/completions` contract. It reads credentials from
environment variables only and returns strictly parsed JSON. Invalid actions,
malformed fields, provider errors and an invalid Risk Guardian response fail
closed by raising an error; they do not produce a trade verdict.

Configuration:
- `LLM_API_KEY`: provider key, stored only in a local environment or hosting secret.
- `LLM_BASE_URL`: provider API base URL (defaults to OpenRouter's compatible endpoint).
- `LLM_MODEL`: an explicitly selected model ID from the provider's current catalog.
- `AGENT_API_KEY_<ROLE>`, `AGENT_BASE_URL_<ROLE>` and `AGENT_MODEL_<ROLE>`:
  optional per-role provider credentials, endpoint and model overrides. For example,
  `AGENT_BASE_URL_BEARISH_ANALYST` can route the Bearish Analyst to a different
  provider. Unset values inherit the shared `LLM_*` defaults. Never commit real keys.
- `LLM_TIMEOUT_SECONDS`, `LLM_MAX_TOKENS` and `LLM_MAX_CALLS_PER_DEBATE`: bounded request settings. The client counts failed attempts and refuses to send request 30 by default.

A full council currently makes up to 29 model calls per debate (8 proposals,
8 critique rounds, 8 revisions, 4 tribunal votes and 1 Risk Guardian veto).
Free quotas are provider-specific and can change; check them before running a
full debate. Begin with a small test budget and do not assume a free tier is
unlimited. No key belongs in Git, issue comments or chat.

The adapter enforces `LLM_MAX_CALLS_PER_DEBATE` (29 by default), counts failed
attempts against the limit, and rejects non-HTTPS provider endpoints except local
loopback services. A separate client/budget is created for each configured role.
The adapter does not submit exchange orders. The verdict remains research-only,
and the existing demo-only and human-approval boundaries remain in force.


Example entry point (after installing the package and setting environment variables):

```python
from trading_engine.agents.llm_adapter import run_model_debate

transcript = run_model_debate({
    "symbol": "BTCUSDT",
    "timeframe": "1h",
    "candles": [],  # supply validated, timestamped market data here
    "indicators": {},
})
print(transcript.verdict.action, transcript.verdict.reason)
```

The empty candle list above is only a shape example, not suitable evidence for a
trade. A production call must supply validated market data and pass the separate
deterministic risk checks. The model council is not yet wired to any scheduled
worker, dashboard, or order executor.


### Initial free-provider choice (checked 2026-12-10)

OpenRouter is the initial provider target because it exposes an OpenAI-compatible
chat-completions API and currently lists multiple $0 model variants. Its free
variants are currently limited to 20 requests/minute and 50 requests/day; failed
attempts count toward the daily allowance. With the current 29-call full debate,
that means at most one full run per day with a limited debugging reserve. This
is a prototype quota, not a production capacity. Recheck the live limits before
use because provider quotas and model availability change.

The model catalog currently includes free variants from NVIDIA, Google, Baidu,
Particle AI, Liquid and others. Assign role-specific model IDs only after
checking that each model is currently available and returns the required JSON
reliably. Do not assume all free models have equivalent reasoning quality or
structured-output support.

**Data policy:** send only public market candles and sanitized technical/statistical
features to free public model endpoints. Never send exchange API keys, secrets,
private account balances, personal information or other confidential data.
Risk limits and final safety checks remain local and deterministic.


## Market-data quality gate

`market_quality.py` checks that a candle series has enough history, strictly
increasing timestamps, no duplicates or missing intervals, a fully closed latest
candle and acceptable freshness. The model adapter exposes
`run_validated_model_debate(...)`, which rejects invalid data before making any
LLM request and includes a machine-readable quality report in the shared snapshot.

The caller must supply the expected candle interval, current UTC time in
milliseconds and a strategy-appropriate staleness threshold. These are explicit
inputs rather than guessed by the engine. A valid data report is necessary but
not sufficient for a trade; deterministic account/exposure risk checks and
human approval remain separate gates.


## Operational safety and current limits

- A complete council may consume up to 29 provider requests. The shared budget counts failed attempts; keep it small during provider verification and never assume free quotas are permanent.
- Model confidence is validated as a finite numeric value in the interval [0, 1]. Required narrative fields must be non-empty strings; malformed output aborts the cycle rather than being coerced into a decision.
- Provider URLs must use HTTPS (HTTP is permitted only for loopback/local model servers). Credentials and model IDs are required, and URL user-info, query strings and fragments are rejected.
- The audit journal is local SQLite. Back it up before deleting the working environment; it is not yet a hosted multi-user database.
- The research cycle is a manual Python entry point, not a continuously running service or a deployed dashboard.


## Deterministic feature briefing

The research cycle and validated model-debate entrypoint attach a reproducible
OHLCV feature block computed locally from the same fully closed candles sent to
the council. Version `deterministic_ohlcv_v1` currently includes fast/slow EMA,
EMA spread, Wilder-smoothed RSI (seeded with the initial simple average), ATR
(simple mean of the latest true-range window) and ATR percentage, latest volume
versus the preceding volume window, and one-/five-candle returns. Each block records its source
window and latest candle close timestamp. It is descriptive evidence, not a
trading signal or a probability of profit.

Agents are instructed to cite exact feature names and supplied values, and to
separate measurements from interpretation. The feature builder rejects
unclosed or out-of-order candles, insufficient history, non-finite values and
inconsistent OHLC ranges, including when Candle objects are constructed directly. The same snapshot
object is passed through the orchestrator to all eight roles. The council still
needs empirical testing with real provider responses before any model quality
claim is justified.


## Evidence integrity gate

The model adapter requires proposal and critique evidence to be structured references
into the exact market snapshot supplied to that agent. Each item contains:
- `field`: a dotted path such as `indicators.values.rsi`;
- `value`: the exact value present at that path (type and value checked);
- `reasoning`: the agent's interpretation, kept separate from the measurement.

Unknown paths, fabricated values, type mismatches, free-form unsupported evidence,
empty evidence lists and oversized lists are rejected before the proposal or critique
enters the transcript. This verifies that a cited measurement exists in the snapshot;
it does not prove that the agent's interpretation or conclusion is correct. The
cross-examination and independent review remain necessary. Invalid model output
stops the debate rather than being silently accepted.


## Independent local pre-trade gate

The Risk Guardian model is not the only risk control. After the tribunal,
a separate deterministic local gate checks any approved BUY using account
equity, proposed quote size, daily PnL and explicitly configured position/daily
loss limits. This private risk context is passed only to the local gate; it is
not included in the market snapshot sent to AI providers.

A BUY is downgraded to WAIT if risk context or limits are missing, malformed,
or outside limits. The result and reason are stored as a separate
`deterministic_risk_gate` audit event. Passing this check still requires human
approval; it does not enable order execution. CLOSE and WAIT do not require a
new-position sizing check in this milestone.

Any exception or invalid response from any of the eight agents, including Risk
Guardian, aborts the cycle. The orchestrator never converts a partial debate
into a verdict or reuses an earlier agent response.
