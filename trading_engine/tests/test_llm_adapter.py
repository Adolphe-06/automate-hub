import json

import pytest

from trading_engine.agents.debate import AGENT_ROLES
from trading_engine.agents.llm_adapter import (
    ModelDebateAgent, ModelSettings, OpenAICompatibleClient, build_model_council,
)


class FakeResponse:
    def __init__(self, content):
        self.content = content
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return {"choices": [{"message": {"content": json.dumps(self.content)}}]}


def settings():
    return ModelSettings(
        api_key="test-secret", base_url="https://provider.example/v1",
        default_model="test/free-model",
    )


def test_builds_exactly_eight_distinct_role_agents():
    agents = build_model_council(settings())
    assert len(agents) == 8
    assert {agent.role for agent in agents} == set(AGENT_ROLES)
    assert all(agent.model == "test/free-model" for agent in agents)


def test_role_specific_model_override(monkeypatch):
    monkeypatch.setenv("AGENT_MODEL_BEARISH_ANALYST", "provider/second-model")
    agent = build_model_council(settings())[2]
    assert agent.role == "Bearish Analyst"
    assert agent.model == "provider/second-model"


def test_client_sends_openai_compatible_request_and_parses_json(monkeypatch):
    seen = {}

    def fake_post(url, **kwargs):
        seen["url"] = url
        seen.update(kwargs)
        return FakeResponse({"action": "WAIT"})

    monkeypatch.setattr("trading_engine.agents.llm_adapter.requests.post", fake_post)
    result = OpenAICompatibleClient(settings()).complete(
        model="test/free-model", system="system", user="user",
    )
    assert result == {"action": "WAIT"}
    assert seen["url"] == "https://provider.example/v1/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer test-secret"
    assert seen["json"]["model"] == "test/free-model"
    assert seen["timeout"] == 25.0


