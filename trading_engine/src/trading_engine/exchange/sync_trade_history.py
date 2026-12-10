"""Checkpoint-driven, read-only synchronization of known Binance Spot trade history.

This coordinator deliberately synchronizes only caller-selected symbols whose
starting trade IDs are already stored. It never discovers a first-ever trade
ID or upgrades account-wide ledger coverage.
"""
from __future__ import annotations

from dataclasses import dataclass

from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore
from trading_engine.exchange.trade_import import TradeHistoryClient, import_spot_trade_history


@dataclass(frozen=True)
class SymbolSyncResult:
    symbol: str
    starting_trade_id: int | None
    next_trade_id: int | None
    imported_count: int
    status: str
    error_code: str | None = None


@dataclass(frozen=True)
class TradeHistorySyncReport:
    symbols: tuple[SymbolSyncResult, ...]
    requested_symbol_count: int
    synchronized_symbol_count: int
    failed_symbols: tuple[str, ...]
    account_wide_symbol_coverage_complete: bool = False
    account_wide_ledger_complete: bool = False

    @property
    def complete_for_requested_symbols(self) -> bool:
        return (
            self.requested_symbol_count > 0
            and self.synchronized_symbol_count == self.requested_symbol_count
            and not self.failed_symbols
        )


def sync_known_symbol_trade_history(
    client: TradeHistoryClient,
    store: SpotTradeHistoryStore,
    symbols: tuple[str, ...] | list[str],
    *,
    max_trades_per_symbol: int = 5000,
    page_limit: int = 1000,
) -> TradeHistorySyncReport:
    """Import and persist each selected symbol from its saved next-trade cursor.

    Each symbol commits independently. A failed symbol does not advance its
    checkpoint; successful symbols remain committed if a different symbol
    fails. The report never implies account-wide historical completeness.
    """
    if not isinstance(symbols, (tuple, list)) or not symbols:
        raise ValueError("symbols must be a non-empty tuple or list.")
    normalized: list[str] = []
    for raw in symbols:
        if not isinstance(raw, str):
            raise ValueError("Every symbol must be a string.")
        symbol = raw.strip().upper()
        if not symbol or not symbol.isalnum():
            raise ValueError("Every symbol must contain only letters and digits.")
        if symbol in normalized:
            raise ValueError("Duplicate symbols after normalization.")
        normalized.append(symbol)

    results: list[SymbolSyncResult] = []
    failed: list[str] = []
    for symbol in sorted(normalized):
        cursor = store.get_next_trade_id(symbol)
        if cursor is None:
            failed.append(symbol)
            results.append(SymbolSyncResult(
                symbol, None, None, 0, "failed", "checkpoint_not_initialized"
            ))
            continue

        batch = import_spot_trade_history(
            client,
            {symbol: cursor},
            max_trades_per_symbol=max_trades_per_symbol,
            page_limit=page_limit,
        )
        item = batch.symbols[0]
        if not item.complete_from_start_id:
            failed.append(symbol)
            results.append(SymbolSyncResult(
                symbol, cursor, cursor, 0, "failed", item.error_code
            ))
            continue

        try:
            next_cursor = store.commit_symbol_import(
                symbol,
                expected_start_id=cursor,
                fills=item.fills,
                complete_from_start_id=True,
            )
        except Exception:
            # Keep arbitrary database/provider exception text out of reports.
            failed.append(symbol)
            results.append(SymbolSyncResult(
                symbol, cursor, store.get_next_trade_id(symbol),
                0, "failed", "persistence_failed"
            ))
            continue

        results.append(SymbolSyncResult(
            symbol, cursor, next_cursor, len(item.fills), "synchronized"
        ))

    return TradeHistorySyncReport(
        symbols=tuple(results),
        requested_symbol_count=len(normalized),
        synchronized_symbol_count=sum(item.status == "synchronized" for item in results),
        failed_symbols=tuple(failed),
    )
