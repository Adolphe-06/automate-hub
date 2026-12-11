import hashlib
import hmac
from urllib.parse import parse_qs

import pytest
import requests

from trading_engine.config import Settings
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient


def test_account_read_requires_credentials():
    client = BinanceSpotDemoClient(Settings())
    with pytest.raises(RuntimeError, match="BINANCE_API_KEY"):
        client.account_read_only()


def test_client_has_demo_endpoint_by_default():
    client = BinanceSpotDemoClient(Settings())
    assert client._url("/api/v3/ping") == "https://demo-api.binance.com/api/v3/ping"


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, responder):
        self.responder = responder
        self.headers = {}
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({"url": url, "params": params, "headers": headers or {}, "timeout": timeout})
        return FakeResponse(self.responder(params or {}))


def kline_row(open_time, close_time, price="100"):
    return [open_time, price, "101", "99", price, "5", close_time]


def test_klines_passes_bounded_millisecond_timestamps():
    client = BinanceSpotDemoClient(Settings())
    client.session = FakeSession(lambda params: [kline_row(1000, 1999)])
    result = client.klines("btcusdt", "1m", 10, start_time=1000, end_time=5000)
    assert len(result) == 1
    assert client.session.calls[0]["params"] == {
        "symbol": "BTCUSDT", "interval": "1m", "limit": 10,
        "startTime": 1000, "endTime": 5000,
    }


def test_historical_klines_paginates_without_duplicate_candles():
    def respond(params):
        if params["startTime"] == 100:
            return [kline_row(100, 199), kline_row(200, 299)]
        return [kline_row(300, 399)]

    client = BinanceSpotDemoClient(Settings())
    client.session = FakeSession(respond)
    result = client.historical_klines(
        "ETHUSDT", "1m", 100, 500, max_candles=10, page_limit=2
    )
    assert [candle.open_time for candle in result] == [100, 200, 300]
    assert [call["params"]["startTime"] for call in client.session.calls] == [100, 300]


def test_historical_klines_rejects_unbounded_or_invalid_ranges():
    client = BinanceSpotDemoClient(Settings())
    with pytest.raises(ValueError, match="range"):
        client.historical_klines("BTCUSDT", "1m", 200, 100)
    with pytest.raises(ValueError, match="max_candles"):
        client.historical_klines("BTCUSDT", "1m", 100, 200, max_candles=100_000)
    with pytest.raises(ValueError, match="interval"):
        client.klines("BTCUSDT", "not-an-interval")


def signed_client(payload):
    settings = Settings(api_key="demo-public-key", api_secret="demo-secret")
    client = BinanceSpotDemoClient(settings)
    fake_session = FakeSession(lambda params: payload)
    client.session = fake_session
    return client


class FakeHttpErrorResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self.payload = payload

    def raise_for_status(self):
        raise requests.HTTPError("sensitive request URL must never be shown", response=self)

    def json(self):
        return self.payload


def test_signed_http_error_reports_safe_binance_code_and_message():
    client = signed_client([])
    client.session = FakeSession(lambda params: {})
    client.session.get = lambda *args, **kwargs: FakeHttpErrorResponse(
        400, {"code": -1022, "msg": "Signature for this request is not valid."}
    )
    with pytest.raises(RuntimeError) as error:
        client.account_read_only()
    message = str(error.value)
    assert "HTTP 400" in message
    assert "Binance code -1022" in message
    assert "Signature for this request is not valid." in message
    assert "sensitive request URL" not in message
    assert "demo-secret" not in message
    assert "demo-public-key" not in message


def test_signed_http_error_redacts_credentials_if_provider_message_echoes_them():
    client = signed_client([])
    client.session = FakeSession(lambda params: {})
    client.session.get = lambda *args, **kwargs: FakeHttpErrorResponse(
        400, {"code": -1, "msg": "Rejected demo-public-key demo-secret"}
    )
    with pytest.raises(RuntimeError) as error:
        client.account_read_only()
    assert "demo-public-key" not in str(error.value)
    assert "demo-secret" not in str(error.value)
    assert "[REDACTED]" in str(error.value)


def test_signed_timeout_is_reported_without_request_details():
    client = signed_client([])
    client.session.get = lambda *args, **kwargs: (_ for _ in ()).throw(requests.Timeout("private URL"))
    with pytest.raises(RuntimeError, match="timed out") as error:
        client.account_read_only()
    assert "private URL" not in str(error.value)


def test_signed_connection_error_is_reported_without_request_details():
    client = signed_client([])
    client.session.get = lambda *args, **kwargs: (_ for _ in ()).throw(requests.ConnectionError("private URL"))
    with pytest.raises(RuntimeError, match="connection failed") as error:
        client.account_read_only()
    assert "private URL" not in str(error.value)


def test_account_read_is_signed_and_omits_zero_balances():
    client = signed_client({"balances": [{"asset": "USDT", "free": "10", "locked": "0"}]})
    result = client.account_read_only()
    call = client.session.calls[0]
    query = parse_qs(call["params"])
    unsigned = {key: value[0] for key, value in query.items() if key != "signature"}
    expected = hmac.new(
        b"demo-secret",
        "&".join(f"{key}={value}" for key, value in unsigned.items()).encode(),
        hashlib.sha256,
    ).hexdigest()
    assert query["signature"] == [expected]
    assert unsigned["omitZeroBalances"] == "true"
    assert unsigned["recvWindow"] == "5000"
    assert call["headers"]["X-MBX-APIKEY"] == "demo-public-key"
    assert result["balances"][0]["asset"] == "USDT"


@pytest.mark.parametrize("value", [0, -1, 5001, True, 5.5])
def test_account_read_rejects_unsafe_recv_window(value):
    client = signed_client({"balances": []})
    with pytest.raises(ValueError, match="recv_window"):
        client.account_read_only(recv_window=value)


