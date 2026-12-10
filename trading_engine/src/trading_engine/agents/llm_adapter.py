"""Provider-neutral adapter for OpenAI-compatible chat-completions APIs.

No provider is contacted until an agent method is called. Secrets are read only
from the process environment and are never included in errors or transcripts.
"""
from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from typing import Mapping, Sequence

import requests

from trading_engine.agents.debate import (
    AGENT_ROLES, Critique, Proposal, Revision, TribunalVote,
)

ROLE_PROMPTS = {
    "Market Analyst": "Assess market regime, volatility, liquidity and context. Avoid directional bias.",
    "Bullish Analyst": "Build the strongest evidence-based BUY case. State what would falsify it.",
    "Bearish Analyst": "Build the strongest case against BUY and for WAIT or CLOSE when justified.",
    "Technical Analyst": "Assess price structure, trend, support/resistance and supplied indicators only.",
    "Quant Analyst": "Focus on sample size, statistical uncertainty, costs and out-of-sample evidence.",
    "Devil's Advocate": "Actively attack assumptions, confirmation bias and alternative explanations.",
    "Risk Guardian": "Prioritize capital preservation, exposure, drawdown, liquidity and operational risks.",
    "Chief Judge": "Evaluate arguments impartially. Preserve dissent and prefer WAIT when evidence is insufficient.",
}


def _slug(role: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", role.upper()).strip("_")


@dataclass(frozen=True)
class ModelSettings:
    api_key: str
    base_url: str
    default_model: str
    timeout_seconds: float = 25.0
    max_tokens: int = 900
    max_calls_per_debate: int = 29

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        local_http = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        if parsed.scheme != "https" and not local_http:
            raise ValueError("Provider URL must use HTTPS (HTTP is allowed only for localhost).")
        try:
            parsed.port
        except ValueError:
            raise ValueError("Provider base URL is invalid.") from None
        if (
            not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or parsed.path.endswith("/")
        ):
            raise ValueError("Provider base URL is invalid.")
        if not self.api_key.strip() or not self.default_model.strip():
            raise ValueError("Provider API key and model ID must be configured.")
        if self.timeout_seconds <= 0 or self.max_tokens <= 0 or self.max_calls_per_debate <= 0:
            raise ValueError("Timeout, token limit and call budget must be positive.")

    @classmethod
    def from_env(cls) -> "ModelSettings":
        key = os.getenv("LLM_API_KEY", "").strip()
        base = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1").strip().rstrip("/")
        model = os.getenv("LLM_MODEL", "").strip()
        if not key:
            raise RuntimeError("LLM_API_KEY is not configured; no model request was sent.")
        if not model:
            raise RuntimeError("LLM_MODEL is not configured; choose a currently available model.")
        return cls(
            api_key=key,
            base_url=base,
            default_model=model,
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "25")),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", "900")),
            max_calls_per_debate=int(os.getenv("LLM_MAX_CALLS_PER_DEBATE", "29")),
        )

    def for_role(self, role: str) -> "ModelSettings":
        """Resolve role-specific provider credentials, endpoint and model safely."""
        suffix = _slug(role)
        return ModelSettings(
            api_key=os.getenv(f"AGENT_API_KEY_{suffix}", self.api_key).strip(),
            base_url=os.getenv(f"AGENT_BASE_URL_{suffix}", self.base_url).strip().rstrip("/"),
            default_model=os.getenv(f"AGENT_MODEL_{suffix}", self.default_model).strip(),
            timeout_seconds=self.timeout_seconds,
            max_tokens=self.max_tokens,
            max_calls_per_debate=self.max_calls_per_debate,
        )


class CallBudget:
    """One shared request-attempt budget for the entire eight-agent debate."""

    def __init__(self, maximum: int):
        if maximum <= 0:
            raise ValueError("Call budget must be positive.")
        self.maximum = maximum
        self.calls_made = 0

    def consume(self) -> None:
        if self.calls_made >= self.maximum:
            raise RuntimeError("Model call budget exhausted; debate stopped without a verdict.")
        # Failed requests count too: a provider may charge or quota the attempt.
        self.calls_made += 1


