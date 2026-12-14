"""Durable progress registry for bounded Spot symbol-history scans."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path


def _symbol(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("symbol must be a string.")
    normalized = value.strip().upper()
    if not normalized or not normalized.isalnum():
        raise ValueError("symbol must contain only letters and digits.")
    return normalized


class SpotSymbolScanStore:
    """Tracks scan progress and rotates failed symbols behind untouched symbols."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS spot_symbol_scan_state (
                    symbol TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK(status IN ('pending', 'scanned')),
                    imported_count INTEGER NOT NULL DEFAULT 0 CHECK(imported_count >= 0),
                    last_attempted_at REAL
                )
            """)
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(spot_symbol_scan_state)"
                ).fetchall()
            }
            if "last_attempted_at" not in columns:
                connection.execute(
                    "ALTER TABLE spot_symbol_scan_state ADD COLUMN last_attempted_at REAL"
                )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def register_symbols(self, symbols: tuple[str, ...] | list[str]) -> int:
        if not isinstance(symbols, (tuple, list)):
            raise ValueError("symbols must be a tuple or list.")
        normalized = [_symbol(item) for item in symbols]
        if len(set(normalized)) != len(normalized):
            raise ValueError("Duplicate symbols are not allowed.")
        with self._connect() as connection:
            before = connection.total_changes
            connection.executemany(
                "INSERT OR IGNORE INTO spot_symbol_scan_state(symbol, status) VALUES (?, 'pending')",
                [(item,) for item in normalized],
            )
            return connection.total_changes - before

    def pending_symbols(self, limit: int) -> tuple[str, ...]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT symbol FROM spot_symbol_scan_state "
                "WHERE status = 'pending' "
                "ORDER BY CASE WHEN last_attempted_at IS NULL THEN 0 ELSE 1 END, "
                "last_attempted_at, symbol LIMIT ?",
                (limit,),
            ).fetchall()
        return tuple(row["symbol"] for row in rows)

    def mark_attempted(self, symbol: str) -> None:
        symbol = _symbol(symbol)
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE spot_symbol_scan_state SET last_attempted_at = ? "
                "WHERE symbol = ? AND status = 'pending'",
                (time.time(), symbol),
            )
            if cursor.rowcount != 1:
                raise ValueError("Pending symbol has not been registered for scanning.")

    def mark_scanned(self, symbol: str, imported_count: int) -> None:
        symbol = _symbol(symbol)
        if (isinstance(imported_count, bool) or not isinstance(imported_count, int)
                or imported_count < 0):
            raise ValueError("imported_count must be a non-negative integer.")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE spot_symbol_scan_state "
                "SET status = 'scanned', imported_count = ?, last_attempted_at = ? "
                "WHERE symbol = ?",
                (imported_count, time.time(), symbol),
            )
            if cursor.rowcount != 1:
                raise ValueError("Symbol has not been registered for scanning.")

    def counts(self) -> tuple[int, int]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total, "
                "SUM(CASE WHEN status = 'scanned' THEN 1 ELSE 0 END) AS scanned "
                "FROM spot_symbol_scan_state"
            ).fetchone()
        return int(row["total"]), int(row["scanned"] or 0)
