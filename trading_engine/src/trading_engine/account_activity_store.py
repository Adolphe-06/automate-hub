"""Transactional SQLite persistence for normalized account activity pages."""
from __future__ import annotations

import json
import sqlite3
import uuid
from decimal import Decimal
from pathlib import Path
from trading_engine.ledger import REQUIRED_LEDGER_SOURCES
from trading_engine.account_activity import (
    AccountActivityBatch,
    AccountActivityRecord,
    ActivityImpact,
)


def _required_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value


def _cursor(value: object, name: str) -> str:
    # Provider cursors are opaque strings; never parse or increment them here.
    return _required_text(value, name)


def _record_payload(record: AccountActivityRecord) -> str:
    return json.dumps(
        {
            "source": record.source,
            "event_id": record.event_id,
            "event_time_ms": record.event_time_ms,
            "asset": record.asset,
            "amount": str(record.amount),
            "impact": record.impact.value,
            "source_type": record.source_type,
            "status": record.status,
            "reference": record.reference,
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _record_from_payload(payload: str) -> AccountActivityRecord:
    data = json.loads(payload)
    data["amount"] = Decimal(data["amount"])
    data["impact"] = ActivityImpact(data["impact"])
    return AccountActivityRecord(**data)


class AccountActivityStore:
    """Persist normalized pages and their opaque resume cursors atomically.

    A page and its cursor are committed in one transaction. A failed insert
    cannot advance the cursor. Exact replay is idempotent; reused event IDs
    with changed content are rejected. This store does not prove upstream
    endpoint coverage or mark any ledger source as complete.
    """

    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        self._memory_uri: str | None = None
        self._memory_anchor: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            # Keep one anchor connection alive so short-lived operation
            # connections share the same in-memory database.
            self._memory_uri = (
                f"file:account_activity_{uuid.uuid4().hex}?mode=memory&cache=shared"
            )
            self._memory_anchor = sqlite3.connect(
                self._memory_uri, uri=True, timeout=10
            )
        else:
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        if self._memory_uri is not None:
            connection = sqlite3.connect(
                self._memory_uri, uri=True, timeout=10
            )
        else:
            connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS account_activity_checkpoints (
                    source TEXT PRIMARY KEY,
                    next_cursor TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS account_activity_records (
                    source TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    event_time_ms INTEGER NOT NULL CHECK(event_time_ms >= 0),
                    asset TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY(source, event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_account_activity_time
                    ON account_activity_records(event_time_ms, source, event_id);
                CREATE TABLE IF NOT EXISTS account_activity_import_pages (
                    source TEXT NOT NULL,
                    expected_cursor TEXT NOT NULL,
                    next_cursor TEXT NOT NULL,
                    start_time_ms INTEGER NOT NULL,
                    end_time_ms INTEGER NOT NULL,
                    pages_exhausted INTEGER NOT NULL CHECK(pages_exhausted IN (0, 1)),
                    unclassified_activity_count INTEGER NOT NULL
                        CHECK(unclassified_activity_count >= 0),
                    page_fingerprint TEXT NOT NULL,
                    PRIMARY KEY(source, expected_cursor)
                );
                """
            )

    def initialize_source(self, source: str, starting_cursor: str) -> str:
        """Register a trusted provider cursor without overwriting an existing one."""
        source = _required_text(source, "source")
        if source not in REQUIRED_LEDGER_SOURCES:
            raise ValueError("Unknown account activity source.")
        starting_cursor = _cursor(starting_cursor, "starting_cursor")
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO account_activity_checkpoints(source, next_cursor) "
                "VALUES (?, ?)",
                (source, starting_cursor),
            )
            row = connection.execute(
                "SELECT next_cursor FROM account_activity_checkpoints WHERE source = ?",
                (source,),
            ).fetchone()
            return str(row["next_cursor"])

    def get_next_cursor(self, source: str) -> str | None:
        source = _required_text(source, "source")
        if source not in REQUIRED_LEDGER_SOURCES:
            raise ValueError("Unknown account activity source.")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT next_cursor FROM account_activity_checkpoints WHERE source = ?",
                (source,),
            ).fetchone()
        return str(row["next_cursor"]) if row else None

    @staticmethod
    def _fingerprint(batch: AccountActivityBatch, next_cursor: str) -> str:
        return json.dumps(
            {
                "source": batch.source,
                "start_time_ms": batch.start_time_ms,
                "end_time_ms": batch.end_time_ms,
                "pages_exhausted": batch.pages_exhausted,
                "unclassified_activity_count": batch.unclassified_activity_count,
                "next_cursor": next_cursor,
                "records": [_record_payload(item) for item in batch.records],
            },
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )

    def commit_page(
        self,
        batch: AccountActivityBatch,
        *,
        expected_cursor: str,
        next_cursor: str,
    ) -> str:
        """Atomically persist one validated page and advance its resume cursor.

        The batch may represent a non-final page. The exhausted flag is stored
        as evidence but never interpreted as proof that an endpoint supports
        complete history. The caller owns the provider-specific cursor.
        """
        if not isinstance(batch, AccountActivityBatch):
            raise ValueError("batch must be an AccountActivityBatch.")
        expected_cursor = _cursor(expected_cursor, "expected_cursor")
        next_cursor = _cursor(next_cursor, "next_cursor")
        if next_cursor == expected_cursor:
            raise ValueError("next_cursor must advance beyond expected_cursor.")
        fingerprint = self._fingerprint(batch, next_cursor)

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            checkpoint = connection.execute(
                "SELECT next_cursor FROM account_activity_checkpoints WHERE source = ?",
                (batch.source,),
            ).fetchone()
            if checkpoint is None:
                raise ValueError("Source checkpoint has not been initialized.")

            current_cursor = str(checkpoint["next_cursor"])
            if current_cursor != expected_cursor:
                # A retry after a successful commit is accepted only if the
                # exact page metadata and every record match persisted data.
                previous = connection.execute(
                    """
                    SELECT page_fingerprint FROM account_activity_import_pages
                    WHERE source = ? AND expected_cursor = ?
                    """,
                    (batch.source, expected_cursor),
                ).fetchone()
                if current_cursor == next_cursor and previous is not None and (
                    previous["page_fingerprint"] == fingerprint
                ):
                    return current_cursor
                raise ValueError("Checkpoint changed; reload it before committing this page.")

            for record in batch.records:
                payload = _record_payload(record)
                existing = connection.execute(
                    "SELECT payload_json FROM account_activity_records "
                    "WHERE source = ? AND event_id = ?",
                    (record.source, record.event_id),
                ).fetchone()
                if existing is not None:
                    if existing["payload_json"] != payload:
                        raise ValueError("Conflicting content for an existing activity event ID.")
                    # An event repeated on a later page is a duplicate provider
                    # record, not a new ledger entry; keep it idempotent.
                    continue
                connection.execute(
                    """
                    INSERT INTO account_activity_records
                        (source, event_id, event_time_ms, asset, payload_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (record.source, record.event_id, record.event_time_ms,
                     record.asset, payload),
                )

            connection.execute(
                """
                INSERT INTO account_activity_import_pages
                    (source, expected_cursor, next_cursor, start_time_ms,
                     end_time_ms, pages_exhausted, unclassified_activity_count,
                     page_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch.source, expected_cursor, next_cursor,
                    batch.start_time_ms, batch.end_time_ms,
                    int(batch.pages_exhausted),
                    batch.unclassified_activity_count, fingerprint,
                ),
            )
            connection.execute(
                "UPDATE account_activity_checkpoints SET next_cursor = ? WHERE source = ?",
                (next_cursor, batch.source),
            )
            return next_cursor

    def list_records(
        self,
        *,
        source: str | None = None,
        start_time_ms: int | None = None,
        end_time_ms: int | None = None,
    ) -> tuple[AccountActivityRecord, ...]:
        """Read normalized records in deterministic event-time order."""
        clauses: list[str] = []
        params: list[object] = []
        if source is not None:
            clauses.append("source = ?")
            params.append(_required_text(source, "source"))
        for name, value, operator in (
            ("start_time_ms", start_time_ms, ">="),
            ("end_time_ms", end_time_ms, "<="),
        ):
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError(f"{name} must be a non-negative integer.")
                clauses.append(f"event_time_ms {operator} ?")
                params.append(value)
        query = "SELECT payload_json FROM account_activity_records"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY event_time_ms, source, event_id"
        with self._connect() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return tuple(_record_from_payload(row["payload_json"]) for row in rows)

    def count_records(self, source: str | None = None) -> int:
        query = "SELECT COUNT(*) AS count FROM account_activity_records"
        params: tuple[object, ...] = ()
        if source is not None:
            query += " WHERE source = ?"
            params = (_required_text(source, "source"),)
        with self._connect() as connection:
            row = connection.execute(query, params).fetchone()
        return int(row["count"])

    def count_pages(self, source: str | None = None) -> int:
        query = "SELECT COUNT(*) AS count FROM account_activity_import_pages"
        params: tuple[object, ...] = ()
        if source is not None:
            query += " WHERE source = ?"
            params = (_required_text(source, "source"),)
        with self._connect() as connection:
            row = connection.execute(query, params).fetchone()
        return int(row["count"])
