"""Conservative valuation of Binance Spot account balances in a quote asset."""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Mapping

@dataclass(frozen=True)
class AccountValuation:
    complete: bool
    quote_asset: str
    equity_quote: Decimal | None
    unpriced_assets: tuple[str, ...]
    reason: str

def _amount(value: object, field: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} is not a valid decimal amount.")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} is not a valid decimal amount.") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{field} must be finite and non-negative.")
    return amount

def value_spot_account(
    account_payload: Mapping[str, object],
    prices_in_quote: Mapping[str, object],
    *,
    quote_asset: str = "USDT",
) -> AccountValuation:
    """Value free + locked balances using explicit asset/quote prices.

    prices_in_quote maps asset symbols to quote units per asset. The quote
    asset itself is valued at 1. No stablecoin or wrapped-asset parity assumed.
    """
    quote = quote_asset.strip().upper()
    if not quote or not quote.isalnum():
        raise ValueError("quote_asset must be a non-empty alphanumeric symbol.")
    balances = account_payload.get("balances")
    if not isinstance(balances, list):
        return AccountValuation(False, quote, None, (), "Account balances are missing or malformed.")
    seen: set[str] = set()
    total = Decimal("0")
    unpriced: list[str] = []
    try:
        for index, entry in enumerate(balances):
            if not isinstance(entry, Mapping):
                raise ValueError(f"Balance entry {index} is malformed.")
            raw_asset = entry.get("asset")
            if not isinstance(raw_asset, str) or not raw_asset.strip():
                raise ValueError(f"Balance entry {index} has no valid asset symbol.")
            asset = raw_asset.strip().upper()
            if not asset.isalnum() or asset in seen:
                raise ValueError(f"Balance entry {index} has an invalid or duplicate asset.")
            seen.add(asset)
            free = _amount(entry.get("free"), f"{asset}.free")
            locked = _amount(entry.get("locked"), f"{asset}.locked")
            quantity = free + locked
            if quantity == 0:
                continue
            if asset == quote:
                price = Decimal("1")
            else:
                if asset not in prices_in_quote:
                    unpriced.append(asset)
                    continue
                price = _amount(prices_in_quote[asset], f"{asset}.quote_price")
                if price <= 0:
                    raise ValueError(f"{asset}.quote_price must be positive.")
            total += quantity * price
    except ValueError as exc:
        return AccountValuation(False, quote, None, tuple(sorted(set(unpriced))), str(exc))
    if unpriced:
        return AccountValuation(
            False, quote, None, tuple(sorted(unpriced)),
            "Some non-zero assets have no verified quote-currency price.",
        )
    return AccountValuation(True, quote, total, (), "All non-zero balances were valued.")
