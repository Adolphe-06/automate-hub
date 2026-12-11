from decimal import Decimal

from trading_engine.config import Settings
from trading_engine.exchange import sync_trade_history_cli


def trade(symbol, trade_id):
    return {
        "symbol": symbol,
        "id": trade_id,
        "orderId": trade_id + 1,
        "price": "100",
        "qty": "0.1",
        "quoteQty": "10",
        "commission": "0.001",
        "commissionAsset": "BNB",
        "time": 1_700_000_000_000 + trade_id,
        "isBuyer": True,
        "isMaker": False,
    }


class FakeClient:
    responses = {}

    def __init__(self, settings=None):
        if settings is not None:
            assert settings.base_url == "https://demo-api.binance.com"
        self.calls = []

    def historical_my_trades_read_only(self, symbol, **kwargs):
        self.calls.append((symbol, kwargs))
        return self.responses.get(symbol, [])


def configured(monkeypatch, client):
    monkeypatch.setattr(
        sync_trade_history_cli.Settings, "from_env",
        staticmethod(lambda: Settings(
            api_key="demo-key",
            api_secret="demo-secret",
            base_url="https://demo-api.binance.com",
        )),
    )
    monkeypatch.setattr(sync_trade_history_cli, "BinanceSpotDemoClient", lambda settings: client)


def test_import_cli_starts_from_zero_and_persists_history(tmp_path, monkeypatch, capsys):
    fake = FakeClient()
    fake.responses = {"BTCUSDT": [trade("BTCUSDT", 0), trade("BTCUSDT", 1)]}
    configured(monkeypatch, fake)
    database = tmp_path / "demo-history.sqlite"

    code = sync_trade_history_cli.main([
        "--symbol", "BTCUSDT", "--database", str(database)
    ])

    assert code == 0
    assert fake.calls == [("BTCUSDT", {
        "from_id": 0, "max_trades": 5000, "page_limit": 1000
    })]
    output = capsys.readouterr().out
    assert "COMPLETE FROM THE INITIAL TRADE-ID CURSOR" in output
    assert "All-account symbol coverage: NOT CERTIFIED" in output


def test_import_cli_resumes_existing_checkpoint_without_reset(tmp_path, monkeypatch, capsys):
    fake = FakeClient()
    fake.responses = {"BTCUSDT": [trade("BTCUSDT", 5)]}
    configured(monkeypatch, fake)
    database = tmp_path / "demo-history.sqlite"

    from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore
    store = SpotTradeHistoryStore(database)
    store.initialize_symbol("BTCUSDT", 5)

    code = sync_trade_history_cli.main([
        "--symbol", "BTCUSDT", "--database", str(database)
    ])

    assert code == 0
    assert fake.calls[0][1]["from_id"] == 5
    assert "Synchronized symbols: 1" in capsys.readouterr().out


def test_import_cli_rejects_duplicate_symbols(tmp_path, monkeypatch, capsys):
    fake = FakeClient()
    configured(monkeypatch, fake)

    code = sync_trade_history_cli.main([
        "--symbol", "BTCUSDT", "--symbol", "btcusdt",
        "--database", str(tmp_path / "demo-history.sqlite")
    ])

    assert code == 2
    assert "Duplicate symbols" in capsys.readouterr().err


def test_import_cli_rejects_missing_credentials(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        sync_trade_history_cli.Settings, "from_env",
        staticmethod(lambda: Settings()),
    )

    code = sync_trade_history_cli.main([
        "--symbol", "BTCUSDT", "--database", str(tmp_path / "demo-history.sqlite")
    ])

    assert code == 2
    assert "Missing BINANCE_API_KEY" in capsys.readouterr().err


def test_import_cli_never_claims_complete_when_symbol_import_fails(tmp_path, monkeypatch, capsys):
    class BrokenClient(FakeClient):
        def historical_my_trades_read_only(self, symbol, **kwargs):
            raise RuntimeError("sensitive-url-must-not-appear")

    fake = BrokenClient()
    configured(monkeypatch, fake)

    code = sync_trade_history_cli.main([
        "--symbol", "BTCUSDT", "--database", str(tmp_path / "demo-history.sqlite")
    ])

    output = capsys.readouterr().out + capsys.readouterr().err
    assert code == 3
    assert "INCOMPLETE" in output
    assert "sensitive-url" not in output
