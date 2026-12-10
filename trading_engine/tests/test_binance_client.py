import pytest

from trading_engine.config import Settings
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient


def test_account_read_requires_credentials():
    client = BinanceSpotDemoClient(Settings())
    with pytest.raises(RuntimeError, match="BINANCE_API_KEY"):
        client.account_read_only()


def test_client_has_demo_endpoint_by_default():
    client = BinanceSpotDemoClient(Settings())
    assert client._url("/api/v3/ping") == "https://demo-api.binance.com/api/v3/ping"
