"""Bounded, read-only import of Binance Spot trade history.

The importer never infers the first trade ID or a complete account-wide symbol
inventory. It reports coverage only for the explicitly requested symbols and
starting IDs supplied by the caller.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Protocol

from trading_engine.trade_ledger import SpotTradeFill, normalize_spot_trade_fills


class TradeHistoryClient(Protocol):
    def historical_my_trades_read_only(
        self,
        symbol: str,
        *,
        from_id: int,
        max_trades: int = 5000,
        page_limit: int = 1000,
        recv_window: int = 5000,
    ) -> list[dict]: ...


@dataclass(frozen=True)
class SymbolTradeImport:
    symbol: str
    starting_trade_id: int
    fills: tuple[SpotTradeFill, ...]
    complete_from_start_id: bool
    error_code: str | None = None


@dataclass(frozen=True)
class SpotTradeImportBatch:
    symbols: tuple[SymbolTradeImport, ...]
    fills: tuple[SpotTradeFill, ...]
    requested_symbol_count: int
    successful_symbol_count: int
    failed_symbols: tuple[str, ...]
    requested_symbol_history_complete: bool
    account_wide_symbol_coverage_complete: bool
    account_wide_ledger_complete: bool
    reason: str


def import_spot_trade_history(
    client: TradeHistoryClient,
    symbol_start_ids: Mapping[str, int],
    *,
    max_trades_per_symbol: int = 5000,
    page_limit: int = 1000,
) -> SpotTradeImportBatch:
    """Import fills from known per-symbol IDs; never claim full account coverage.

    A successful symbol means Binance's bounded pagination completed from the
    supplied ID at request time. It does not establish that the ID is the
    first-ever trade ID, that every historical symbol was supplied, or that
    deposits/transfers/rewards/conversions were imported.
    """
    if not isinstance(symbol_start_ids, Mapping) or not symbol_start_ids:
        raise ValueError("symbol_start_ids must be a non-empty mapping.")
    if (isinstance(max_trades_per_symbol, bool)
            or not isinstance(max_trades_per_symbol, int)
            or not 1 <= max_trades_per_symbol <= 50_000):
        raise ValueError("max_trades_per_symbol must be between 1 and 50000.")
    if (isinstance(page_limit, bool) or not isinstance(page_limit, int)
            or not 1 <= page_limit <= 1000):
        raise ValueError("page_limit must be between 1 and 1000.")

    normalized: dict[str, int] = {}
    for raw_symbol, start_id in symbol_start_ids.items():
        if not isinstance(raw_symbol, str):
            raise ValueError("Every symbol must be a string.")
        symbol = raw_symbol.strip().upper()
        if not symbol or not symbol.isalnum():
            raise ValueError("Every symbol must contain only letters and digits.")
        if symbol in normalized:
            raise ValueError("Duplicate symbols after normalization.")
        if isinstance(start_id, bool) or not isinstance(start_id, int) or start_id < 0:
            raise ValueError(f"Starting trade ID for {symbol} must be a non-negative integer.")
        normalized[symbol] = start_id

    results: list[SymbolTradeImport] = []
    all_fills: list[SpotTradeFill] = []
    failed: list[str] = []
    seen_keys: set[tuple[str, int]] = set()

    for symbol in sorted(normalized):
        start_id = normalized[symbol]
        try:
            raw_records = client.historical_my_trades_read_only(
                symbol,
                from_id=start_id,
                max_trades=max_trades_per_symbol,
                page_limit=page_limit,
            )
            fills = normalize_spot_trade_fills(raw_records, expected_symbol=symbol)
            if fills and fills[0].trade_id < start_id:
                raise ValueError("Imported trade precedes the requested starting ID.")
            for fill in fills:
                key = (fill.symbol, fill.trade_id)
                if key in seen_keys:
                    raise ValueError("Duplicate trade key across imported records.")
                seen_keys.add(key)
                all_fills.append(fill)
            results.append(SymbolTradeImport(
                symbol=symbol,
                starting_trade_id=start_id,
                fills=fills,
                complete_from_start_id=True,
            ))
        except Exception:
            # Do not copy arbitrary exception text: request exceptions may
            # contain URLs or signed query parameters.
            failed.append(symbol)
            results.append(SymbolTradeImport(
                symbol=symbol,
                starting_trade_id=start_id,
                fills=(),
                complete_from_start_id=False,
                error_code="request_or_validation_failed",
            ))

    all_fills.sort(key=lambda fill: (fill.timestamp_ms, fill.symbol, fill.trade_id))
    requested_complete = not failed
    return SpotTradeImportBatch(
        symbols=tuple(results),
        fills=tuple(all_fills),
        requested_symbol_count=len(normalized),
        successful_symbol_count=len(normalized) - len(failed),
        failed_symbols=tuple(failed),
        requested_symbol_history_complete=requested_complete,
        account_wide_symbol_coverage_complete=False,
        account_wide_ledger_complete=False,
        reason=(
            "requested_symbols_imported_from_supplied_start_ids; "
            "account_wide_coverage_not_established"
            if requested_complete
            else "one_or_more_symbol_imports_failed; account_wide_coverage_not_established"
        ),
    )
