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

from trading_engine.config import DEMO_BASE_URL, Settings


class BinanceSpotDemoClient:
    def __init__(self, settings: Settings, timeout: float = 10.0):
        if settings.base_url != DEMO_BASE_URL:
            raise ValueError("This client is restricted to Binance Spot Demo.")
        if timeout <= 0:
            raise ValueError("timeout must be positive.")
        self.settings = settings
        self.timeout = timeout
        self.session = requests.Session()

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

    def exchange_info_all(self) -> dict:
        """Read Spot exchange metadata for deterministic local symbol discovery."""
        response = self.session.get(
            self._url("/api/v3/exchangeInfo"), timeout=self.timeout
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("symbols"), list):
            raise RuntimeError("Binance returned invalid exchange metadata.")
        return payload

    def ticker_price(self, symbol: str) -> dict:
        response = self.session.get(
            self._url("/api/v3/ticker/price"), params={"symbol": symbol.upper()}, timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()

    def _signed_get(self, path: str, params: dict[str, object]) -> object:
        """Perform a signed USER_DATA GET without exposing signing material.

        Do not log the URL, params, request exception, API key, or signature.
        Binance requires the signature in the query string for this REST flow.
        """
        if not self.settings.api_key or not self.settings.api_secret:
            raise RuntimeError("BINANCE_API_KEY and BINANCE_API_SECRET are required for account reads.")
        signed_params = dict(params)
        signed_params["timestamp"] = int(time.time() * 1000)
        query = urlencode(signed_params)
        signature = hmac.new(
            self.settings.api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        try:
            response = self.session.get(
                self._url(path),
                params=f"{query}&signature={signature}",
                headers={"X-MBX-APIKEY": self.settings.api_key},
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as exc:
            # Never stringify the exception: it may contain the signed URL.
            failed_response = exc.response
            status = getattr(failed_response, "status_code", None)
            detail = f"HTTP {status}" if isinstance(status, int) else "HTTP error"
            try:
                error_payload = failed_response.json()
            except (AttributeError, ValueError, TypeError):
                error_payload = None
            if isinstance(error_payload, dict):
                code = error_payload.get("code")
                message = error_payload.get("msg")
                if isinstance(code, (int, str)) and not isinstance(code, bool):
                    detail += f"; Binance code {str(code)[:32]}"
                if isinstance(message, str):
                    # Keep only a short, single-line provider message and redact
                    # any credential/signature material defensively.
                    safe_message = " ".join(message.split())[:200]
                    for secret_value in (self.settings.api_key, self.settings.api_secret, signature):
                        if secret_value:
                            safe_message = safe_message.replace(secret_value, "[REDACTED]")
                    detail += f"; message: {safe_message}"
            raise RuntimeError(f"Binance Demo account read failed ({detail}).") from None
        except requests.Timeout:
            raise RuntimeError("Binance Demo account read timed out; no HTTP response was received.") from None
        except requests.ConnectionError:
            raise RuntimeError("Binance Demo account connection failed; no HTTP response was received.") from None
        except requests.RequestException as exc:
            # Report only the exception class, never its text or request URL.
            raise RuntimeError(
                f"Binance Demo account read failed ({type(exc).__name__}); request details were redacted."
            ) from None

    @staticmethod
    def _validate_recv_window(recv_window: int) -> None:
        if isinstance(recv_window, bool) or not isinstance(recv_window, int):
            raise ValueError("recv_window must be an integer.")
        if not 1 <= recv_window <= 5000:
            raise ValueError("recv_window must be between 1 and 5000 milliseconds.")

    def account_read_only(self, recv_window: int = 5000) -> dict:
        """Read Spot account balances; this does not estimate total quote equity."""
        self._validate_recv_window(recv_window)
        payload = self._signed_get(
            "/api/v3/account",
            {"recvWindow": recv_window, "omitZeroBalances": "true"},
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("balances"), list):
            raise RuntimeError("Binance returned an invalid account payload.")
        return payload

    def discover_current_asset_symbols(self, quote_asset: str = "USDT"):
        """Discover active quote pairs for currently held Spot Demo assets only.

        This is not a complete historical symbol inventory. Assets already
        sold in full are absent from current balances and remain uncovered.
        """
        from trading_engine.symbol_discovery import discover_held_asset_usdt_symbols

        account = self.account_read_only()
        exchange_info = self.exchange_info_all()
        return discover_held_asset_usdt_symbols(
            account, exchange_info, quote_asset=quote_asset
        )

    def my_trades_read_only(
        self,
        symbol: str,
        *,
        start_time: int | None = None,
        end_time: int | None = None,
        limit: int = 500,
        recv_window: int = 5000,
    ) -> list[dict]:
        """Read fills for one symbol only; this is not a complete account-wide PnL."""
        normalized_symbol = symbol.strip().upper()
        if not normalized_symbol or not normalized_symbol.isalnum():
            raise ValueError("symbol must contain only letters and digits.")
        self._validate_recv_window(recv_window)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000.")
        for name, value in (("start_time", start_time), ("end_time", end_time)):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise ValueError(f"{name} must be a non-negative integer timestamp.")
        if start_time is not None and end_time is not None:
            if start_time > end_time or end_time - start_time > 86_400_000:
                raise ValueError("Trade history range must be ordered and no longer than 24 hours.")
        params: dict[str, object] = {
            "symbol": normalized_symbol,
            "limit": limit,
            "recvWindow": recv_window,
        }
        if start_time is not None:
            params["startTime"] = start_time
        if end_time is not None:
            params["endTime"] = end_time
        payload = self._signed_get("/api/v3/myTrades", params)
        if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
            raise RuntimeError("Binance returned an invalid trade-history payload.")
        return payload

    def historical_my_trades_read_only(
        self,
        symbol: str,
        *,
        from_id: int,
        max_trades: int = 5000,
        page_limit: int = 1000,
        recv_window: int = 5000,
    ) -> list[dict]:
        """Fetch a bounded forward history for one symbol using Binance trade IDs.

        The caller must supply a known starting trade ID. This method cannot
        discover the first-ever trade ID, and a bounded result is not proof of
        account-wide ledger completeness. It raises rather than silently
        truncating when max_trades would be exceeded.
        """
        normalized_symbol = symbol.strip().upper()
        if not normalized_symbol or not normalized_symbol.isalnum():
            raise ValueError("symbol must contain only letters and digits.")
        self._validate_recv_window(recv_window)
        if isinstance(from_id, bool) or not isinstance(from_id, int) or from_id < 0:
            raise ValueError("from_id must be a non-negative integer trade ID.")
        if isinstance(max_trades, bool) or not isinstance(max_trades, int) or not 1 <= max_trades <= 50_000:
            raise ValueError("max_trades must be between 1 and 50000.")
        if isinstance(page_limit, bool) or not isinstance(page_limit, int) or not 1 <= page_limit <= 1000:
            raise ValueError("page_limit must be between 1 and 1000.")

        trades: list[dict] = []
        cursor = from_id
        while True:
            remaining_probe = max_trades - len(trades) + 1
            request_limit = min(page_limit, remaining_probe)
            page = self._signed_get(
                "/api/v3/myTrades",
                {
                    "symbol": normalized_symbol,
                    "fromId": cursor,
                    "limit": request_limit,
                    "recvWindow": recv_window,
                },
            )
            if not isinstance(page, list) or any(not isinstance(item, dict) for item in page):
                raise RuntimeError("Binance returned an invalid trade-history payload.")
            if not page:
                return trades

            previous_id = cursor - 1
            for trade in page:
                trade_id = trade.get("id")
                if (isinstance(trade_id, bool) or not isinstance(trade_id, int)
                        or trade_id < cursor or trade_id <= previous_id):
                    raise RuntimeError("Trade history contains an invalid, duplicate, or unordered trade ID.")
                if trade.get("symbol") != normalized_symbol:
                    raise RuntimeError("Trade history returned a different symbol than requested.")
                previous_id = trade_id

            if len(trades) + len(page) > max_trades:
                raise RuntimeError("Trade history exceeded max_trades; completeness cannot be claimed.")
            trades.extend(page)
            if len(page) < request_limit:
                return trades
            cursor = page[-1]["id"] + 1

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
