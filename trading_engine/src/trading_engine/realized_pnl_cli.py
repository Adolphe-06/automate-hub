"""Read-only CLI to calculate FIFO realized PnL from the local Spot trade ledger."""
from __future__ import annotations

import argparse
import os
import sys

from trading_engine.config import Settings
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient
from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore
from trading_engine.realized_pnl import calculate_spot_realized_pnl_fifo


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Calculate FIFO realized PnL from locally stored Binance Spot Demo fills."
    )
    parser.add_argument(
        "--database",
        default=os.getenv("SPOT_TRADE_HISTORY_DB", "data/spot_trade_history.sqlite3"),
        help="SQLite history database (default: data/spot_trade_history.sqlite3).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        store = SpotTradeHistoryStore(args.database)
        fills = store.list_fills()
    except Exception:
        print("Could not read the local Spot trade-history database.", file=sys.stderr)
        return 2

    if not fills:
        print("No imported Spot trade fills found in the local database.")
        print("Import trade history before calculating realized PnL.")
        print("No PnL value has been generated.")
        return 0

    try:
        settings = Settings.from_env()
        client = BinanceSpotDemoClient(settings)
        exchange_info = client.exchange_info_all()
        entries = exchange_info.get("symbols") if isinstance(exchange_info, dict) else None
        if not isinstance(entries, list):
            raise ValueError("invalid exchange metadata")
        requested = {fill.symbol for fill in fills}
        symbol_assets: dict[str, tuple[str, str]] = {}
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("symbol") not in requested:
                continue
            symbol = entry.get("symbol")
            base = entry.get("baseAsset")
            quote = entry.get("quoteAsset")
            if isinstance(symbol, str) and isinstance(base, str) and isinstance(quote, str):
                symbol_assets[symbol] = (base, quote)
        if set(symbol_assets) != requested:
            raise ValueError("metadata does not cover every stored symbol")
        report = calculate_spot_realized_pnl_fifo(
            fills, symbol_assets=symbol_assets
        )
    except Exception:
        print(
            "Could not safely calculate PnL: Demo symbol metadata is unavailable "
            "or inconsistent. Stored history was not changed.",
            file=sys.stderr,
        )
        return 2

    print("Method: FIFO — realized PnL from locally stored Spot fills")
    print("Scope: supplied fills only; lifetime/account-wide history is not certified.")
    for item in report.symbols:
        print(
            f"{item.symbol}: realized PnL = {item.realized_pnl_quote} "
            f"{item.quote_asset}; open {item.base_asset} = {item.open_quantity}"
        )
        if item.issues:
            print("  Incomplete: " + ", ".join(item.issues))
    print(
        "Calculation status: "
        + ("COMPLETE FOR SUPPLIED FILLS" if report.calculation_complete else "INCOMPLETE")
    )
    print("Mode: READ ONLY — no orders placed; local database unchanged")
    return 0 if report.calculation_complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
