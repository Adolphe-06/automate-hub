"""Read-only, resumable Spot Demo trade-history import for explicitly selected symbols."""
from __future__ import annotations

import argparse
import os
import sys

from trading_engine.config import Settings
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient
from trading_engine.exchange.sync_trade_history import sync_known_symbol_trade_history
from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Import read-only Spot Demo fills from trade ID 0 for selected symbols; "
            "resume from local SQLite checkpoints on later runs."
        )
    )
    parser.add_argument(
        "--symbol", action="append", required=True, dest="symbols",
        help="Spot symbol to import, e.g. BTCUSDT. Repeat for each symbol.",
    )
    parser.add_argument(
        "--database",
        default=os.getenv("SPOT_TRADE_HISTORY_DB", "data/spot_trade_history.sqlite3"),
        help="SQLite history database (default: data/spot_trade_history.sqlite3).",
    )
    parser.add_argument("--max-trades-per-symbol", type=int, default=5000)
    parser.add_argument("--page-limit", type=int, default=1000)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = Settings.from_env()
        if not settings.api_key or not settings.api_secret:
            print("Missing BINANCE_API_KEY or BINANCE_API_SECRET.", file=sys.stderr)
            return 2
        store = SpotTradeHistoryStore(args.database)
        normalized: list[str] = []
        for raw in args.symbols:
            symbol = raw.strip().upper()
            if not symbol or not symbol.isalnum():
                print("Invalid symbol supplied; use letters and numbers only.", file=sys.stderr)
                return 2
            if symbol in normalized:
                print("Duplicate symbols are not allowed.", file=sys.stderr)
                return 2
            normalized.append(symbol)
        # Zero is the earliest trade-ID cursor requested by this importer.
        # Existing checkpoints are preserved and resumed, never reset.
        for symbol in normalized:
            store.initialize_symbol(symbol, 0)
        client = BinanceSpotDemoClient(settings)
        report = sync_known_symbol_trade_history(
            client,
            store,
            normalized,
            max_trades_per_symbol=args.max_trades_per_symbol,
            page_limit=args.page_limit,
        )
    except (ValueError, RuntimeError):
        print(
            "Trade-history import could not be completed. Check the selected "
            "symbols, Demo API read permission, and local history database.",
            file=sys.stderr,
        )
        return 2
    except Exception:
        print("Trade-history import failed; sensitive request details were hidden.", file=sys.stderr)
        return 2

    print(f"Requested symbols: {report.requested_symbol_count}")
    print(f"Synchronized symbols: {report.synchronized_symbol_count}")
    for item in report.symbols:
        print(
            f"{item.symbol}: {item.status}; imported={item.imported_count}; "
            f"next_trade_id={item.next_trade_id}"
        )
        if item.error_code:
            print(f"  reason: {item.error_code}")
    print("Requested-symbol history: " + (
        "COMPLETE FROM THE INITIAL TRADE-ID CURSOR"
        if report.complete_for_requested_symbols else "INCOMPLETE"
    ))
    print("All-account symbol coverage: NOT CERTIFIED")
    print("Wallet deposits/withdrawals/transfers/rewards: NOT IMPORTED")
    print("Mode: READ ONLY — no orders placed")
    return 0 if report.complete_for_requested_symbols else 3


if __name__ == "__main__":
    raise SystemExit(main())
