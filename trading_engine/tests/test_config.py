import pytest

from trading_engine.config import DEMO_BASE_URL, Settings


def test_defaults_are_demo_and_trading_disabled(monkeypatch):
    monkeypatch.delenv("BINANCE_BASE_URL", raising=False)
    monkeypatch.delenv("BINANCE_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_API_SECRET", raising=False)
    settings = Settings.from_env()
    assert settings.base_url == DEMO_BASE_URL
    assert settings.trading_enabled is False
    assert settings.api_key == ""


def test_live_or_unknown_endpoint_is_rejected(monkeypatch):
    monkeypatch.setenv("BINANCE_BASE_URL", "https://api.binance.com")
    with pytest.raises(ValueError):
        Settings.from_env()
