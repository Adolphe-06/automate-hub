"""Read-only current Spot Demo account snapshot and conservative USDT valuation."""
from __future__ import annotations

import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from trading_engine.account_valuation import AccountValuation, value_spot_account
from trading_engine.symbol_discovery import discover_held_asset_usdt_symbols


@dataclass(frozen=True)
class SpotAccountSnapshot:
    fetched_at_ms: int
    quote_asset: str
    balance_rows: int
    priced_symbols: tuple[str, ...]
    unpriced_assets: tuple[str, ...]
    valuation: AccountValuation


def read_spot_account_snapshot(client: object, *, quote_asset: str = "USDT") -> SpotAccountSnapshot:
    """Read balances and current direct BASE/quote prices; never places orders.

    Only explicit exchange-listed direct pairs are used. No stablecoin parity,
    wrapped-asset parity, or inferred conversion path is assumed. Any held asset
    without a verified direct pair makes total equity unavailable.
    """
    quote = quote_asset.strip().upper()
    if not quote or not quote.isalnum():
        raise ValueError("quote_asset must be a non-empty alphanumeric symbol.")

    account = client.account_read_only()
    exchange_info = client.exchange_info_all()
    if not isinstance(account, dict) or not isinstance(account.get("balances"), list):
        raise RuntimeError("Binance returned an invalid Spot account payload.")

    discovery = discover_held_asset_usdt_symbols(
        account, exchange_info, quote_asset=quote
    )
    prices: dict[str, str] = {}
    for symbol in discovery.symbols:
        ticker = client.ticker_price(symbol)
        if not isinstance(ticker, dict) or ticker.get("symbol") != symbol:
            raise RuntimeError("Binance returned an invalid ticker response.")
        raw_price = ticker.get("price")
        if not isinstance(raw_price, str) or not raw_price.strip():
            raise RuntimeError("Binance returned a ticker without a decimal price.")
        try:
            price = Decimal(raw_price)
        except InvalidOperation:
            raise RuntimeError("Binance returned an invalid ticker price.") from None
        if not price.is_finite() or price <= 0:
            raise RuntimeError("Binance returned a non-positive or non-finite ticker price.")
        base_asset = symbol[:-len(quote)]
        if not base_asset or base_asset in prices:
            raise RuntimeError("Discovered ticker symbols are ambiguous.")
        prices[base_asset] = raw_price

    valuation = value_spot_account(account, prices, quote_asset=quote)
    return SpotAccountSnapshot(
        fetched_at_ms=int(time.time() * 1000),
        quote_asset=quote,
        balance_rows=len(account["balances"]),
        priced_symbols=discovery.symbols,
        unpriced_assets=valuation.unpriced_assets,
        valuation=valuation,
    )
