"""Conservative discovery of USDT Spot pairs for currently held assets."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SpotSymbolDiscovery:
    quote_asset: str
    symbols: tuple[str, ...]
    unpriced_assets: tuple[str, ...]
    # Current balances cannot reveal assets traded and fully sold in the past.
    historical_symbol_coverage_complete: bool = False

    @property
    def complete_for_current_assets(self) -> bool:
        return not self.unpriced_assets


def discover_held_asset_usdt_symbols(
    account_payload: object,
    exchange_info_payload: object,
    *,
    quote_asset: str = "USDT",
) -> SpotSymbolDiscovery:
    """Find active direct BASE/USDT Spot pairs for non-zero account balances.

    This is a price/trade-history candidate list for assets held now. It is
    deliberately NOT described as a complete account trading-history list:
    balances omit assets that were previously traded and fully disposed.
    """
    quote = quote_asset.strip().upper()
    if not quote or not quote.isalnum():
        raise ValueError("quote_asset must contain only letters and digits.")
    if not isinstance(account_payload, dict) or not isinstance(account_payload.get("balances"), list):
        raise ValueError("account_payload must contain a balances list.")
    if not isinstance(exchange_info_payload, dict) or not isinstance(exchange_info_payload.get("symbols"), list):
        raise ValueError("exchange_info_payload must contain a symbols list.")

    held_assets: set[str] = set()
    for index, balance in enumerate(account_payload["balances"]):
        if not isinstance(balance, dict):
            raise ValueError(f"Balance {index} must be an object.")
        asset = balance.get("asset")
        if not isinstance(asset, str) or not asset.isalnum():
            raise ValueError(f"Balance {index} has an invalid asset.")
        free = _non_negative_decimal(balance.get("free"), f"Balance {index} free")
        locked = _non_negative_decimal(balance.get("locked"), f"Balance {index} locked")
        if free + locked > 0 and asset.upper() != quote:
            held_assets.add(asset.upper())

    candidates: dict[str, str] = {}
    for index, item in enumerate(exchange_info_payload["symbols"]):
        if not isinstance(item, dict):
            raise ValueError(f"Exchange symbol {index} must be an object.")
        symbol = item.get("symbol")
        base = item.get("baseAsset")
        quote_code = item.get("quoteAsset")
        status = item.get("status")
        if not all(isinstance(value, str) and value for value in (symbol, base, quote_code, status)):
            raise ValueError(f"Exchange symbol {index} is missing required fields.")
        if status == "TRADING" and quote_code.upper() == quote and base.upper() in held_assets:
            if not symbol.isalnum() or symbol.upper() != (base + quote_code).upper():
                raise ValueError(f"Exchange symbol {index} has inconsistent symbol metadata.")
            if symbol.upper() in candidates:
                raise ValueError("Exchange info contains duplicate symbols.")
            candidates[symbol.upper()] = base.upper()

    priced_assets = set(candidates.values())
    return SpotSymbolDiscovery(
        quote_asset=quote,
        symbols=tuple(sorted(candidates)),
        unpriced_assets=tuple(sorted(held_assets - priced_assets)),
        historical_symbol_coverage_complete=False,
    )


def _non_negative_decimal(value: Any, label: str):
    from decimal import Decimal, InvalidOperation

    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a decimal string.")
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"{label} is invalid.") from None
    if not parsed.is_finite() or parsed < 0:
        raise ValueError(f"{label} must be finite and non-negative.")
    return parsed
