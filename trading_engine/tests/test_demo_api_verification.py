import pytest

from trading_engine.config import DEMO_BASE_URL, Settings
from trading_engine.exchange.demo_api_verification import verify_spot_demo_read_api


class FakeClient:
    def __init__(self, *, fail=None, base_url=DEMO_BASE_URL):
        self.settings = Settings(base_url=base_url)
        self.fail = fail or set()
        self.calls = []

    def _call(self, name, result):
        self.calls.append(name)
        if name in self.fail:
            raise RuntimeError("sensitive URL/signature must not leak")
        return result

    def ping(self):
        return self._call("ping", {})

    def exchange_info_all(self):
        return self._call("exchange_info", {"symbols": [{"symbol": "BTCUSDT"}]})

    def account_read_only(self):
        return self._call("account", {"balances": [{"asset": "USDT"}]})

    def my_trades_read_only(self, symbol, *, limit):
        return self._call(f"trades:{symbol}", [])


def test_demo_read_preflight_runs_only_bounded_read_endpoints():
    client = FakeClient()
    report = verify_spot_demo_read_api(client, symbols=("btcusdt",))
    assert report.all_checks_passed
    assert report.public_api_passed
    assert report.account_read_passed
    assert report.trade_history_demo_verified
    assert report.trade_history_symbols_passed == ("BTCUSDT",)
    assert client.calls == ["ping", "exchange_info", "account", "trades:BTCUSDT"]
    assert all("signature" not in check.detail for check in report.checks)


def test_preflight_reports_private_permission_failure_without_leaking_error():
    client = FakeClient(fail={"account", "trades:BTCUSDT"})
    report = verify_spot_demo_read_api(client, symbols=("BTCUSDT",))
    assert report.public_api_passed
    assert not report.account_read_passed
    assert not report.trade_history_demo_verified
    assert all("sensitive URL" not in check.detail for check in report.checks)
    assert all("signature" not in check.detail for check in report.checks)


def test_preflight_rejects_live_host_before_any_request():
    client = FakeClient(base_url="https://api.binance.com")
    with pytest.raises(ValueError, match="Demo host"):
        verify_spot_demo_read_api(client)
    assert client.calls == []


@pytest.mark.parametrize("symbols", [
    ["BTCUSDT"], ("BTCUSDT", "btcusdt"), ("BTC/USDT",), (" ",), (1,),
])
def test_preflight_requires_unique_explicit_spot_symbols(symbols):
    client = FakeClient()
    with pytest.raises(ValueError):
        verify_spot_demo_read_api(client, symbols=symbols)
    assert client.calls == []


def test_preflight_with_no_symbols_does_not_claim_trade_history_verification():
    report = verify_spot_demo_read_api(FakeClient())
    assert report.public_api_passed
    assert report.account_read_passed
    assert not report.trade_history_demo_verified
