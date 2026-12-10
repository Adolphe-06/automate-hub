from trading_engine.exchange.trade_import import import_spot_trade_history


def record(symbol, trade_id, timestamp):
    return {
        "symbol": symbol, "id": trade_id, "orderId": trade_id + 100,
        "price": "10.0", "qty": "2.0", "quoteQty": "20.0",
        "commission": "0.01", "commissionAsset": "BNB",
        "time": timestamp, "isBuyer": True, "isMaker": False,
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
        return self.responses.get(symbol, [])


def test_imports_known_symbols_and_preserves_commission_asset():
    client = FakeClient({
        "BTCUSDT": [record("BTCUSDT", 4, 200)],
        "ETHUSDT": [record("ETHUSDT", 7, 100)],
    })
    result = import_spot_trade_history(client, {"btcusdt": 3, "ETHUSDT": 6})
    assert result.requested_symbol_history_complete is True
    assert result.account_wide_symbol_coverage_complete is False
    assert result.account_wide_ledger_complete is False
    assert [fill.symbol for fill in result.fills] == ["ETHUSDT", "BTCUSDT"]
    assert result.fills[0].commission_asset == "BNB"
    assert result.symbols[0].starting_trade_id == 3
    assert all(call[1]["max_trades"] == 5000 for call in client.calls)


def test_empty_history_is_successful_for_the_supplied_start_id():
    result = import_spot_trade_history(FakeClient(), {"BTCUSDT": 0})
    assert result.requested_symbol_history_complete is True
    assert result.fills == ()
    assert result.account_wide_ledger_complete is False


def test_one_symbol_failure_does_not_hide_other_success_and_batch_is_incomplete():
    client = FakeClient(
        responses={"ETHUSDT": [record("ETHUSDT", 2, 100)]},
        errors={"BTCUSDT": "sensitive details must not leak"},
    )
    result = import_spot_trade_history(client, {"BTCUSDT": 1, "ETHUSDT": 1})
    assert result.successful_symbol_count == 1
    assert result.failed_symbols == ("BTCUSDT",)
    assert result.symbols[0].error_code == "request_or_validation_failed"
    assert "sensitive" not in result.reason
    assert len(result.fills) == 1
    assert result.requested_symbol_history_complete is False


def test_rejects_duplicate_symbols_after_case_normalization():
    import pytest
    with pytest.raises(ValueError, match="Duplicate symbols"):
        import_spot_trade_history(FakeClient(), {"btcusdt": 0, "BTCUSDT": 1})


def test_rejects_invalid_start_id_and_limits():
    import pytest
    with pytest.raises(ValueError, match="non-negative integer"):
        import_spot_trade_history(FakeClient(), {"BTCUSDT": True})
    with pytest.raises(ValueError, match="max_trades_per_symbol"):
        import_spot_trade_history(FakeClient(), {"BTCUSDT": 0}, max_trades_per_symbol=0)
    with pytest.raises(ValueError, match="page_limit"):
        import_spot_trade_history(FakeClient(), {"BTCUSDT": 0}, page_limit=1001)


def test_rejects_payload_with_wrong_symbol_and_does_not_claim_success():
    client = FakeClient({"BTCUSDT": [record("ETHUSDT", 1, 100)]})
    result = import_spot_trade_history(client, {"BTCUSDT": 1})
    assert result.requested_symbol_history_complete is False
    assert result.failed_symbols == ("BTCUSDT",)
    assert result.fills == ()


def test_client_receives_only_known_starting_ids_and_bounded_limits():
    client = FakeClient()
    import_spot_trade_history(
        client, {"BTCUSDT": 123}, max_trades_per_symbol=250, page_limit=100
    )
    assert client.calls == [("BTCUSDT", {
        "from_id": 123, "max_trades": 250, "page_limit": 100
    })]
