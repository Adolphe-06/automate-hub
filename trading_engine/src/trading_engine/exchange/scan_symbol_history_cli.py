"""Bounded, resumable discovery and import of current Spot Demo symbol history."""
from __future__ import annotations

import argparse
import os
import sys

from trading_engine.config import Settings
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient
from trading_engine.exchange.sync_trade_history import sync_known_symbol_trade_history
from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore
from trading_engine.symbol_scan_store import SpotSymbolScanStore


def discover_active_spot_symbols(exchange_info: object) -> tuple[str, ...]:
    if not isinstance(exchange_info, dict) or not isinstance(exchange_info.get("symbols"), list):
        raise ValueError("Invalid exchange metadata.")
    found: set[str] = set()
    for item in exchange_info["symbols"]:
        if not isinstance(item, dict):
            raise ValueError("Invalid symbol metadata.")
        if item.get("status") != "TRADING" or item.get("isSpotTradingAllowed") is not True:
            continue
        symbol = item.get("symbol")
        if not isinstance(symbol, str) or not symbol.isalnum():
            raise ValueError("Invalid active Spot symbol.")
        normalized = symbol.upper()
        if normalized in found:
            raise ValueError("Duplicate active Spot symbol in exchange metadata.")
        found.add(normalized)
    if not found:
        raise ValueError("Exchange metadata contains no active Spot symbols.")
    return tuple(sorted(found))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Scan current active Spot Demo symbols in bounded, resumable batches."
    )
    parser.add_argument(
        "--database",
        default=os.getenv("SPOT_TRADE_HISTORY_DB", "data/spot_trade_history.sqlite3"),
    )
    parser.add_argument(
        "--max-symbols-per-run", type=int, default=10,
        help="Maximum per-symbol history requests in this run (1-100; default 10).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not 1 <= args.max_symbols_per_run <= 100:
        print("--max-symbols-per-run must be between 1 and 100.", file=sys.stderr)
        return 2
    try:
        settings = Settings.from_env()
        if not settings.api_key or not settings.api_secret:
            print("Missing BINANCE_API_KEY or BINANCE_API_SECRET.", file=sys.stderr)
            return 2
        client = BinanceSpotDemoClient(settings)
        history_store = SpotTradeHistoryStore(args.database)
        scan_store = SpotSymbolScanStore(args.database)

        symbols = discover_active_spot_symbols(client.exchange_info_all())
        added = scan_store.register_symbols(list(symbols))
        pending = scan_store.pending_symbols(args.max_symbols_per_run)
        failures = 0
        imported = 0

        for symbol in pending:
            history_store.initialize_symbol(symbol, 0)
            report = sync_known_symbol_trade_history(client, history_store, [symbol])
            result = report.symbols[0]
            if result.status != "synchronized":
                failures += 1
                continue
            scan_store.mark_scanned(symbol, result.imported_count)
            imported += result.imported_count

        total, scanned = scan_store.counts()
    except (ValueError, RuntimeError):
        print(
            "Symbol scan could not be completed. Check the Spot Demo read permission "
            "and local SQLite database; sensitive request details were hidden.",
            file=sys.stderr,
        )
        return 2
    except Exception:
        print("Symbol scan failed; sensitive request details were hidden.", file=sys.stderr)
        return 2

    print("Host: https://demo-api.binance.com")
    print(f"Current active Spot symbols discovered: {len(symbols)}")
    print(f"New symbols registered: {added}")
    print(f"Symbols attempted this run: {len(pending)}")
    print(f"Symbols scanned successfully (cumulative): {scanned}/{total}")
    print(f"New trade fills imported this run: {imported}")
    print(f"Symbols requiring retry: {failures}")
    print("Current-listed-symbol scan: " + ("COMPLETE" if scanned == total else "IN PROGRESS"))
    print("Historical/delisted symbols: NOT COVERED")
    print("All-account symbol coverage: NOT CERTIFIED")
    print("Wallet deposits/withdrawals/transfers/rewards: NOT IMPORTED")
    print("Mode: READ ONLY — no orders placed")
    return 3 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
