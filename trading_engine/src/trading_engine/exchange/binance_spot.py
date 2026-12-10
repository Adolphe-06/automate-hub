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

    _KLINE_INTERVALS = {
        "1s", "1m", "3m", "5m", "15m", "30m",
        "1h", "2h", "4h", "6h", "8h", "12h",
        "1d", "3d", "1w", "1M",
    }

    def klines(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 200,
        start_time: int | None = None,
        end_time: int | None = None,
    ) -> list:
        """Fetch one page of public Spot Demo candles (read-only).

        Timestamps are Unix milliseconds, as required by Binance REST.
        The caller can bound historical requests with start_time/end_time.
        """
        if interval not in self._KLINE_INTERVALS:
            raise ValueError("Unsupported Binance kline interval.")
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        if start_time is not None and start_time < 0:
            raise ValueError("start_time must be a non-negative millisecond timestamp.")
        if end_time is not None and end_time < 0:
            raise ValueError("end_time must be a non-negative millisecond timestamp.")
        if start_time is not None and end_time is not None and start_time > end_time:
            raise ValueError("start_time must be less than or equal to end_time.")

        params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}
        if start_time is not None:
            params["startTime"] = start_time
        if end_time is not None:
            params["endTime"] = end_time
        response = self.session.get(
            self._url("/api/v3/klines"), params=params, timeout=self.timeout
        )
        response.raise_for_status()
        from trading_engine.market_data import parse_candles

        return parse_candles(response.json())

    def historical_klines(
        self,
        symbol: str,
        interval: str,
        start_time: int,
        end_time: int,
        *,
        max_candles: int = 5000,
        page_limit: int = 1000,
    ) -> list:
        """Fetch a bounded historical candle range, paging without duplicates.

        A hard max_candles cap prevents accidental unbounded downloads. No
        private credentials or trading permissions are used by this endpoint.
        """
        if start_time < 0 or end_time < start_time:
            raise ValueError("A valid non-negative start_time/end_time range is required.")
        if not 1 <= max_candles <= 50_000:
            raise ValueError("max_candles must be between 1 and 50000.")
        if not 1 <= page_limit <= 1000:
            raise ValueError("page_limit must be between 1 and 1000.")
        if interval not in self._KLINE_INTERVALS:
            raise ValueError("Unsupported Binance kline interval.")

        candles = []
        cursor = start_time
        while cursor <= end_time and len(candles) < max_candles:
            page = self.klines(
                symbol=symbol,
                interval=interval,
                limit=min(page_limit, max_candles - len(candles)),
                start_time=cursor,
                end_time=end_time,
            )
            if not page:
                break
            new_page = [item for item in page if item.open_time >= cursor and item.open_time <= end_time]
            if not new_page:
                break
            if candles and new_page[0].open_time <= candles[-1].open_time:
                raise RuntimeError("Binance returned non-advancing historical candle data.")
            candles.extend(new_page)
            if len(page) < min(page_limit, max_candles - (len(candles) - len(new_page))):
                break
            next_cursor = new_page[-1].close_time + 1
            if next_cursor <= cursor:
                raise RuntimeError("Historical candle pagination did not advance.")
            cursor = next_cursor
        return candles
