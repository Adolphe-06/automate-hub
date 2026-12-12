from trading_engine.exchange.scan_symbol_history_cli import discover_active_spot_symbols


def test_discovers_only_current_active_spot_symbols():
    payload = {"symbols": [
        {"symbol": "BTCUSDT", "status": "TRADING", "isSpotTradingAllowed": True},
        {"symbol": "ETHUSDT", "status": "BREAK", "isSpotTradingAllowed": True},
        {"symbol": "ABCUSDT", "status": "TRADING", "isSpotTradingAllowed": False},
        {"symbol": "FOOUSDT", "status": "TRADING", "isSpotTradingAllowed": True},
    ]}
    assert discover_active_spot_symbols(payload) == ("BTCUSDT", "FOOUSDT")


def test_invalid_exchange_metadata_fails_closed():
    import pytest

    with pytest.raises(ValueError):
        discover_active_spot_symbols({"symbols": "not-a-list"})


def test_empty_active_spot_universe_fails_closed():
    import pytest

    with pytest.raises(ValueError, match="no active Spot symbols"):
        discover_active_spot_symbols({"symbols": []})
