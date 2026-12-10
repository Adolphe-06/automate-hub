import pytest

from trading_engine.agents.debate import DebateVerdict, Proposal, Revision, TribunalVote
from trading_engine.agents.orchestrator import DebateTranscript
from trading_engine.audit_store import DebateAuditStore
from trading_engine.forward_evaluation import evaluate_audited_decision
from trading_engine.market_data import Candle


def make_candles():
    prices = [100, 100, 100, 105, 110]
    return [
        Candle(
            index * 60_000, price, price + 1, price - 1, price, 10,
            (index + 1) * 60_000 - 1,
        )
        for index, price in enumerate(prices)
    ]


def save_wait_run(store):
    proposal = Proposal(
        "Market Analyst", "WAIT", 0.7, "No clear edge.",
        ("low confidence",), "A repeatable signal appears.",
    )
    votes = tuple(
        TribunalVote(role, "WAIT", "Insufficient evidence.")
        for role in ("Market Analyst", "Technical Analyst", "Quant Analyst", "Chief Judge")
    )
    revision = Revision(
        "Market Analyst", "WAIT", "WAIT", 0.7,
        "No new evidence changes the view.", (),
    )
    transcript = DebateTranscript(
        (proposal,), (), (revision,), votes, False,
        DebateVerdict("WAIT", False, "No trade majority.", (), 1, 0, 1),
    )
    candles = make_candles()[:3]
    snapshot = {
        "symbol": "BTCUSDT",
        "interval": "1m",
        "candles": [
            {
                "open_time": c.open_time,
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "volume": c.volume,
                "close_time": c.close_time,
            }
            for c in candles
        ],
    }
    return store.save_transcript(transcript, snapshot)


def test_forward_evaluation_scores_only_future_bars_and_persists(tmp_path):
    store = DebateAuditStore(tmp_path / "evaluation.sqlite3")
    run_id = save_wait_run(store)
    evaluation = evaluate_audited_decision(
        audit_store=store,
        run_id=run_id,
        future_candles=make_candles(),
        horizon_bars=2,
        fee_bps=0,
        slippage_bps=0,
    )
    assert evaluation.evaluated_count == 1
    assert evaluation.wait_count == 1
    assert evaluation.outcomes[0].decision_close_time == 179_999
    assert evaluation.outcomes[0].entry_time == 180_000
    saved = store.get_run(run_id)
    assert saved["evaluation"]["result"]["evaluated_count"] == 1


def test_forward_evaluation_stays_pending_without_future_history(tmp_path):
    store = DebateAuditStore(tmp_path / "pending.sqlite3")
    run_id = save_wait_run(store)
    with pytest.raises(RuntimeError, match="remains pending"):
        evaluate_audited_decision(
            audit_store=store,
            run_id=run_id,
            future_candles=make_candles()[:3],
            horizon_bars=2,
        )
    assert store.get_run(run_id)["evaluation"] is None


def test_forward_evaluation_rejects_unknown_run(tmp_path):
    store = DebateAuditStore(tmp_path / "missing.sqlite3")
    with pytest.raises(ValueError, match="Unknown"):
        evaluate_audited_decision(
            audit_store=store, run_id=999, future_candles=make_candles(), horizon_bars=1
        )
