from trading_engine.exchange.sync_trade_history import sync_known_symbol_trade_history
from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore


def record(symbol, trade_id):
    return {
        "symbol": symbol, "id": trade_id, "orderId": trade_id + 100,
        "price": "100", "qty": "0.5", "quoteQty": "50",
        "commission": "0.01", "commissionAsset": "BNB",
        "time": 1_700_000_000_000 + trade_id,
        "isBuyer": True, "isMaker": False,
    }


class FakeClient:
    def __init__(self, responses=None, errors=None):
        self.responses = responses or {}
        self.errors = errors or {}
        self.calls = []

    def historical_my_trades_read_only(self, symbol, **kwargs):
        self.calls.append((symbol, kwargs))
        if symbol in self.errors:
            raise RuntimeError(self.errors[symbol])
        from_id = kwargs.get("from_id", 0)
        return [item for item in self.responses.get(symbol, []) if item["id"] >= from_id]


def test_sync_reads_saved_cursor_persists_and_advances(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 7)
    client = FakeClient({"BTCUSDT": [record("BTCUSDT", 7), record("BTCUSDT", 8)]})

    report = sync_known_symbol_trade_history(client, store, ["btcusdt"])

    assert report.complete_for_requested_symbols is True
    assert report.synchronized_symbol_count == 1
    assert report.account_wide_ledger_complete is False
    assert client.calls == [("BTCUSDT", {
        "from_id": 7, "max_trades": 5000, "page_limit": 1000
    })]
    assert store.get_next_trade_id("BTCUSDT") == 9
    assert store.count_fills("BTCUSDT") == 2
    assert store.list_fills()[0].commission_asset == "BNB"


def test_second_sync_resumes_from_checkpoint_without_duplicates(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 4)
    client = FakeClient({"BTCUSDT": [record("BTCUSDT", 4)]})

    first = sync_known_symbol_trade_history(client, store, ["BTCUSDT"])
    second = sync_known_symbol_trade_history(client, store, ["BTCUSDT"])

    assert first.complete_for_requested_symbols is True
    assert second.complete_for_requested_symbols is True
    assert client.calls[1][1]["from_id"] == 5
    assert store.count_fills() == 1
    assert store.get_next_trade_id("BTCUSDT") == 5


def test_missing_checkpoint_fails_closed_without_exchange_request(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    client = FakeClient()

    report = sync_known_symbol_trade_history(client, store, ["ETHUSDT"])

    assert report.complete_for_requested_symbols is False
    assert report.failed_symbols == ("ETHUSDT",)
    assert report.symbols[0].error_code == "checkpoint_not_initialized"
    assert client.calls == []


def test_failed_symbol_keeps_checkpoint_while_other_symbol_commits(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 3)
    store.initialize_symbol("ETHUSDT", 10)
    client = FakeClient(
        responses={"ETHUSDT": [record("ETHUSDT", 10)]},
        errors={"BTCUSDT": "do not leak this exception"},
    )

    report = sync_known_symbol_trade_history(
        client, store, ["BTCUSDT", "ETHUSDT"]
    )

    assert report.complete_for_requested_symbols is False
    assert report.failed_symbols == ("BTCUSDT",)
    assert store.get_next_trade_id("BTCUSDT") == 3
    assert store.get_next_trade_id("ETHUSDT") == 11
    assert store.count_fills("BTCUSDT") == 0
    assert store.count_fills("ETHUSDT") == 1
    assert "leak" not in repr(report)


def test_rejects_empty_or_duplicate_symbol_selection(tmp_path):
    import pytest

    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    client = FakeClient()
    with pytest.raises(ValueError, match="non-empty"):
        sync_known_symbol_trade_history(client, store, [])
    with pytest.raises(ValueError, match="Duplicate"):
        sync_known_symbol_trade_history(client, store, ["BTCUSDT", "btcusdt"])
