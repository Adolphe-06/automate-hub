"""Deterministic indicators derived only from validated, closed OHLCV candles."""
from __future__ import annotations

import math
from typing import Sequence

from trading_engine.market_data import Candle


def _ema(values: Sequence[float], period: int) -> float:
    if period < 1 or len(values) < period:
        raise ValueError("Not enough values for EMA.")
    alpha = 2.0 / (period + 1.0)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def _rsi(closes: Sequence[float], period: int) -> float:
    """Wilder RSI, seeded with the first period's simple average gains/losses."""
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    if len(changes) < period:
        raise ValueError("Not enough values for RSI.")
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    average_gain = sum(gains[:period]) / period
    average_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:], strict=True):
        average_gain = ((average_gain * (period - 1)) + gain) / period
        average_loss = ((average_loss * (period - 1)) + loss) / period
    if average_loss == 0:
        return 100.0 if average_gain > 0 else 50.0
    relative_strength = average_gain / average_loss
    return 100.0 - (100.0 / (1.0 + relative_strength))


def _atr(candles: Sequence[Candle], period: int) -> float:
    ranges = []
    for previous, current in zip(candles[:-1], candles[1:]):
        ranges.append(max(
            current.high - current.low,
            abs(current.high - previous.close),
            abs(current.low - previous.close),
        ))
    if len(ranges) < period:
        raise ValueError("Not enough values for ATR.")
    return sum(ranges[-period:]) / period


def build_market_features(
    candles: Sequence[Candle],
    *,
    now_ms: int,
    ema_fast_period: int = 9,
    ema_slow_period: int = 21,
    rsi_period: int = 14,
    atr_period: int = 14,
    volume_period: int = 20,
) -> dict[str, object]:
    """Return reproducible features and their source window; never predicts a signal."""
    periods = (ema_fast_period, ema_slow_period, rsi_period, atr_period, volume_period)
    if any(isinstance(p, bool) or not isinstance(p, int) or p < 1 for p in periods):
        raise ValueError("Indicator periods must be positive integers.")
    if ema_fast_period >= ema_slow_period:
        raise ValueError("ema_fast_period must be smaller than ema_slow_period.")
    if isinstance(now_ms, bool) or not isinstance(now_ms, int) or now_ms < 0:
        raise ValueError("now_ms must be a non-negative integer.")
    if not candles:
        raise ValueError("At least one closed candle is required.")
    if any(not isinstance(candle, Candle) for candle in candles):
        raise TypeError("Features require parsed Candle objects.")
    for candle in candles:
        prices = (candle.open, candle.high, candle.low, candle.close, candle.volume)
        if not all(math.isfinite(value) for value in prices):
            raise ValueError("Candle prices and volume must be finite.")
        if min(candle.open, candle.high, candle.low, candle.close) <= 0:
            raise ValueError("Candle prices must be positive.")
        if candle.volume < 0 or candle.high < candle.low:
            raise ValueError("Candle range or volume is invalid.")
        if candle.high < max(candle.open, candle.close) or candle.low > min(candle.open, candle.close):
            raise ValueError("Candle OHLC values are inconsistent.")
        if candle.open_time < 0 or candle.close_time <= candle.open_time:
            raise ValueError("Candle timestamps are invalid.")
        if candle.close_time >= now_ms:
            raise ValueError("Features may use only fully closed candles.")
    if any(
        left.open_time >= right.open_time or left.close_time >= right.close_time
        for left, right in zip(candles[:-1], candles[1:])
    ):
        raise ValueError("Candles must be strictly chronological.")

    closes = [c.close for c in candles]
    volumes = [c.volume for c in candles]
    required = max(ema_slow_period, rsi_period + 1, atr_period + 1, volume_period + 1, 6)
    if len(candles) < required:
        raise ValueError(f"Need at least {required} closed candles for these features.")

    fast = _ema(closes, ema_fast_period)
    slow = _ema(closes, ema_slow_period)
    last_close = closes[-1]
    atr = _atr(candles, atr_period)
    prior_volume_mean = sum(volumes[-(volume_period + 1):-1]) / volume_period
    volume_ratio = volumes[-1] / prior_volume_mean if prior_volume_mean > 0 else None
    return {
        "calculation": "deterministic_ohlcv_v1",
        "as_of_close_time": candles[-1].close_time,
        "source_window": {
            "first_open_time": candles[0].open_time,
            "last_open_time": candles[-1].open_time,
            "candle_count": len(candles),
        },
        "values": {
            "ema_fast": fast,
            "ema_slow": slow,
            "ema_spread_percent": ((fast / slow) - 1.0) * 100.0,
            "rsi": _rsi(closes, rsi_period),
            "atr": atr,
            "atr_percent": (atr / last_close) * 100.0,
            "volume_latest": volumes[-1],
            "volume_mean_previous_period": prior_volume_mean,
            "volume_ratio_vs_previous_period": volume_ratio,
            "return_1_candle_percent": ((closes[-1] / closes[-2]) - 1.0) * 100.0,
            "return_5_candles_percent": ((closes[-1] / closes[-6]) - 1.0) * 100.0,
        },
        "interpretation_policy": (
            "Values are descriptive measurements, not buy/sell instructions or "
            "probabilities. Agents must cite these exact supplied values."
        ),
    }
