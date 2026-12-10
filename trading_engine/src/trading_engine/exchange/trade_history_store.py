"""Persistent, idempotent SQLite storage for imported Spot trade fills."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from trading_engine.exchange.trade_import import SpotTradeImportBatch
from trading_engine.trade_ledger import SpotTradeFill


def _symbol(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("symbol must be a string.")
    normalized = value.strip().upper()
    if not normalized or not normalized.isalnum():
        raise ValueError("symbol must contain only letters and digits.")
    return normalized


def _fill_payload(fill: SpotTradeFill) -> str:
    data = asdict(fill)
    for key in ("price", "quantity", "quote_quantity", "commission"):
        data[key] = str(data[key])
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


class SpotTradeHistoryStore:
    """Local durable store. A checkpoint advances only with a complete import."""

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS spot_trade_checkpoints (
                    symbol TEXT PRIMARY KEY,
                    next_trade_id INTEGER NOT NULL CHECK(next_trade_id >= 0)
                );
                CREATE TABLE IF NOT EXISTS spot_trade_fills (
                    symbol TEXT NOT NULL,
                    trade_id INTEGER NOT NULL CHECK(trade_id >= 0),
                    order_id INTEGER NOT NULL CHECK(order_id >= 0),
                    timestamp_ms INTEGER NOT NULL CHECK(timestamp_ms >= 0),
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY(symbol, trade_id)
                );
                CREATE INDEX IF NOT EXISTS idx_spot_trade_fills_time
                    ON spot_trade_fills(timestamp_ms, symbol, trade_id);
                """
            )

    def initialize_symbol(self, symbol: str, starting_trade_id: int) -> int:
        """Register a trusted starting ID; never overwrite an existing checkpoint."""
        symbol = _symbol(symbol)
        if (isinstance(starting_trade_id, bool)
                or not isinstance(starting_trade_id, int)
                or starting_trade_id < 0):
            raise ValueError("starting_trade_id must be a non-negative integer.")
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO spot_trade_checkpoints(symbol, next_trade_id) VALUES (?, ?)",
                (symbol, starting_trade_id),
            )
            row = connection.execute(
                "SELECT next_trade_id FROM spot_trade_checkpoints WHERE symbol = ?",
                (symbol,),
            ).fetchone()
            return int(row["next_trade_id"])

    def get_next_trade_id(self, symbol: str) -> int | None:
        symbol = _symbol(symbol)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT next_trade_id FROM spot_trade_checkpoints WHERE symbol = ?",
                (symbol,),
            ).fetchone()
        return int(row["next_trade_id"]) if row else None

    def commit_symbol_import(
        self,
        symbol: str,
        *,
        expected_start_id: int,
        fills: tuple[SpotTradeFill, ...],
        complete_from_start_id: bool,
    ) -> int:
        """Atomically insert idempotent fills and advance checkpoint after success.

        Replaying an already committed identical batch is safe. Reusing a trade ID with changed
        content is a hard conflict and rolls back the entire transaction.
        """
        symbol = _symbol(symbol)
        if complete_from_start_id is not True:
            raise ValueError("Incomplete imports cannot be committed.")
        if (isinstance(expected_start_id, bool)
                or not isinstance(expected_start_id, int)
                or expected_start_id < 0):
            raise ValueError("expected_start_id must be a non-negative integer.")
        if not isinstance(fills, tuple):
            raise ValueError("fills must be a tuple of normalized SpotTradeFill.")
        seen_ids: set[int] = set()
        previous_id = -1
        for fill in fills:
            if not isinstance(fill, SpotTradeFill) or fill.symbol != symbol:
                raise ValueError("Every fill must be a normalized fill for this symbol.")
            if fill.trade_id < expected_start_id:
                raise ValueError("A fill precedes the expected starting ID.")
            if fill.trade_id in seen_ids or fill.trade_id <= previous_id:
                raise ValueError("Trade IDs in a batch must be unique and increasing.")
            seen_ids.add(fill.trade_id)
            previous_id = fill.trade_id

        with self._connect() as connection:
            row = connection.execute(
                "SELECT next_trade_id FROM spot_trade_checkpoints WHERE symbol = ?",
                (symbol,),
            ).fetchone()
            if row is None:
                raise ValueError("Symbol checkpoint has not been initialized.")
            current = int(row["next_trade_id"])
            if current != expected_start_id:
                # Permit a byte-for-byte replay of an already committed batch,
                # but never accept stale input that would add or alter records.
                if fills and all(fill.trade_id < current for fill in fills):
                    for fill in fills:
                        existing = connection.execute(
                            "SELECT payload_json FROM spot_trade_fills "
                            "WHERE symbol = ? AND trade_id = ?",
                            (symbol, fill.trade_id),
                        ).fetchone()
                        if existing is None or existing["payload_json"] != _fill_payload(fill):
                            raise ValueError("Conflicting or unknown record in stale import.")
                    return current
                raise ValueError("Checkpoint changed; reload it before importing.")

            max_id = current - 1
            for fill in fills:
                payload = _fill_payload(fill)
                existing = connection.execute(
                    "SELECT payload_json FROM spot_trade_fills WHERE symbol = ? AND trade_id = ?",
                    (symbol, fill.trade_id),
                ).fetchone()
                if existing is not None:
                    if existing["payload_json"] != payload:
                        raise ValueError("Conflicting content for an existing trade ID.")
                else:
                    connection.execute(
                        """
                        INSERT INTO spot_trade_fills
                            (symbol, trade_id, order_id, timestamp_ms, payload_json)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (symbol, fill.trade_id, fill.order_id, fill.timestamp_ms, payload),
                    )
                max_id = max(max_id, fill.trade_id)

            next_id = max_id + 1 if fills else current
            connection.execute(
                "UPDATE spot_trade_checkpoints SET next_trade_id = ? WHERE symbol = ?",
                (next_id, symbol),
            )
            return next_id

    def commit_import_batch(self, batch: SpotTradeImportBatch) -> dict[str, int]:
        """Persist successful symbol results; failed symbols never advance."""
        if not isinstance(batch, SpotTradeImportBatch):
            raise ValueError("batch must be a SpotTradeImportBatch.")
        committed: dict[str, int] = {}
        for item in batch.symbols:
            if not item.complete_from_start_id:
                continue
            committed[item.symbol] = self.commit_symbol_import(
                item.symbol,
                expected_start_id=item.starting_trade_id,
                fills=item.fills,
                complete_from_start_id=item.complete_from_start_id,
            )
        return committed

    def list_fills(self, symbol: str | None = None) -> tuple[SpotTradeFill, ...]:
        """Return normalized stored fills in deterministic chronological order."""
        query = (
            "SELECT payload_json FROM spot_trade_fills ORDER BY timestamp_ms, symbol, trade_id"
        )
        params: tuple[object, ...] = ()
        if symbol is not None:
            query = (
                "SELECT payload_json FROM spot_trade_fills WHERE symbol = ? "
                "ORDER BY timestamp_ms, symbol, trade_id"
            )
            params = (_symbol(symbol),)
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        result: list[SpotTradeFill] = []
        for row in rows:
            data = json.loads(row["payload_json"])
            for key in ("price", "quantity", "quote_quantity", "commission"):
                data[key] = Decimal(data[key])
            result.append(SpotTradeFill(**data))
        return tuple(result)

    def count_fills(self, symbol: str | None = None) -> int:
        query = "SELECT COUNT(*) AS count FROM spot_trade_fills"
        params: tuple[object, ...] = ()
        if symbol is not None:
            query += " WHERE symbol = ?"
            params = (_symbol(symbol),)
        with self._connect() as connection:
            row = connection.execute(query, params).fetchone()
        return int(row["count"])