def test_account_read_rejects_malformed_payload():
    client = signed_client({"not_balances": []})
    with pytest.raises(RuntimeError, match="invalid account payload"):
        client.account_read_only()


def test_my_trades_is_read_only_and_bounded_to_one_symbol_and_24_hours():
    client = signed_client([{"symbol": "BTCUSDT", "quoteQty": "10"}])
    result = client.my_trades_read_only(
        "btcusdt", start_time=1_000, end_time=86_401_000, limit=20
    )
    assert result[0]["symbol"] == "BTCUSDT"
    query = parse_qs(client.session.calls[0]["params"])
    assert query["symbol"] == ["BTCUSDT"]
    assert query["startTime"] == ["1000"]
    assert query["endTime"] == ["86401000"]


def test_my_trades_rejects_invalid_symbol_and_time_range():
    client = signed_client([])
    with pytest.raises(ValueError, match="symbol"):
        client.my_trades_read_only("BTC/USDT")
    with pytest.raises(ValueError, match="24 hours"):
        client.my_trades_read_only("BTCUSDT", start_time=0, end_time=86_400_001)


def test_my_trades_rejects_malformed_payload():
    client = signed_client({"unexpected": "object"})
    with pytest.raises(RuntimeError, match="invalid trade-history"):
        client.my_trades_read_only("BTCUSDT")


def test_historical_my_trades_paginates_by_trade_id_and_stops_on_short_page():
    pages = {
        10: [
            {"symbol": "BTCUSDT", "id": 10},
            {"symbol": "BTCUSDT", "id": 12},
        ],
        13: [{"symbol": "BTCUSDT", "id": 15}],
    }

    def respond(params):
        query = parse_qs(params)
        return pages.get(int(query["fromId"][0]), [])

    client = signed_client([])
    client.session = FakeSession(respond)
    result = client.historical_my_trades_read_only(
        "btcusdt", from_id=10, max_trades=10, page_limit=2
    )
    assert [trade["id"] for trade in result] == [10, 12, 15]
    assert [parse_qs(call["params"])["fromId"][0] for call in client.session.calls] == ["10", "13"]


def test_historical_my_trades_refuses_silent_truncation_at_max_trades():
    def respond(params):
        query = parse_qs(params)
        start = int(query["fromId"][0])
        return [{"symbol": "BTCUSDT", "id": start + offset} for offset in range(int(query["limit"][0]))]

    client = signed_client([])
    client.session = FakeSession(respond)
    with pytest.raises(RuntimeError, match="exceeded max_trades"):
        client.historical_my_trades_read_only(
            "BTCUSDT", from_id=1, max_trades=2, page_limit=2
        )


@pytest.mark.parametrize("bad_from_id", [-1, True, 1.5])
def test_historical_my_trades_rejects_invalid_start_id(bad_from_id):
    client = signed_client([])
    with pytest.raises(ValueError, match="from_id"):
        client.historical_my_trades_read_only("BTCUSDT", from_id=bad_from_id)


def test_historical_my_trades_rejects_duplicate_or_wrong_symbol_records():
    client = signed_client([])
    client.session = FakeSession(lambda params: [
        {"symbol": "BTCUSDT", "id": 5},
        {"symbol": "ETHUSDT", "id": 6},
    ])
    with pytest.raises(RuntimeError, match="different symbol"):
        client.historical_my_trades_read_only("BTCUSDT", from_id=5, page_limit=2)


def test_exchange_info_all_reads_and_validates_spot_metadata():
    payload = {"symbols": [{"symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT", "status": "TRADING"}]}
    client = BinanceSpotDemoClient(Settings())
    client.session = FakeSession(lambda params: payload)
    assert client.exchange_info_all() == payload
    assert client.session.calls[0]["url"].endswith("/api/v3/exchangeInfo")


def test_exchange_info_all_rejects_malformed_metadata():
    client = BinanceSpotDemoClient(Settings())
    client.session = FakeSession(lambda params: {"unexpected": []})
    with pytest.raises(RuntimeError, match="invalid exchange metadata"):
        client.exchange_info_all()


def test_discover_current_asset_symbols_combines_demo_account_and_exchange_info():
    payloads = [
        {"balances": [
            {"asset": "BTC", "free": "0.01", "locked": "0"},
            {"asset": "ETH", "free": "0", "locked": "2"},
            {"asset": "USDT", "free": "10", "locked": "0"},
        ]},
        {"symbols": [
            {"symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT", "status": "TRADING"},
            {"symbol": "ETHUSDT", "baseAsset": "ETH", "quoteAsset": "USDT", "status": "BREAK"},
        ]},
    ]
    index = {"value": 0}

    def respond(params):
        payload = payloads[index["value"]]
        index["value"] += 1
        return payload

    client = signed_client([])
    client.session = FakeSession(respond)
    result = client.discover_current_asset_symbols()
    assert result.symbols == ("BTCUSDT",)
    assert result.unpriced_assets == ("ETH",)
    assert result.historical_symbol_coverage_complete is False
    assert client.session.calls[0]["url"].endswith("/api/v3/account")
    assert client.session.calls[1]["url"].endswith("/api/v3/exchangeInfo")


def test_client_rejects_live_binance_host():
    with pytest.raises(ValueError, match="restricted to Binance Spot Demo"):
        BinanceSpotDemoClient(Settings(base_url="https://api.binance.com"))


def test_public_requests_do_not_send_private_api_key_header():
    client = BinanceSpotDemoClient(Settings(api_key="private-demo-key", api_secret="secret"))
    client.session = FakeSession(lambda params: {})
    client.ping()
    assert client.session.calls[0]["headers"] == {}
