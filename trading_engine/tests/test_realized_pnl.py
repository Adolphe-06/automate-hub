from decimal import Decimal

import pytest

from trading_engine.realized_pnl import calculate_spot_realized_pnl_fifo
from trading_engine.trade_ledger import SpotTradeFill


def fill(
    trade_id,
    *,
    buyer,
    price,
    quantity,
    quote_quantity,
    commission="0",
    commission_asset="BNB",
    symbol="BTCUSDT",
    timestamp=None,
):
    return SpotTradeFill(
        symbol=symbol,
        trade_id=trade_id,
        order_id=trade_id + 100,
        price=Decimal(price),
        quantity=Decimal(quantity),
        quote_quantity=Decimal(quote_quantity),
        commission=Decimal(commission),
        commission_asset=commission_asset,
        timestamp_ms=timestamp if timestamp is not None else trade_id,
        is_buyer=buyer,
        is_maker=False,
    )


def report(fills):
    return calculate_spot_realized_pnl_fifo(
        fills, symbol_assets={"BTCUSDT": ("BTC", "USDT")}
    )


def test_fifo_realized_pnl_uses_oldest_acquisition_cost():
    result = report((
        fill(1, buyer=True, price="10", quantity="1", quote_quantity="10"),
        fill(2, buyer=True, price="14", quantity="1", quote_quantity="14"),
        fill(3, buyer=False, price="16", quantity="1.5", quote_quantity="24"),
    ))

    item = result.symbols[0]
    assert result.calculation_complete
    assert item.realized_pnl_quote == Decimal("7")
    assert item.matched_sell_quantity == Decimal("1.5")
    assert item.open_quantity == Decimal("0.5")
    assert item.quote_asset == "USDT"


def test_buy_quote_commission_is_added_to_cost_basis():
    result = report((
        fill(1, buyer=True, price="10", quantity="2", quote_quantity="20",
             commission="0.2", commission_asset="USDT"),
        fill(2, buyer=False, price="12", quantity="1", quote_quantity="12"),
    ))

    item = result.symbols[0]
    assert result.calculation_complete
    assert item.realized_pnl_quote == Decimal("1.9")


def test_buy_base_commission_reduces_received_inventory():
    result = report((
        fill(1, buyer=True, price="10", quantity="1", quote_quantity="10",
             commission="0.1", commission_asset="BTC"),
        fill(2, buyer=False, price="20", quantity="0.5", quote_quantity="10"),
    ))

    item = result.symbols[0]
    assert result.calculation_complete
    assert item.open_quantity == Decimal("0.4")
    assert item.realized_pnl_quote == Decimal("10") - Decimal("0.5") * (
        Decimal("10") / Decimal("0.9")
    )


def test_sell_quote_commission_reduces_net_proceeds():
    result = report((
        fill(1, buyer=True, price="10", quantity="1", quote_quantity="10"),
        fill(2, buyer=False, price="12", quantity="1", quote_quantity="12",
             commission="0.1", commission_asset="USDT"),
    ))

    assert result.calculation_complete
    assert result.symbols[0].realized_pnl_quote == Decimal("1.9")


def test_sell_without_known_opening_inventory_is_incomplete():
    result = report((
        fill(1, buyer=False, price="12", quantity="1", quote_quantity="12"),
    ))

    item = result.symbols[0]
    assert not result.calculation_complete
    assert not item.calculation_complete
    assert item.realized_pnl_quote == Decimal("0")
    assert "sell_exceeds_known_fifo_inventory" in item.issues


def test_third_asset_commission_is_reported_as_unpriced():
    result = report((
        fill(1, buyer=True, price="10", quantity="1", quote_quantity="10"),
        fill(2, buyer=False, price="12", quantity="1", quote_quantity="12",
             commission="0.01", commission_asset="BNB"),
    ))

    item = result.symbols[0]
    assert not result.calculation_complete
    assert "third_asset_commission_not_valued" in item.issues


def test_unknown_symbol_mapping_and_duplicate_fills_are_rejected():
    record = fill(1, buyer=True, price="10", quantity="1", quote_quantity="10")
    with pytest.raises(ValueError, match="No base/quote asset mapping"):
        calculate_spot_realized_pnl_fifo((record,), symbol_assets={"ETHUSDT": ("ETH", "USDT")})
    with pytest.raises(ValueError, match="Duplicate trade fill"):
        report((record, record))


def test_pnl_is_reported_per_quote_asset_not_mixed():
    eth = fill(2, buyer=True, price="100", quantity="1", quote_quantity="100",
               symbol="ETHBTC", timestamp=2)
    btc = fill(1, buyer=True, price="10", quantity="1", quote_quantity="10",
               symbol="BTCUSDT", timestamp=1)
    result = calculate_spot_realized_pnl_fifo(
        (eth, btc),
        symbol_assets={
            "ETHBTC": ("ETH", "BTC"),
            "BTCUSDT": ("BTC", "USDT"),
        },
    )

    assert result.calculation_complete
    assert [(item.symbol, item.quote_asset) for item in result.symbols] == [
        ("BTCUSDT", "USDT"), ("ETHBTC", "BTC")
    ]
