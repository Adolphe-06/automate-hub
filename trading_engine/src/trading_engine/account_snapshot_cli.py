"""Print a conservative, read-only Binance Spot Demo account snapshot."""
from __future__ import annotations

import sys

from trading_engine.account_snapshot import read_spot_account_snapshot
from trading_engine.config import Settings
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient


def main() -> int:
    try:
        settings = Settings.from_env()
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    if not settings.api_key or not settings.api_secret:
        print("Missing BINANCE_API_KEY or BINANCE_API_SECRET.", file=sys.stderr)
        return 2

    client = BinanceSpotDemoClient(settings)
    try:
        snapshot = read_spot_account_snapshot(client, quote_asset="USDT")
    except (RuntimeError, ValueError) as exc:
        print(f"Snapshot failed: {exc}", file=sys.stderr)
        return 1

    print(f"Host: {settings.base_url}")
    print(f"Fetched at (UTC ms): {snapshot.fetched_at_ms}")
    print(f"Balance rows: {snapshot.balance_rows}")
    print(f"Priced direct pairs: {len(snapshot.priced_symbols)}")
    if snapshot.valuation.complete:
        print(f"Estimated Spot equity: {snapshot.valuation.equity_quote} {snapshot.quote_asset}")
    else:
        print("Estimated Spot equity: UNAVAILABLE (incomplete price coverage)")
        if snapshot.unpriced_assets:
            print("Unpriced assets: " + ", ".join(snapshot.unpriced_assets))
        print(snapshot.valuation.reason)
    print("Mode: READ ONLY — no orders placed")
    return 0 if snapshot.valuation.complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
