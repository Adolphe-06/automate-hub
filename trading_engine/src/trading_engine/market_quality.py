"""Deterministic quality checks for chronological OHLCV candle series."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from trading_engine.market_data import Candle


@dataclass(frozen=True)
class DataQualityReport:
    valid: bool
    candle_count: int
    issues: tuple[str, ...]
    latest_close_time: int | None


def validate_candle_series(
    candles: Sequence[Candle],
    *,
    expected_interval_ms: int,
    now_ms: int,
    max_staleness_ms: int,
    min_candles: int = 30,
) -> DataQualityReport:
    """Reject insufficient, unordered, duplicated, gapped, forming or stale data.

    All timestamps are Unix milliseconds. Callers must choose an interval and
    staleness allowance appropriate to the strategy timeframe.
    """
    issues: list[str] = []
    if expected_interval_ms <= 0 or max_staleness_ms <= 0 or min_candles <= 0:
        raise ValueError("Interval, staleness allowance and minimum candle count must be positive.")
    if not candles:
        return DataQualityReport(False, 0, ("No market candles were supplied.",), None)
    if len(candles) < min_candles:
        issues.append(f"Insufficient history: {len(candles)} candles; need {min_candles}.")

    previous: Candle | None = None
    seen: set[int] = set()
    for candle in candles:
        if candle.open_time in seen:
            issues.append(f"Duplicate candle at {candle.open_time}.")
        seen.add(candle.open_time)
        if previous is not None:
            delta = candle.open_time - previous.open_time
            if delta <= 0:
                issues.append("Candles are not in strictly increasing chronological order.")
            elif delta != expected_interval_ms:
                issues.append(
                    f"Candle gap or interval mismatch: expected {expected_interval_ms} ms, got {delta} ms."
                )
        previous = candle

    latest = candles[-1]
    if latest.close_time >= now_ms:
        issues.append("The latest candle is not closed yet.")
    age = now_ms - latest.close_time
    if age > max_staleness_ms:
        issues.append(f"Latest candle is stale by {age} ms.")
    return DataQualityReport(
        valid=not issues,
        candle_count=len(candles),
        issues=tuple(dict.fromkeys(issues)),
        latest_close_time=latest.close_time,
    )
