from decimal import Decimal

import pytest

from trading_engine.account_snapshot import read_spot_account_snapshot


class FakeClient:
    def __init__(self, account=None, symbols=None, tickers=None):
        self.account = account or {"balances": [
            {"asset": "USDT", "free": "100", "locked": "0"},
            {"asset": "BTC", "free": "0.01", "locked": "0"},
        ]}
        self.symbols = symbols or {"symbols": [
            {"symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT", "status": "TRADING"}
        ]}
        self.tickers = tickers or {"BTCUSDT": {"symbol": "BTCUSDT", "price": "50000"}}
        self.calls = []

    def account_read_only(self):
        self.calls.append("account")
        return self.account

    def exchange_info_all(self):
        self.calls.append("exchange_info")
        return self.symbols

    def ticker_price(self, symbol):
        self.calls.append(symbol)
        return self.tickers[symbol]


def test_reads_account_and_values_direct_quote_pairs():
    client = FakeClient()
    result = read_spot_account_snapshot(client)
    assert result.quote_asset == "USDT"
    assert result.balance_rows == 2
    assert result.priced_symbols == ("BTCUSDT",)
    assert result.valuation.complete
    assert result.valuation.equity_quote == Decimal("600.00")
    assert client.calls == ["account", "exchange_info", "BTCUSDT"]


def test_held_asset_without_direct_pair_blocks_total_equity():
    client = FakeClient(
        account={"balances": [
            {"asset": "USDT", "free": "10", "locked": "0"},
            {"asset": "ETH", "free": "1", "locked": "0"},
        ]},
        symbols={"symbols": []},
    )
    result = read_spot_account_snapshot(client)
    assert not result.valuation.complete
    assert result.valuation.equity_quote is None
    assert result.unpriced_assets == ("ETH",)


def test_zero_balance_assets_do_not_require_a_ticker():
    client = FakeClient(
        account={"balances": [
            {"asset": "USDT", "free": "10", "locked": "0"},
            {"asset": "ETH", "free": "0", "locked": "0"},
        ]},
        symbols={"symbols": []},
    )
    result = read_spot_account_snapshot(client)
    assert result.valuation.complete
    assert result.valuation.equity_quote == Decimal("10")


def test_invalid_ticker_response_fails_closed():
    client = FakeClient(tickers={"BTCUSDT": {"symbol": "BTCUSDT", "price": "NaN"}})
    with pytest.raises(RuntimeError, match="invalid ticker price|non-positive"):
        read_spot_account_snapshot(client)


def test_invalid_quote_asset_is_rejected():
    with pytest.raises(ValueError):
        read_spot_account_snapshot(FakeClient(), quote_asset=" ")
