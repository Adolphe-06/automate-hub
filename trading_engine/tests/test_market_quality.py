import pytest

from trading_engine.market_data import Candle
from trading_engine.market_quality import validate_candle_series


def candles(count=30, interval=60_000):
    return [
        Candle(
            open_time=i * interval,
            open=100, high=102, low=99, close=101, volume=5,
            close_time=(i + 1) * interval - 1,
        )
        for i in range(count)
    ]


def test_accepts_sufficient_fresh_closed_contiguous_history():
    result = validate_candle_series(
        candles(), expected_interval_ms=60_000,
        now_ms=30 * 60_000 + 10_000, max_staleness_ms=20_000,
    )
    assert result.valid is True
    assert result.candle_count == 30
    assert result.issues == ()


def test_rejects_insufficient_history():
    result = validate_candle_series(
        candles(10), expected_interval_ms=60_000,
        now_ms=11 * 60_000, max_staleness_ms=20_000, min_candles=30,
    )
    assert result.valid is False
    assert any("Insufficient history" in issue for issue in result.issues)


def test_rejects_gap_and_duplicate_or_reordered_candles():
    series = candles()
    series[10] = Candle(
        open_time=series[9].open_time,
        open=100, high=102, low=99, close=101, volume=5,
        close_time=series[9].close_time,
    )
    result = validate_candle_series(
        series, expected_interval_ms=60_000,
        now_ms=31 * 60_000, max_staleness_ms=120_000,
    )
    assert result.valid is False
    assert any("Duplicate" in issue for issue in result.issues)
    assert any("chronological" in issue for issue in result.issues)


def test_rejects_forming_last_candle():
    series = candles()
    series[-1] = Candle(
        open_time=series[-1].open_time, open=100, high=102, low=99,
        close=101, volume=5, close_time=2_000_000,
    )
    result = validate_candle_series(
        series, expected_interval_ms=60_000,
        now_ms=2_000_000, max_staleness_ms=120_000,
    )
    assert result.valid is False
    assert any("not closed" in issue for issue in result.issues)


def test_rejects_stale_last_candle():
    result = validate_candle_series(
        candles(), expected_interval_ms=60_000,
        now_ms=40 * 60_000, max_staleness_ms=120_000,
    )
    assert result.valid is False
    assert any("stale" in issue for issue in result.issues)


def test_requires_positive_validation_parameters():
    with pytest.raises(ValueError):
        validate_candle_series(
            candles(), expected_interval_ms=0,
            now_ms=1_900_000, max_staleness_ms=10_000,
        )
