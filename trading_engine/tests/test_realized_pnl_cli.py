from decimal import Decimal

from trading_engine.config import Settings
from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore
from trading_engine.exchange.trade_import import SpotTradeImportBatch, SymbolTradeImport
from trading_engine.exchange import trade_history_store
from trading_engine.trade_ledger import SpotTradeFill
from trading_engine import realized_pnl_cli


def fill(trade_id, *, buyer, price, quantity, quote_quantity, timestamp):
    return SpotTradeFill(
        symbol="BTCUSDT",
        trade_id=trade_id,
        order_id=trade_id + 100,
        price=Decimal(price),
        quantity=Decimal(quantity),
        quote_quantity=Decimal(quote_quantity),
        commission=Decimal("0"),
        commission_asset="BNB",
        timestamp_ms=timestamp,
        is_buyer=buyer,
        is_maker=False,
    )


def save_fills(path, fills):
    store = SpotTradeHistoryStore(path)
    store.initialize_symbol("BTCUSDT", fills[0].trade_id)
    store.commit_symbol_import(
        "BTCUSDT",
        expected_start_id=fills[0].trade_id,
        fills=tuple(fills),
        complete_from_start_id=True,
    )


def test_empty_history_prints_no_pnl_and_does_not_call_exchange(tmp_path, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("exchange metadata should not be requested for an empty ledger")

    monkeypatch.setattr(realized_pnl_cli, "BinanceSpotDemoClient", forbidden)
    code = realized_pnl_cli.main(["--database", str(tmp_path / "empty.sqlite")])

    assert code == 0
    output = capsys.readouterr().out
    assert "No imported Spot trade fills" in output
    assert "No PnL value" in output


def test_cli_reports_fifo_realized_pnl_from_local_store(tmp_path, monkeypatch, capsys):
    database = tmp_path / "history.sqlite"
    save_fills(database, [
        fill(1, buyer=True, price="10", quantity="1", quote_quantity="10", timestamp=1),
        fill(2, buyer=False, price="12", quantity="1", quote_quantity="12", timestamp=2),
    ])

    class FakeClient:
        def __init__(self, settings):
            assert settings.base_url == "https://demo-api.binance.com"

        def exchange_info_all(self):
            return {"symbols": [{"symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT"}]}

    monkeypatch.setattr(realized_pnl_cli.Settings, "from_env", staticmethod(Settings.from_env))
    monkeypatch.setattr(realized_pnl_cli, "BinanceSpotDemoClient", FakeClient)

    code = realized_pnl_cli.main(["--database", str(database)])

    assert code == 0
    output = capsys.readouterr().out
    assert "BTCUSDT: realized PnL = 2 USDT" in output
    assert "COMPLETE FOR SUPPLIED FILLS" in output
    assert "lifetime/account-wide history is not certified" in output
    assert "READ ONLY" in output


def test_cli_fails_closed_when_symbol_metadata_is_missing(tmp_path, monkeypatch, capsys):
    database = tmp_path / "history.sqlite"
    save_fills(database, [
        fill(1, buyer=True, price="10", quantity="1", quote_quantity="10", timestamp=1),
    ])

    class FakeClient:
        def __init__(self, settings):
            pass

        def exchange_info_all(self):
            return {"symbols": []}

    monkeypatch.setattr(realized_pnl_cli, "BinanceSpotDemoClient", FakeClient)

    code = realized_pnl_cli.main(["--database", str(database)])

    assert code == 2
    assert "Could not safely calculate PnL" in capsys.readouterr().err
