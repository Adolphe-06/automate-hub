import pytest

from trading_engine.analysis.indicators import rsi, sma
from trading_engine.analysis.signals import classify_trend


def test_sma_uses_latest_window():
    assert sma([1, 2, 3, 4], 2) == 3.5


def test_sma_requires_enough_values():
    with pytest.raises(ValueError):
        sma([1], 2)


def test_rsi_all_gains_and_flat_series():
    assert rsi([1, 2, 3, 4], 3) == 100
    assert rsi([2, 2, 2, 2], 3) == 50


def test_trend_classification_is_explainable():
    result = classify_trend(list(range(1, 41)), fast_period=5, slow_period=20)
    assert result.trend == "bullish"
    assert "Fast SMA" in result.explanation


def test_trend_periods_must_be_ordered():
    with pytest.raises(ValueError):
        classify_trend(list(range(40)), fast_period=20, slow_period=10)
