from trading_engine import verify_demo_cli


def test_demo_cli_requires_credentials_before_network(monkeypatch, capsys):
    monkeypatch.delenv("BINANCE_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_API_SECRET", raising=False)

    def unexpected_client(*args, **kwargs):
        raise AssertionError("network client must not be constructed")

    monkeypatch.setattr(verify_demo_cli, "BinanceSpotDemoClient", unexpected_client)
    result = verify_demo_cli.main(["--symbol", "BTCUSDT"])

    captured = capsys.readouterr()
    assert result == 2
    assert "BINANCE_API_KEY" in captured.err
    assert "YOUR_DEMO" not in captured.err


def test_demo_cli_rejects_invalid_symbol_without_network(monkeypatch, capsys):
    monkeypatch.setenv("BINANCE_API_KEY", "dummy-key")
    monkeypatch.setenv("BINANCE_API_SECRET", "dummy-secret")

    class FakeClient:
        settings = type("Settings", (), {"base_url": "https://demo-api.binance.com"})()

    monkeypatch.setattr(verify_demo_cli, "BinanceSpotDemoClient", lambda settings: FakeClient())
    result = verify_demo_cli.main(["--symbol", "BTC/USDT"])

    captured = capsys.readouterr()
    assert result == 2
    assert "letters and digits" in captured.err
    assert "dummy-secret" not in captured.out + captured.err
