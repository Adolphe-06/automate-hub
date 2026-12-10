"""Minimal Binance Spot Demo REST client.

Only public market reads and signed account reads are implemented.
There is deliberately no order-placement method in this milestone.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from urllib.parse import urlencode

import requests

from trading_engine.config import Settings


class BinanceSpotDemoClient:
    def __init__(self, settings: Settings, timeout: float = 10.0):
        self.settings = settings
        self.timeout = timeout
        self.session = requests.Session()
        if settings.api_key:
            self.session.headers.update({"X-MBX-APIKEY": settings.api_key})

    def _url(self, path: str) -> str:
        return f"{self.settings.base_url}{path}"

    def ping(self) -> dict:
        response = self.session.get(self._url("/api/v3/ping"), timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def exchange_info(self, symbol: str) -> dict:
        response = self.session.get(
            self._url("/api/v3/exchangeInfo"), params={"symbol": symbol.upper()}, timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()

    def ticker_price(self, symbol: str) -> dict:
        response = self.session.get(
            self._url("/api/v3/ticker/price"), params={"symbol": symbol.upper()}, timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()

    def account_read_only(self, recv_window: int = 5000) -> dict:
        if not self.settings.api_key or not self.settings.api_secret:
            raise RuntimeError("BINANCE_API_KEY and BINANCE_API_SECRET are required for account reads.")
        params = {"recvWindow": recv_window, "timestamp": int(time.time() * 1000)}
        query = urlencode(params)
        signature = hmac.new(
            self.settings.api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        response = self.session.get(
            self._url("/api/v3/account"), params=f"{query}&signature={signature}", timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()
