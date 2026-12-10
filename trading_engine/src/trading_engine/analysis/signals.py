"""Explainable market-state classification; it never places orders."""
from dataclasses import dataclass
from typing import Literal

from trading_engine.analysis.indicators import sma


Trend = Literal["bullish", "bearish", "neutral"]


@dataclass(frozen=True)
class MarketSignal:
    trend: Trend
    fast_average: float
    slow_average: float
    explanation: str


def classify_trend(closes: list[float], fast_period: int = 10, slow_period: int = 30) -> MarketSignal:
    if fast_period <= 0 or slow_period <= fast_period:
        raise ValueError("Require 0 < fast_period < slow_period.")
    fast = sma(closes, fast_period)
    slow = sma(closes, slow_period)
    if fast > slow:
        return MarketSignal("bullish", fast, slow, "Fast SMA is above slow SMA.")
    if fast < slow:
        return MarketSignal("bearish", fast, slow, "Fast SMA is below slow SMA.")
    return MarketSignal("neutral", fast, slow, "Fast SMA equals slow SMA.")
