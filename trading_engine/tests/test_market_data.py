import pytest

from trading_engine.market_data import parse_candles


def test_parse_valid_binance_candle():
    candle = parse_candles([[1, "10", "12", "9", "11", "3.5", 2]])[0]
    assert candle.open == 10
    assert candle.high == 12
    assert candle.low == 9
    assert candle.close == 11
    assert candle.volume == 3.5


def test_rejects_invalid_candle_range():
    with pytest.raises(ValueError):
        parse_candles([[1, "10", "8", "9", "11", "3", 2]])


def test_rejects_short_kline():
    with pytest.raises(ValueError):
        parse_candles([[1, "10", "12"]])


@pytest.mark.parametrize("price", ["nan", "inf", "-inf"])
def test_rejects_non_finite_prices(price):
    with pytest.raises(ValueError, match="finite"):
        parse_candles([[1, price, "12", "9", "11", "3", 2]])


def test_rejects_invalid_candle_timestamps():
    with pytest.raises(ValueError, match="timestamps"):
        parse_candles([[10, "10", "12", "9", "11", "3", 9]])
