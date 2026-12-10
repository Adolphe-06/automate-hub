import pytest

from trading_engine.agents.debate import Proposal, Revision, TribunalVote
from trading_engine.audit_store import DebateAuditStore
from trading_engine.market_data import Candle
from trading_engine.research_cycle import run_research_cycle


ROLES = (
    "Market Analyst", "Bullish Analyst", "Bearish Analyst", "Technical Analyst",
    "Quant Analyst", "Devil's Advocate", "Risk Guardian", "Chief Judge",
)


def make_candles(count=32, gap_at=None):
    result = []
    for index in range(count):
        open_time = index * 60_000
        if gap_at is not None and index >= gap_at:
            open_time += 60_000
        price = 100 + index
        result.append(Candle(
            open_time, price, price + 1, price - 1, price, 10,
            open_time + 59_999,
        ))
    return result


class FakeMarketClient:
    def __init__(self, candles):
        self.candles = candles

    def historical_klines(self, **kwargs):
        return self.candles


class FakeAgent:
    def __init__(self, role):
        self.role = role
        self.model = "deterministic-test-agent"
        self.client = type(
            "Client", (), {"settings": type("Settings", (), {"base_url": "https://mock.example/v1"})()}
        )()

    def propose(self, snapshot):
        return Proposal(
            self.role, "WAIT", 0.5, "Insufficient evidence to take risk.",
            ("test-only deterministic evidence",), "A validated edge is demonstrated.",
        )

    def critique(self, snapshot, proposals):
        return ()

    def revise(self, snapshot, proposal, critiques):
        return Revision(
            self.role, proposal.action, "WAIT", 0.5,
            "No objection changes the conservative initial view.", (),
        )

    def vote(self, snapshot, proposals, critiques, revisions):
        return TribunalVote(self.role, "WAIT", "Research test defaults to WAIT.")

    def risk_veto(self, snapshot, proposals, critiques, revisions):
        return False


def cycle_kwargs(client, store):
    return {
        "client": client,
        "audit_store": store,
        "symbol": "BTCUSDT",
        "interval": "1m",
        "start_time": 0,
        "end_time": 2_000_000,
        "expected_interval_ms": 60_000,
        "now_ms": 32 * 60_000 + 1_000,
        "max_staleness_ms": 5_000,
        "min_candles": 30,
    }


def test_research_cycle_validates_then_runs_and_audits_eight_roles(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "trading_engine.research_cycle.build_model_council",
        lambda settings: tuple(FakeAgent(role) for role in ROLES),
    )
    store = DebateAuditStore(tmp_path / "research.sqlite3")
    result = run_research_cycle(
        **cycle_kwargs(FakeMarketClient(make_candles()), store),
        market_context={"source": "test"},
    )

    assert result.symbol == "BTCUSDT"
    assert result.candle_count == 32
    assert result.action == "WAIT"
    assert result.debate_approved is False
    assert result.execution_enabled is False
    saved = store.get_run(result.audit_run_id)
    assert saved is not None
    assert saved["market_snapshot"]["data_quality"]["valid"] is True
    assert len(saved["agents"]) == 8
    assert len([event for event in saved["events"] if event["phase"] == "proposal"]) == 8


def test_research_cycle_blocks_bad_market_data_before_model_call(tmp_path, monkeypatch):
    def forbidden_model_build(settings):
        raise AssertionError("No model must be initialized for invalid market data.")

    monkeypatch.setattr(
        "trading_engine.research_cycle.build_model_council", forbidden_model_build
    )
    store = DebateAuditStore(tmp_path / "research.sqlite3")
    kwargs = cycle_kwargs(FakeMarketClient(make_candles(gap_at=20)), store)
    with pytest.raises(RuntimeError, match="before any model call"):
        run_research_cycle(**kwargs)
    assert store.list_runs() == []
