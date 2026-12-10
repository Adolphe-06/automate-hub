import pytest

from trading_engine.market_data import Candle
from trading_engine.indicators import build_market_features


def sample_candles(count=40):
    return [
        Candle(
            open_time=i * 60_000,
            open=100 + i,
            high=102 + i,
            low=99 + i,
            close=101 + i,
            volume=10 + i,
            close_time=(i + 1) * 60_000 - 1,
        )
        for i in range(count)
    ]


def test_features_are_deterministic_and_include_source_window():
    candles = sample_candles()
    first = build_market_features(candles, now_ms=41 * 60_000)
    second = build_market_features(candles, now_ms=41 * 60_000)
    assert first == second
    assert first["calculation"] == "deterministic_ohlcv_v1"
    assert first["source_window"]["candle_count"] == 40
    assert first["as_of_close_time"] == candles[-1].close_time
    assert first["values"]["ema_fast"] > first["values"]["ema_slow"]
    assert first["values"]["rsi"] == pytest.approx(100.0)


def test_features_reject_a_candle_that_is_not_closed():
    candles = sample_candles()
    with pytest.raises(ValueError, match="closed"):
        build_market_features(candles, now_ms=candles[-1].close_time)


def test_features_reject_out_of_order_candles():
    candles = sample_candles()
    candles[10], candles[11] = candles[11], candles[10]
    with pytest.raises(ValueError, match="chronological"):
        build_market_features(candles, now_ms=41 * 60_000)


def test_features_require_sufficient_history():
    with pytest.raises(ValueError, match="at least"):
        build_market_features(sample_candles(20), now_ms=21 * 60_000)


def test_features_reject_invalid_periods():
    with pytest.raises(ValueError, match="positive integers"):
        build_market_features(sample_candles(), now_ms=41 * 60_000, rsi_period=True)


def test_zero_reference_volume_is_reported_as_unavailable_ratio():
    source = sample_candles()
    candles = [
        Candle(c.open_time, c.open, c.high, c.low, c.close,
               0 if i < len(source) - 1 else 10, c.close_time)
        for i, c in enumerate(source)
    ]
    result = build_market_features(candles, now_ms=41 * 60_000)
    assert result["values"]["volume_ratio_vs_previous_period"] is None