def test_agent_rejects_invalid_model_action(monkeypatch):
    agent = ModelDebateAgent(
        role="Bullish Analyst",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    monkeypatch.setattr(
        agent, "_ask",
        lambda *args, **kwargs: {
            "action": "MAYBE", "confidence": 0.5, "thesis": "unclear",
            "evidence": [], "invalidation": "unknown",
        },
    )
    with pytest.raises(ValueError, match="invalid action"):
        agent.propose({"symbol": "BTCUSDT"})


def test_agent_requires_explicit_boolean_risk_veto(monkeypatch):
    agent = ModelDebateAgent(
        role="Risk Guardian",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    monkeypatch.setattr(agent, "_ask", lambda *args, **kwargs: {"risk_veto": "false"})
    with pytest.raises(ValueError, match="boolean"):
        agent.risk_veto({}, [], [], [])


def test_model_settings_fail_closed_without_credentials(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MODEL", "provider/model")
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        ModelSettings.from_env()


def test_model_settings_require_explicit_model(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    with pytest.raises(RuntimeError, match="LLM_MODEL"):
        ModelSettings.from_env()


def test_client_enforces_per_debate_call_budget(monkeypatch):
    from trading_engine.agents.llm_adapter import ModelSettings

    calls = []
    monkeypatch.setattr(
        "trading_engine.agents.llm_adapter.requests.post",
        lambda *args, **kwargs: (calls.append(1) or FakeResponse({"ok": True})),
    )
    limited = ModelSettings(
        api_key="test-secret", base_url="https://provider.example/v1",
        default_model="test/free-model", max_calls_per_debate=1,
    )
    client = OpenAICompatibleClient(limited)
    assert client.complete(model="m", system="s", user="u") == {"ok": True}
    with pytest.raises(RuntimeError, match="budget exhausted"):
        client.complete(model="m", system="s", user="u")
    assert len(calls) == 1
    assert client.calls_made == 1


def test_client_counts_failed_attempt_against_budget(monkeypatch):
    import requests
    from trading_engine.agents.llm_adapter import ModelSettings

    def fail(*args, **kwargs):
        raise requests.Timeout("private request detail")

    monkeypatch.setattr("trading_engine.agents.llm_adapter.requests.post", fail)
    limited = ModelSettings(
        api_key="test-secret", base_url="https://provider.example/v1",
        default_model="test/free-model", max_calls_per_debate=1,
    )
    client = OpenAICompatibleClient(limited)
    with pytest.raises(RuntimeError, match="provider request failed"):
        client.complete(model="m", system="s", user="u")
    with pytest.raises(RuntimeError, match="budget exhausted"):
        client.complete(model="m", system="s", user="u")
    assert client.calls_made == 1


def test_provider_url_requires_https_except_localhost():
    from trading_engine.agents.llm_adapter import ModelSettings

    with pytest.raises(ValueError, match="HTTPS"):
        ModelSettings(api_key="x", base_url="http://remote.example/v1", default_model="m")
    ModelSettings(api_key="x", base_url="http://localhost:11434/v1", default_model="m")


def test_each_agent_can_use_a_different_provider(monkeypatch):
    monkeypatch.setenv("AGENT_API_KEY_BEARISH_ANALYST", "bearish-secret")
    monkeypatch.setenv("AGENT_BASE_URL_BEARISH_ANALYST", "https://second-provider.example/v1")
    monkeypatch.setenv("AGENT_MODEL_BEARISH_ANALYST", "second/free-model")
    agents = build_model_council(settings())
    bearish = agents[2]
    assert bearish.model == "second/free-model"
    assert bearish.client.settings.api_key == "bearish-secret"
    assert bearish.client.settings.base_url == "https://second-provider.example/v1"
    assert agents[0].client.settings.base_url == "https://provider.example/v1"
    assert agents[0].client.settings.api_key == "test-secret"


def test_eight_agents_share_one_global_debate_budget():
    from trading_engine.agents.llm_adapter import CallBudget

    budget = CallBudget(1)
    first = OpenAICompatibleClient(settings(), budget=budget)
    second = OpenAICompatibleClient(settings(), budget=budget)
    first.budget.consume()
    with pytest.raises(RuntimeError, match="budget exhausted"):
        second.budget.consume()
    assert first.calls_made == second.calls_made == 1


def test_validated_entrypoint_blocks_bad_market_data_before_any_model_call(monkeypatch):
    import trading_engine.agents.llm_adapter as adapter
    from trading_engine.market_data import Candle

    def should_not_run(*args, **kwargs):
        raise AssertionError("LLM must not be called when market data is invalid.")

    monkeypatch.setattr(adapter, "run_model_debate", should_not_run)
    with pytest.raises(RuntimeError, match="quality gate rejected"):
        adapter.run_validated_model_debate(
            {"symbol": "BTCUSDT"}, [],
            expected_interval_ms=60_000, now_ms=100_000,
            max_staleness_ms=120_000,
        )


def test_validated_entrypoint_passes_quality_report_to_council(monkeypatch):
    import trading_engine.agents.llm_adapter as adapter
    from trading_engine.market_data import Candle

    series = [
        Candle(i * 60_000, 100, 102, 99, 101, 5, (i + 1) * 60_000 - 1)
        for i in range(30)
    ]
    captured = {}

    def fake_run(snapshot, settings=None):
        captured.update(snapshot)
        return "debate-result"

    monkeypatch.setattr(adapter, "run_model_debate", fake_run)
    result = adapter.run_validated_model_debate(
        {"symbol": "BTCUSDT", "timeframe": "1m"}, series,
        expected_interval_ms=60_000, now_ms=30 * 60_000 + 10_000,
        max_staleness_ms=20_000,
    )
    assert result == "debate-result"
    assert captured["data_quality"]["valid"] is True
    assert captured["data_quality"]["candle_count"] == 30
    assert len(captured["candles"]) == 30
    assert captured["indicators"]["calculation"] == "deterministic_ohlcv_v1"
    assert captured["indicators"]["as_of_close_time"] == series[-1].close_time
    assert "rsi" in captured["indicators"]["values"]



@pytest.mark.parametrize("bad_confidence", [True, False, float("nan"), float("inf"), -0.01, 1.01, "0.7", None])
def test_agent_rejects_invalid_confidence_values(monkeypatch, bad_confidence):
    agent = ModelDebateAgent(
        role="Bullish Analyst",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    monkeypatch.setattr(
        agent, "_ask",
        lambda *args, **kwargs: {
            "action": "BUY", "confidence": bad_confidence,
            "thesis": "trend supports a test hypothesis",
            "evidence": ["closed candles only"],
            "invalidation": "trend reverses",
        },
    )
    with pytest.raises(ValueError, match="confidence"):
        agent.propose({"symbol": "BTCUSDT"})


def test_agent_rejects_empty_or_non_string_required_text(monkeypatch):
    agent = ModelDebateAgent(
        role="Bullish Analyst",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    monkeypatch.setattr(
        agent, "_ask",
        lambda *args, **kwargs: {
            "action": "BUY", "confidence": 0.7,
            "thesis": "   ", "evidence": [],
            "invalidation": "trend reverses",
        },
    )
    with pytest.raises(ValueError, match="thesis"):
        agent.propose({"symbol": "BTCUSDT"})


@pytest.mark.parametrize(
    "base_url",
    [
        "https://user:password@provider.example/v1",
        "https://provider.example/v1?token=unsafe",
        "https://provider.example/v1#fragment",
        "https:///missing-host/v1",
        "https://provider.example/v1/",
    ],
)
def test_provider_base_url_rejects_unsafe_or_ambiguous_urls(base_url):
    with pytest.raises(ValueError, match="base URL"):
        ModelSettings(
            api_key="test-secret", base_url=base_url,
            default_model="test/free-model",
        )


def test_provider_settings_require_nonempty_key_and_model():
    with pytest.raises(ValueError, match="API key and model"):
        ModelSettings(api_key=" ", base_url="https://provider.example/v1", default_model="m")
    with pytest.raises(ValueError, match="API key and model"):
        ModelSettings(api_key="key", base_url="https://provider.example/v1", default_model=" ")


def test_builds_council_with_only_per_role_provider_credentials(monkeypatch):
    from trading_engine.agents.llm_adapter import build_model_council

    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("LLM_MAX_CALLS_PER_DEBATE", "29")
    roles = {
        "Market Analyst": "MARKET_ANALYST",
        "Bullish Analyst": "BULLISH_ANALYST",
        "Bearish Analyst": "BEARISH_ANALYST",
        "Technical Analyst": "TECHNICAL_ANALYST",
        "Quant Analyst": "QUANT_ANALYST",
        "Devil's Advocate": "DEVIL_S_ADVOCATE",
        "Risk Guardian": "RISK_GUARDIAN",
        "Chief Judge": "CHIEF_JUDGE",
    }
    for index, suffix in enumerate(roles.values()):
        monkeypatch.setenv(f"AGENT_API_KEY_{suffix}", f"key-{index}")
        monkeypatch.setenv(f"AGENT_BASE_URL_{suffix}", f"https://provider-{index}.example/v1")
        monkeypatch.setenv(f"AGENT_MODEL_{suffix}", f"provider-{index}/free-model")

    agents = build_model_council()
    assert len(agents) == 8
    assert len({agent.client.settings.base_url for agent in agents}) == 8
    assert len({agent.model for agent in agents}) == 8
    assert all(agent.client.budget is agents[0].client.budget for agent in agents)


@pytest.mark.parametrize("bad_confidence", [True, float("nan"), float("inf"), -0.1, 1.1, "0.5", None])
def test_agent_rejects_invalid_revision_confidence(monkeypatch, bad_confidence):
    from trading_engine.agents.debate import Proposal
    agent = ModelDebateAgent(
        role="Bullish Analyst",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    monkeypatch.setattr(
        agent, "_ask",
        lambda *args, **kwargs: {
            "revised_action": "WAIT",
            "confidence": bad_confidence,
            "response_to_critique": "The critique weakens the original thesis.",
            "unresolved_objections": [],
        },
    )
    proposal = Proposal("Bullish Analyst", "BUY", 0.7, "trend case", ("closed candles",), "trend breaks")
    with pytest.raises(ValueError, match="confidence"):
        agent.revise({"symbol": "BTCUSDT"}, proposal, ())


def test_risk_guardian_requires_nonempty_veto_rationale(monkeypatch):
    agent = ModelDebateAgent(
        role="Risk Guardian",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    monkeypatch.setattr(
        agent, "_ask",
        lambda *args, **kwargs: {"risk_veto": False, "rationale": " "},
    )
    with pytest.raises(ValueError, match="rationale"):
        agent.risk_veto({"symbol": "BTCUSDT"}, (), (), ())



def test_mixed_openrouter_and_gemini_free_profile(monkeypatch):
    from trading_engine.agents.llm_adapter import build_model_council

    monkeypatch.setenv("LLM_API_KEY", "openrouter-test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    role_models = {
        "MARKET_ANALYST": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "BULLISH_ANALYST": "google/gemma-4-26b-a4b-it:free",
        "BEARISH_ANALYST": "meta/muse-ember-1.1:free",
        "TECHNICAL_ANALYST": "nvidia/nemotron-3.5-lightning:free",
        "QUANT_ANALYST": "google/gemma-4-31b-it:free",
        "DEVIL_S_ADVOCATE": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        "RISK_GUARDIAN": "nvidia/nemotron-3.5-super-vl:free",
    }
    for role, model in role_models.items():
        monkeypatch.setenv(f"AGENT_MODEL_{role}", model)

    monkeypatch.setenv("AGENT_API_KEY_CHIEF_JUDGE", "gemini-test-key")
    monkeypatch.setenv(
        "AGENT_BASE_URL_CHIEF_JUDGE",
        "https://generativelanguage.googleapis.com/v1beta/openai",
    )
    monkeypatch.setenv("AGENT_MODEL_CHIEF_JUDGE", "gemini-3.8-flash")

    agents = build_model_council()
    assert len(agents) == 8
    assert agents[0].client.settings.base_url == "https://openrouter.ai/api/v1"
    assert agents[0].client.settings.api_key == "openrouter-test-key"
    chief = next(agent for agent in agents if agent.role == "Chief Judge")
    assert chief.client.settings.base_url == (
        "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    assert chief.client.settings.api_key == "gemini-test-key"
    assert chief.model == "gemini-3.8-flash"
    assert all(agent.client.budget is agents[0].client.budget for agent in agents)



def test_provider_smoke_check_calls_each_configured_agent_once(monkeypatch):
    from types import SimpleNamespace
    import trading_engine.agents.llm_adapter as adapter

    calls = []

    class FakeClient:
        def __init__(self, index, role):
            self.role = role
            self.settings = SimpleNamespace(
                base_url=f"https://provider-{index}.example/v1"
            )

        def complete(self, *, model, system, user):
            calls.append((self.role, model, system, user))
            return {"ok": True}

    agents = [
        SimpleNamespace(
            role=role,
            model=f"provider/model-{index}",
            client=FakeClient(index, role),
        )
        for index, role in enumerate(AGENT_ROLES)
    ]

    monkeypatch.setattr(adapter, "build_model_council", lambda: tuple(agents))
    result = adapter.verify_model_council()
    assert len(calls) == 8
    assert [call[0] for call in calls] == list(AGENT_ROLES)
    assert len(result) == 8
    assert all(item["ok"] is True for item in result)
    assert result[0]["provider"] == "provider-0.example"


def test_provider_smoke_check_fails_closed_on_wrong_json(monkeypatch):
    from types import SimpleNamespace
    import trading_engine.agents.llm_adapter as adapter

    class FakeClient:
        settings = SimpleNamespace(base_url="https://provider.example/v1")

        def complete(self, **kwargs):
            return {"ok": "true"}

    agent = SimpleNamespace(
        role="Market Analyst", model="provider/model", client=FakeClient()
    )
    monkeypatch.setattr(adapter, "build_model_council", lambda: (agent,))
    with pytest.raises(RuntimeError, match="connectivity test failed"):
        adapter.verify_model_council()



def test_proposal_evidence_must_match_exact_snapshot_field_and_value(monkeypatch):
    agent = ModelDebateAgent(
        role="Market Analyst",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    snapshot = {"indicators": {"values": {"rsi": 54.2}}}
    monkeypatch.setattr(
        agent, "_ask",
        lambda *args, **kwargs: {
            "action": "WAIT", "confidence": 0.6, "thesis": "Momentum is mixed.",
            "evidence": [{
                "field": "indicators.values.rsi", "value": 54.2,
                "reasoning": "RSI is not at an extreme.",
            }],
            "invalidation": "RSI moves above 70 with confirming trend.",
        },
    )
    proposal = agent.propose(snapshot)
    assert proposal.evidence == (
        'indicators.values.rsi=54.2 — RSI is not at an extreme.',
    )


@pytest.mark.parametrize(
    "evidence",
    [
        [{"field": "indicators.values.rsi", "value": 99.0, "reasoning": "invented"}],
        [{"field": "indicators.values.missing", "value": 54.2, "reasoning": "missing"}],
        [{"field": "indicators.values.rsi", "value": "54.2", "reasoning": "wrong type"}],
        ["RSI is strong"],
        [],
    ],
)
def test_proposal_rejects_unverifiable_evidence(monkeypatch, evidence):
    agent = ModelDebateAgent(
        role="Market Analyst",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    monkeypatch.setattr(
        agent, "_ask",
        lambda *args, **kwargs: {
            "action": "WAIT", "confidence": 0.6, "thesis": "A cautious thesis.",
            "evidence": evidence, "invalidation": "New evidence changes the view.",
        },
    )
    with pytest.raises(ValueError, match="evidence|cited"):
        agent.propose({"indicators": {"values": {"rsi": 54.2}}})


def test_critique_evidence_must_match_market_snapshot(monkeypatch):
    agent = ModelDebateAgent(
        role="Devil's Advocate",
        client=OpenAICompatibleClient(settings()),
        model="test/free-model",
    )
    monkeypatch.setattr(
        agent, "_ask",
        lambda *args, **kwargs: {
            "critiques": [{
                "target": "Bullish Analyst",
                "objection": "The cited momentum does not prove a breakout.",
                "evidence": [{
                    "field": "indicators.values.rsi", "value": 54.2,
                    "reasoning": "RSI alone does not establish a breakout.",
                }],
                "severity": "medium", "requires_revision": True,
            }],
        },
    )
    result = agent.critique(
        {"indicators": {"values": {"rsi": 54.2}}}, (),
    )
    assert len(result) == 1
    assert "indicators.values.rsi=54.2" in result[0].evidence[0]