class OpenAICompatibleClient:
    """Minimal chat-completions client shared by compatible providers."""

    def __init__(self, settings: ModelSettings, budget: CallBudget | None = None):
        self.settings = settings
        self.budget = budget or CallBudget(settings.max_calls_per_debate)

    @property
    def calls_made(self) -> int:
        return self.budget.calls_made

    def complete(self, *, model: str, system: str, user: str) -> Mapping[str, object]:
        if not model:
            raise ValueError("A model ID is required.")
        self.budget.consume()
        url = f"{self.settings.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "temperature": 0.2,
            "max_tokens": self.settings.max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            response = requests.post(
                url, headers=headers, json=payload,
                timeout=self.settings.timeout_seconds,
            )
            response.raise_for_status()
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("The model returned empty content.")
            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                raise ValueError("The model response must be one JSON object.")
            return parsed
        except requests.RequestException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            suffix = f" (HTTP {status})" if status else ""
            raise RuntimeError(f"Model provider request failed{suffix}.") from None
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("The model returned invalid JSON or an unsupported response shape.") from None


class ModelDebateAgent:
    """One role backed by one configurable model on a compatible provider."""

    def __init__(self, *, role: str, client: OpenAICompatibleClient, model: str):
        if role not in AGENT_ROLES:
            raise ValueError(f"Unknown council role: {role}")
        if not model.strip():
            raise ValueError(f"No model configured for {role}.")
        self.role = role
        self.client = client
        self.model = model.strip()

    def _ask(self, task: str, snapshot: Mapping[str, object], context: object) -> Mapping[str, object]:
        system = (
            f"You are the {self.role} in an adversarial Binance Spot research council. "
            f"{ROLE_PROMPTS[self.role]} "
            "Use only supplied market data. Never claim certainty or promise profit. "
            "Do not invent prices, indicators or news. When citing an indicator, name its exact "
            "field and supplied value; separate measured facts from interpretation. Do not "
            "recalculate or silently alter supplied indicator values. Return exactly one valid JSON object, "
            "without markdown or surrounding commentary. Use BUY, CLOSE or WAIT for actions."
        )
        user = json.dumps(
            {"task": task, "market_snapshot": snapshot, "context": context},
            ensure_ascii=False, sort_keys=True, default=str,
        )
        result = self.client.complete(model=self.model, system=system, user=user)
        return result

    @staticmethod
    def _action(value: object) -> str:
        if value not in ("BUY", "CLOSE", "WAIT"):
            raise ValueError("Model returned an invalid action.")
        return value

    @staticmethod
    def _confidence(value: object) -> float:
        # JSON booleans are Python ints; reject them explicitly. NaN and
        # infinities are not meaningful confidence values either.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Model confidence must be a finite JSON number between 0 and 1.")
        confidence = float(value)
        if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
            raise ValueError("Model confidence must be a finite JSON number between 0 and 1.")
        return confidence

    @staticmethod
    def _required_text(value: object, field: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Model field {field} must be a non-empty string.")
        return value.strip()

    @staticmethod
    def _strings(value: object, field: str) -> tuple[str, ...]:
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise ValueError(f"Model field {field} must be a list of strings.")
        return tuple(item.strip() for item in value if item.strip())

    @classmethod
    def _evidence(cls, value: object, snapshot: Mapping[str, object], field: str) -> tuple[str, ...]:
        """Require every evidence item to quote an exact value in the supplied snapshot."""
        if not isinstance(value, list) or not value:
            raise ValueError(f"Model field {field} must contain at least one evidence reference.")
        if len(value) > 12:
            raise ValueError(f"Model field {field} contains too many evidence references.")
        verified: list[str] = []
        for item in value:
            if not isinstance(item, dict):
                raise ValueError(f"Each {field} item must contain field, value and reasoning.")
            path = cls._required_text(item.get("field"), f"{field}.field")
            reasoning = cls._required_text(item.get("reasoning"), f"{field}.reasoning")
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\\.[A-Za-z_][A-Za-z0-9_]*)*", path):
                raise ValueError(f"Model evidence path is invalid: {path}.")
            actual: object = snapshot
            for part in path.split("."):
                if not isinstance(actual, Mapping) or part not in actual:
                    raise ValueError(f"Model cited a field absent from market snapshot: {path}.")
                actual = actual[part]
            cited = item.get("value")
            if type(cited) is not type(actual) and not (
                isinstance(cited, (int, float)) and not isinstance(cited, bool)
                and isinstance(actual, (int, float)) and not isinstance(actual, bool)
            ):
                raise ValueError(f"Model cited a value with the wrong type for {path}.")
            if cited != actual:
                raise ValueError(f"Model cited a value that does not match market snapshot: {path}.")
            rendered = json.dumps(actual, ensure_ascii=False, sort_keys=True, allow_nan=False)
            verified.append(f"{path}={rendered} — {reasoning}")
        return tuple(verified)

    def propose(self, market_snapshot: Mapping[str, object]) -> Proposal:
        data = self._ask(
            "Submit an independent proposal with action, confidence (0..1), thesis, "
            "evidence (non-empty list of objects: field, value, reasoning), and invalidation. "
            "Each field must be a dotted path into market_snapshot and value must exactly "
            "match the supplied value. Never invent a field or value.",
            market_snapshot, {},
        )
        return Proposal(
            self.role, self._action(data.get("action")),
            self._confidence(data.get("confidence")), self._required_text(data.get("thesis"), "thesis"),
            self._evidence(data.get("evidence"), market_snapshot, "evidence"),
            self._required_text(data.get("invalidation"), "invalidation"),
        )

    def critique(self, market_snapshot: Mapping[str, object], proposals: Sequence[Proposal]) -> Sequence[Critique]:
        data = self._ask(
            "Cross-examine the other agents. Return critiques: a list of objects with "
            "target, objection, evidence (non-empty list of objects: field, value, reasoning), "
            "severity (low/medium/high/critical), requires_revision (boolean). Each evidence "
            "field must be a dotted path into market_snapshot and its value must match exactly. "
            "Do not target yourself or invent evidence.",
            market_snapshot, [p.__dict__ for p in proposals],
        )
        items = data.get("critiques")
        if not isinstance(items, list):
            raise ValueError("Model field critiques must be a list.")
        result = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Each critique must be an object.")
            severity = item.get("severity")
            if severity not in ("low", "medium", "high", "critical"):
                raise ValueError("Model returned an invalid critique severity.")
            target = item.get("target")
            if target not in AGENT_ROLES or target == self.role:
                raise ValueError("Model returned an invalid critique target.")
            requires = item.get("requires_revision", True)
            if not isinstance(requires, bool):
                raise ValueError("requires_revision must be boolean.")
            result.append(Critique(
                self.role, target, self._required_text(item.get("objection"), "objection"),
                self._evidence(item.get("evidence"), market_snapshot, "critique evidence"),
                severity, requires,
            ))
        return tuple(result)

    def revise(self, market_snapshot: Mapping[str, object], proposal: Proposal,
               critiques: Sequence[Critique]) -> Revision:
        data = self._ask(
            "Respond to every critique aimed at you. Return revised_action, confidence, "
            "response_to_critique, and unresolved_objections (list). Do not hide unresolved issues.",
            market_snapshot,
            {"proposal": proposal.__dict__, "critiques": [c.__dict__ for c in critiques]},
        )
        return Revision(
            self.role, proposal.action, self._action(data.get("revised_action")),
            self._confidence(data.get("confidence")),
            self._required_text(data.get("response_to_critique"), "response_to_critique"),
            self._strings(data.get("unresolved_objections"), "unresolved_objections"),
        )

    def vote(self, market_snapshot: Mapping[str, object], proposals: Sequence[Proposal],
             critiques: Sequence[Critique], revisions: Sequence[Revision]) -> TribunalVote:
        data = self._ask(
            "As a tribunal judge, independently vote. Return action, rationale, "
            "unresolved_critical_risks (list). A majority is not proof of profitability.",
            market_snapshot,
            {
                "proposals": [p.__dict__ for p in proposals],
                "critiques": [c.__dict__ for c in critiques],
                "revisions": [r.__dict__ for r in revisions],
            },
        )
        return TribunalVote(
            self.role, self._action(data.get("action")),
            self._required_text(data.get("rationale"), "rationale"),
            self._strings(data.get("unresolved_critical_risks"), "unresolved_critical_risks"),
        )

    def risk_veto(self, market_snapshot: Mapping[str, object], proposals: Sequence[Proposal],
                  critiques: Sequence[Critique], revisions: Sequence[Revision]) -> bool:
        data = self._ask(
            "As Risk Guardian, decide whether risk requires an unconditional veto. "
            "Return risk_veto (boolean) and rationale. Veto if data is insufficient or risk is unclear.",
            market_snapshot,
            {
                "proposals": [p.__dict__ for p in proposals],
                "critiques": [c.__dict__ for c in critiques],
                "revisions": [r.__dict__ for r in revisions],
            },
        )
        value = data.get("risk_veto")
        if not isinstance(value, bool):
            raise ValueError("Risk Guardian must return a boolean risk_veto.")
        self._required_text(data.get("rationale"), "risk veto rationale")
        return value


