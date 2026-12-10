import pytest

from trading_engine.symbol_discovery import discover_held_asset_usdt_symbols


def account(*balances):
    return {"balances": list(balances)}


def balance(asset, free="0", locked="0"):
    return {"asset": asset, "free": free, "locked": locked}


def exchange(*symbols):
    return {"symbols": list(symbols)}


def pair(symbol, base, quote="USDT", status="TRADING"):
    return {"symbol": symbol, "baseAsset": base, "quoteAsset": quote, "status": status}


def test_discovers_only_active_direct_quote_pairs_for_nonzero_assets():
    result = discover_held_asset_usdt_symbols(
        account(balance("BTC", "0.1"), balance("ETH", "0", "2"), balance("USDT", "50"), balance("XRP")),
        exchange(pair("BTCUSDT", "BTC"), pair("ETHUSDT", "ETH"), pair("XRPUSDT", "XRP", status="BREAK")),
    )
    assert result.symbols == ("BTCUSDT", "ETHUSDT")
    assert result.unpriced_assets == ()
    assert result.complete_for_current_assets
    assert not result.historical_symbol_coverage_complete


def test_reports_held_assets_without_direct_quote_pair():
    result = discover_held_asset_usdt_symbols(
        account(balance("BNB", "1")),
        exchange(pair("BNBUSDC", "BNB", quote="USDC")),
    )
    assert result.symbols == ()
    assert result.unpriced_assets == ("BNB",)
    assert not result.complete_for_current_assets


def test_zero_balances_do_not_create_candidates():
    result = discover_held_asset_usdt_symbols(
        account(balance("BTC")),
        exchange(pair("BTCUSDT", "BTC")),
    )
    assert result.symbols == ()


@pytest.mark.parametrize("bad", [
    {"balances": [{}]},
    {"balances": [balance("BTC", "-1")]},
    {"balances": [balance("BTC", "NaN")]},
])
def test_rejects_malformed_account_balances(bad):
    with pytest.raises(ValueError):
        discover_held_asset_usdt_symbols(bad, exchange())


def test_rejects_malformed_exchange_metadata():
    with pytest.raises(ValueError):
        discover_held_asset_usdt_symbols(account(balance("BTC", "1")), {"symbols": [{}]})


def test_rejects_inconsistent_symbol_metadata():
    with pytest.raises(ValueError, match="inconsistent"):
        discover_held_asset_usdt_symbols(
            account(balance("BTC", "1")),
            exchange(pair("ETHUSDT", "BTC")),
        )
