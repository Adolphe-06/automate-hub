from trading_engine.agents.debate import (
    Critique, DebateVerdict, Proposal, Revision, TribunalVote,
)
from trading_engine.agents.orchestrator import DebateTranscript
from trading_engine.audit_store import DebateAuditStore


def sample_transcript():
    proposal = Proposal(
        "Bullish Analyst", "BUY", 0.7, "Momentum is improving.",
        ("fast average above slow average",), "Close below recent swing low.",
    )
    critique = Critique(
        "Bearish Analyst", "Bullish Analyst", "The move may be overextended.",
        ("recent candle range expanded",), "high",
    )
    revision = Revision(
        "Bullish Analyst", "BUY", "WAIT", 0.4,
        "The overextension concern is not resolved.", ("Need a pullback.",),
    )
    votes = (
        TribunalVote("Market Analyst", "WAIT", "Regime unclear."),
        TribunalVote("Technical Analyst", "WAIT", "Momentum is weakening."),
        TribunalVote("Quant Analyst", "WAIT", "Insufficient sample."),
        TribunalVote("Chief Judge", "WAIT", "Preserve capital."),
    )
    verdict = DebateVerdict(
        "WAIT", False, "Unresolved objections remain.",
        ("Need a pullback.",), 1, 1, 1,
    )
    return DebateTranscript(
        (proposal,), (critique,), (revision,), votes, True, verdict
    )


def test_audit_store_persists_ordered_debate_and_redacts_secrets(tmp_path):
    store = DebateAuditStore(tmp_path / "audit.sqlite3")
    run_id = store.save_transcript(
        sample_transcript(),
        {
            "symbol": "BTCUSDT",
            "interval": "1h",
            "last_price": 100,
            "api_key": "must-not-be-stored",
            "context": {"api_secret": "also-secret", "trend": "up"},
        },
        agent_metadata={
            "Bullish Analyst": {
                "provider": "ProviderA",
                "model": "free-model",
                "api_key": "must-not-be-stored",
            }
        },
    )

    saved = store.get_run(run_id)
    assert saved is not None
    assert saved["symbol"] == "BTCUSDT"
    assert saved["market_snapshot"]["api_key"] == "[REDACTED]"
    assert saved["market_snapshot"]["context"]["api_secret"] == "[REDACTED]"
    assert [event["phase"] for event in saved["events"]] == [
        "proposal", "critique", "revision",
        "tribunal_vote", "tribunal_vote", "tribunal_vote", "tribunal_vote",
        "risk_veto", "deterministic_risk_gate", "verdict",
    ]
    assert saved["verdict"]["action"] == "WAIT"
    assert saved["risk_veto"] is True
    assert saved["agents"] == [{
        "role": "Bullish Analyst", "provider": "ProviderA", "model": "free-model"
    }]
    assert store.list_runs()[0]["id"] == run_id


def test_audit_store_supports_shared_in_memory_database():
    store = DebateAuditStore(":memory:")
    run_id = store.save_transcript(sample_transcript(), {"symbol": "ETHUSDT"})
    assert store.get_run(run_id)["symbol"] == "ETHUSDT"


def test_audit_store_rejects_invalid_list_limit(tmp_path):
    store = DebateAuditStore(tmp_path / "audit.sqlite3")
    try:
        store.list_runs(0)
    except ValueError as exc:
        assert "limit" in str(exc)
    else:
        raise AssertionError("Expected invalid list limit to be rejected.")
