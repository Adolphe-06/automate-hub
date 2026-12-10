from decimal import Decimal

import pytest

from trading_engine.trade_ledger import normalize_spot_trade_fills


def trade(**overrides):
    record = {
        "symbol": "BTCUSDT",
        "id": 1,
        "orderId": 100,
        "price": "50000.10",
        "qty": "0.002",
        "quoteQty": "100.0002",
        "commission": "0.000002",
        "commissionAsset": "BTC",
        "time": 1700000000000,
        "isBuyer": True,
        "isMaker": False,
    }
    record.update(overrides)
    return record


def test_normalizes_fill_with_decimal_precision_and_preserves_fee_asset():
    result = normalize_spot_trade_fills([trade()], expected_symbol="btcusdt")
    fill = result[0]
    assert fill.price == Decimal("50000.10")
    assert fill.quantity == Decimal("0.002")
    assert fill.quote_quantity == Decimal("100.0002")
    assert fill.commission == Decimal("0.000002")
    assert fill.commission_asset == "BTC"
    assert fill.is_buyer is True


@pytest.mark.parametrize("field,value", [
    ("price", "NaN"),
    ("price", "Infinity"),
    ("price", "0"),
    ("qty", "-1"),
    ("quoteQty", "oops"),
    ("commission", "Infinity"),
])
def test_rejects_invalid_decimal_fields(field, value):
    with pytest.raises(ValueError):
        normalize_spot_trade_fills([trade(**{field: value})], expected_symbol="BTCUSDT")


def test_rejects_wrong_symbol_duplicate_ids_and_non_chronological_data():
    with pytest.raises(ValueError, match="unexpected symbol"):
        normalize_spot_trade_fills([trade(symbol="ETHUSDT")], expected_symbol="BTCUSDT")
    with pytest.raises(ValueError, match="unique and strictly increasing"):
        normalize_spot_trade_fills([trade(), trade(id=1, time=1700000000001)], expected_symbol="BTCUSDT")
    with pytest.raises(ValueError, match="chronological"):
        normalize_spot_trade_fills([trade(id=1), trade(id=2, time=1699999999999)], expected_symbol="BTCUSDT")


def test_rejects_boolean_ids_and_missing_fee_asset():
    with pytest.raises(ValueError, match="id must"):
        normalize_spot_trade_fills([trade(id=True)], expected_symbol="BTCUSDT")
    with pytest.raises(ValueError, match="commissionAsset"):
        normalize_spot_trade_fills([trade(commissionAsset="")], expected_symbol="BTCUSDT")


def test_empty_list_is_valid_but_non_list_is_not():
    assert normalize_spot_trade_fills([], expected_symbol="BTCUSDT") == ()
    with pytest.raises(ValueError, match="must be a list"):
        normalize_spot_trade_fills({}, expected_symbol="BTCUSDT")
