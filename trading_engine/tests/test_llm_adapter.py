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