def build_model_council(settings: ModelSettings | None = None) -> tuple[ModelDebateAgent, ...]:
    """Build eight role agents, supporting either shared or fully per-role credentials."""
    agents = []
    # One shared budget is essential: eight separate clients must not multiply
    # the allowed per-debate calls by eight.
    if settings is not None:
        budget = CallBudget(settings.max_calls_per_debate)
        role_settings_list = [settings.for_role(role) for role in AGENT_ROLES]
    else:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "25"))
        max_tokens = int(os.getenv("LLM_MAX_TOKENS", "900"))
        max_calls = int(os.getenv("LLM_MAX_CALLS_PER_DEBATE", "29"))
        budget = CallBudget(max_calls)
        shared_key = os.getenv("LLM_API_KEY", "").strip()
        shared_base = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1").strip().rstrip("/")
        shared_model = os.getenv("LLM_MODEL", "").strip()
        role_settings_list = []
        for role in AGENT_ROLES:
            suffix = _slug(role)
            key = os.getenv(f"AGENT_API_KEY_{suffix}", shared_key).strip()
            base = os.getenv(f"AGENT_BASE_URL_{suffix}", shared_base).strip().rstrip("/")
            model = os.getenv(f"AGENT_MODEL_{suffix}", shared_model).strip()
            if not key or not model:
                raise RuntimeError(
                    f"Configure LLM_API_KEY/LLM_MODEL or AGENT_API_KEY_{suffix}/AGENT_MODEL_{suffix}."
                )
            role_settings_list.append(ModelSettings(
                api_key=key, base_url=base, default_model=model,
                timeout_seconds=timeout, max_tokens=max_tokens,
                max_calls_per_debate=max_calls,
            ))
    for role, role_settings in zip(AGENT_ROLES, role_settings_list, strict=True):
        agents.append(ModelDebateAgent(
            role=role,
            client=OpenAICompatibleClient(role_settings, budget=budget),
            model=role_settings.default_model,
        ))
    return tuple(agents)


