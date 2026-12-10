"""One bounded market-data -> quality gate -> eight-agent debate -> audit cycle.

This research entrypoint is intentionally read-only. It never submits exchange
orders and it refuses to contact model providers when candle validation fails.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
from typing import Mapping
from urllib.parse import urlsplit

from trading_engine.agents.llm_adapter import ModelSettings, build_model_council
from trading_engine.agents.orchestrator import DebateTranscript, run_debate
from trading_engine.audit_store import DebateAuditStore
from trading_engine.indicators import build_market_features
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient
from trading_engine.market_quality import DataQualityReport, validate_candle_series
from trading_engine.risk import RiskLimits


@dataclass(frozen=True)
class ResearchCycleResult:
    audit_run_id: int
    symbol: str
    interval: str
    candle_count: int
    latest_close_time: int
    action: str
    debate_approved: bool
    execution_enabled: bool
    data_quality: DataQualityReport


def run_research_cycle(
    *,
    client: BinanceSpotDemoClient,
    audit_store: DebateAuditStore,
    symbol: str,
    interval: str,
    start_time: int,
    end_time: int,
    expected_interval_ms: int,
    now_ms: int,
    max_staleness_ms: int,
    min_candles: int = 30,
    max_candles: int = 500,
    market_context: Mapping[str, object] | None = None,
    settings: ModelSettings | None = None,
    risk_context: Mapping[str, object] | None = None,
    risk_limits: RiskLimits | None = None,
) -> ResearchCycleResult:
    """Fetch a bounded historical window and run exactly one eight-agent debate.

    The same validated snapshot is supplied to every agent. Provider/model
    identity is recorded, but credentials are never copied into the journal.
    A complete debate can consume up to the shared configured call budget.
    """
    if not symbol.strip():
        raise ValueError("symbol is required.")
    if not interval.strip():
        raise ValueError("interval is required.")
    if not 1 <= max_candles <= 5000:
        raise ValueError("max_candles must be between 1 and 5000.")

    candles = client.historical_klines(
        symbol=symbol,
        interval=interval,
        start_time=start_time,
        end_time=end_time,
        max_candles=max_candles,
    )
    quality = validate_candle_series(
        candles,
        expected_interval_ms=expected_interval_ms,
        now_ms=now_ms,
        max_staleness_ms=max_staleness_ms,
        min_candles=min_candles,
    )
    if not quality.valid:
        raise RuntimeError(
            "Research cycle stopped before any model call: "
            + "; ".join(quality.issues)
        )

    serialized_candles = [
        asdict(candle) if is_dataclass(candle) else dict(candle)
        for candle in candles
    ]
    snapshot: dict[str, object] = dict(market_context or {})
    snapshot.update(
        {
            "symbol": symbol.upper(),
            "interval": interval,
            "candles": serialized_candles,
            "indicators": build_market_features(candles, now_ms=now_ms),
            "data_quality": {
                "valid": quality.valid,
                "candle_count": quality.candle_count,
                "latest_close_time": quality.latest_close_time,
                "issues": list(quality.issues),
            },
        }
    )

    # Build once so the exact role/provider/model configuration used by the
    # debate can also be recorded in the audit journal.
    agents = build_model_council(settings)
    transcript: DebateTranscript = run_debate(
        agents=agents,
        market_snapshot=snapshot,
        risk_context=risk_context,
        risk_limits=risk_limits,
    )
    agent_metadata: dict[str, dict[str, str]] = {}
    for agent in agents:
        client_settings = getattr(getattr(agent, "client", None), "settings", None)
        base_url = getattr(client_settings, "base_url", "")
        host = urlsplit(base_url).hostname or "unknown"
        agent_metadata[agent.role] = {
            "provider": host,
            "model": str(getattr(agent, "model", "unknown")),
        }

    run_id = audit_store.save_transcript(
        transcript,
        snapshot,
        agent_metadata=agent_metadata,
    )
    return ResearchCycleResult(
        audit_run_id=run_id,
        symbol=symbol.upper(),
        interval=interval,
        candle_count=len(candles),
        latest_close_time=quality.latest_close_time or 0,
        action=transcript.verdict.action,
        debate_approved=transcript.verdict.approved,
        # No execution path exists in this Demo research milestone.
        execution_enabled=False,
        data_quality=quality,
    )
