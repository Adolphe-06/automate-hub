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


def test_scan_one_symbol_retries_and_marks_only_after_success(monkeypatch):
    from types import SimpleNamespace

    import trading_engine.exchange.scan_symbol_history_cli as scanner

    calls = {"count": 0}
    marked = []

    class HistoryStore:
        def initialize_symbol(self, symbol, starting_id):
            assert symbol == "BTCUSDT"
            assert starting_id == 0

    class ScanStore:
        def mark_scanned(self, symbol, imported_count):
            marked.append((symbol, imported_count))

    def fake_sync(client, store, symbols):
        calls["count"] += 1
        status = "failed" if calls["count"] == 1 else "synchronized"
        return SimpleNamespace(symbols=[
            SimpleNamespace(status=status, imported_count=2)
        ])

    monkeypatch.setattr(scanner, "sync_known_symbol_trade_history", fake_sync)
    monkeypatch.setattr(scanner.time, "sleep", lambda _: None)

    succeeded, imported, attempts = scanner._scan_one_symbol(
        object(), HistoryStore(), ScanStore(), "BTCUSDT"
    )

    assert (succeeded, imported, attempts) == (True, 2, 2)
    assert calls["count"] == 2
    assert marked == [("BTCUSDT", 2)]


def test_scan_one_symbol_keeps_failed_symbol_pending(monkeypatch):
    from types import SimpleNamespace

    import trading_engine.exchange.scan_symbol_history_cli as scanner

    marked = []

    class HistoryStore:
        def initialize_symbol(self, symbol, starting_id):
            pass

    class ScanStore:
        def mark_scanned(self, symbol, imported_count):
            marked.append((symbol, imported_count))

    def fake_sync(client, store, symbols):
        return SimpleNamespace(symbols=[
            SimpleNamespace(status="failed", imported_count=0)
        ])

    monkeypatch.setattr(scanner, "sync_known_symbol_trade_history", fake_sync)
    monkeypatch.setattr(scanner.time, "sleep", lambda _: None)

    succeeded, imported, attempts = scanner._scan_one_symbol(
        object(), HistoryStore(), ScanStore(), "BTCUSDT"
    )

    assert (succeeded, imported, attempts) == (False, 0, 3)
    assert marked == []
