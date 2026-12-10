"""Score one archived council verdict against later, unseen candle data."""
from __future__ import annotations

from dataclasses import asdict
from typing import Sequence

from trading_engine.audit_store import DebateAuditStore
from trading_engine.decision_evaluation import DecisionEvaluation, DecisionSample, evaluate_decisions
from trading_engine.market_data import Candle


def evaluate_audited_decision(
    *,
    audit_store: DebateAuditStore,
    run_id: int,
    future_candles: Sequence[Candle],
    horizon_bars: int,
    fee_bps: float = 10.0,
    slippage_bps: float = 5.0,
) -> DecisionEvaluation:
    """Evaluate the stored action only after enough future candles have closed.

    future_candles must include the exact decision candle plus subsequent bars.
    BUY outcomes are simulated with fees/slippage. WAIT receives a counterfactual
    BUY return. CLOSE is counted separately because this v1 evaluator does not
    assume a pre-existing portfolio position.
    """
    record = audit_store.get_run(run_id)
    if record is None:
        raise ValueError(f"Unknown debate run ID: {run_id}")
    snapshot = record["market_snapshot"]
    stored_candles = snapshot.get("candles", [])
    if not stored_candles:
        raise ValueError("The archived run has no candle timestamp to evaluate.")
    decision_close_time = int(stored_candles[-1]["close_time"])

    votes = [
        event["payload"]
        for event in record["events"]
        if event["phase"] == "tribunal_vote"
    ]
    action = record["verdict"]["action"]
    confidence = (
        sum(vote["action"] == action for vote in votes) / len(votes)
        if votes else 0.0
    )
    sample = DecisionSample(
        action=action,
        decision_close_time=decision_close_time,
        confidence=confidence,
        horizon_bars=horizon_bars,
    )
    evaluation = evaluate_decisions(
        [sample],
        future_candles,
        fee_bps=fee_bps,
        slippage_bps=slippage_bps,
    )
    if evaluation.evaluated_count == 0:
        raise RuntimeError(
            "Not enough future closed candles yet; the decision remains pending."
        )
    audit_store.save_evaluation(run_id, asdict(evaluation))
    return evaluation
