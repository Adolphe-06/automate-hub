"""Safe, read-only preflight checks for Binance Spot Demo API access.

This module never places orders and never probes Wallet SAPI endpoints.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from trading_engine.config import DEMO_BASE_URL


@dataclass(frozen=True)
class DemoEndpointCheck:
    name: str
    endpoint: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class DemoApiVerificationReport:
    base_url: str
    checks: tuple[DemoEndpointCheck, ...]

    @property
    def all_checks_passed(self) -> bool:
        return bool(self.checks) and all(item.passed for item in self.checks)

    @property
    def public_api_passed(self) -> bool:
        names = {"spot_ping", "spot_exchange_info"}
        found = {item.name for item in self.checks if item.passed}
        return names.issubset(found)

    @property
    def account_read_passed(self) -> bool:
        return any(item.name == "spot_account_read" and item.passed for item in self.checks)

    @property
    def trade_history_symbols_passed(self) -> tuple[str, ...]:
        return tuple(
            item.name.removeprefix("spot_my_trades:")
            for item in self.checks
            if item.name.startswith("spot_my_trades:") and item.passed
        )

    @property
    def trade_history_demo_verified(self) -> bool:
        return self.account_read_passed and bool(self.trade_history_symbols_passed)


def _check(name: str, endpoint: str, operation: Any, validator: Any) -> DemoEndpointCheck:
    try:
        result = operation()
        detail = validator(result)
        return DemoEndpointCheck(name, endpoint, True, detail)
    except Exception as exc:
        # Exception text can contain URLs or request details. Store only the
        # exception class, never request objects, headers, params, or payloads.
        return DemoEndpointCheck(name, endpoint, False, f"request_failed:{type(exc).__name__}")


def verify_spot_demo_read_api(
    client: Any,
    *,
    symbols: tuple[str, ...] = (),
) -> DemoApiVerificationReport:
    """Run bounded read-only Demo checks and return sanitized outcomes.

    Symbols must be explicitly supplied by the operator. Each trade-history
    probe requests at most one fill. No balances, trades, keys, or signatures
    are included in the returned report.
    """
    if not isinstance(symbols, tuple):
        raise ValueError("symbols must be a tuple of explicit Spot symbols.")
    normalized: list[str] = []
    for symbol in symbols:
        if not isinstance(symbol, str) or not symbol.strip() or not symbol.strip().isalnum():
            raise ValueError("Every symbol must contain only letters and digits.")
        value = symbol.strip().upper()
        if value in normalized:
            raise ValueError("Duplicate symbols are not allowed.")
        normalized.append(value)

    settings = getattr(client, "settings", None)
    base_url = getattr(settings, "base_url", None)
    if base_url != DEMO_BASE_URL:
        raise ValueError("Read verification is restricted to the official Spot Demo host.")
    checks: list[DemoEndpointCheck] = []

    checks.append(_check(
        "spot_ping",
        "/api/v3/ping",
        client.ping,
        lambda payload: "connectivity_ok" if isinstance(payload, dict) else
            (_ for _ in ()).throw(ValueError("invalid_ping_payload")),
    ))
    checks.append(_check(
        "spot_exchange_info",
        "/api/v3/exchangeInfo",
        client.exchange_info_all,
        lambda payload: (
            f"symbols_metadata_count:{len(payload['symbols'])}"
            if isinstance(payload, dict) and isinstance(payload.get("symbols"), list)
            else (_ for _ in ()).throw(ValueError("invalid_exchange_info"))
        ),
    ))
    checks.append(_check(
        "spot_account_read",
        "/api/v3/account",
        client.account_read_only,
        lambda payload: (
            f"balance_rows:{len(payload['balances'])}"
            if isinstance(payload, dict) and isinstance(payload.get("balances"), list)
            else (_ for _ in ()).throw(ValueError("invalid_account_payload"))
        ),
    ))

    for symbol in normalized:
        checks.append(_check(
            f"spot_my_trades:{symbol}",
            "/api/v3/myTrades",
            lambda selected=symbol: client.my_trades_read_only(selected, limit=1),
            lambda payload: (
                f"sample_rows:{len(payload)}"
                if isinstance(payload, list) and all(isinstance(row, dict) for row in payload)
                else (_ for _ in ()).throw(ValueError("invalid_trade_history_payload"))
            ),
        ))

    return DemoApiVerificationReport(base_url, tuple(checks))