def run_model_debate(
    market_snapshot: Mapping[str, object],
    settings: ModelSettings | None = None,
):
    """Build the configured eight-model council and run the existing debate engine.

    Import is local to keep the provider adapter independent of orchestrator imports.
    Provider/configuration failures abort the run; no fallback BUY is possible.
    """
    from trading_engine.agents.orchestrator import run_debate

    return run_debate(
        agents=build_model_council(settings),
        market_snapshot=market_snapshot,
    )


def run_validated_model_debate(
    market_context: Mapping[str, object],
    candles: Sequence[object],
    *,
    expected_interval_ms: int,
    now_ms: int,
    max_staleness_ms: int,
    min_candles: int = 30,
    settings: ModelSettings | None = None,
):
    """Run the council only after deterministic OHLCV integrity checks pass."""
    from dataclasses import asdict, is_dataclass
    from trading_engine.market_quality import validate_candle_series
    from trading_engine.indicators import build_market_features

    report = validate_candle_series(
        candles, expected_interval_ms=expected_interval_ms,
        now_ms=now_ms, max_staleness_ms=max_staleness_ms,
        min_candles=min_candles,
    )
    if not report.valid:
        details = "; ".join(report.issues)
        raise RuntimeError(f"Market data quality gate rejected this debate: {details}")
    serialized = [
        asdict(candle) if is_dataclass(candle) else dict(candle)
        for candle in candles
    ]
    snapshot = dict(market_context)
    snapshot["candles"] = serialized
    snapshot["indicators"] = build_market_features(candles, now_ms=now_ms)
    snapshot["data_quality"] = {
        "valid": report.valid,
        "candle_count": report.candle_count,
        "latest_close_time": report.latest_close_time,
        "issues": list(report.issues),
    }
    return run_model_debate(snapshot, settings)



def verify_model_council():
    """Make one tiny JSON-only request per configured role to verify all providers.

    This connectivity check sends no market data and never touches Binance.
    It consumes eight model requests, so run it once after configuration rather
    than repeatedly; the shared budget is discarded when this function returns.
    """
    from dataclasses import asdict, dataclass

    @dataclass(frozen=True)
    class Check:
        role: str
        provider: str
        model: str
        ok: bool

    agents = build_model_council()
    results = []
    for agent in agents:
        response = agent.client.complete(
            model=agent.model,
            system=(
                "This is an API connectivity test, not a market analysis. "
                "Return exactly one JSON object with the boolean field "
                '"ok" set to true. Do not include markdown.'
            ),
            user='{"task":"connectivity_test","market_data":null}',
        )
        if response.get("ok") is not True:
            raise RuntimeError(
                f"Provider connectivity test failed for {agent.role} ({agent.model})."
            )
        host = urlsplit(agent.client.settings.base_url).hostname or "unknown"
        results.append(Check(agent.role, host, agent.model, True))
    return tuple(asdict(result) for result in results)
