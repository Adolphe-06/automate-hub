"""SQLite audit journal for reproducible adversarial debate runs.

Only structured research inputs and agent outputs are stored. Credentials are
never accepted as a dedicated field and sensitive-looking keys are redacted
recursively before JSON serialization.
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

from trading_engine.agents.orchestrator import DebateTranscript

_SENSITIVE_KEY = re.compile(
    r"(api[_-]?key|api[_-]?secret|secret|password|authorization|access[_-]?token)",
    re.IGNORECASE,
)


def _redact(value: object) -> object:
    if isinstance(value, Mapping):
        return {
            str(key): "[REDACTED]" if _SENSITIVE_KEY.search(str(key)) else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _json(value: object) -> str:
    return json.dumps(_redact(value), ensure_ascii=False, sort_keys=True, allow_nan=False)


class DebateAuditStore:
    """Persist debate runs and ordered events in a local SQLite database."""

    def __init__(self, database_path: str | Path):
        requested_path = str(database_path)
        self._use_uri = requested_path == ":memory:"
        self.database_path = (
            f"file:debate_audit_{id(self)}?mode=memory&cache=shared"
            if self._use_uri else requested_path
        )
        self._keeper = (
            sqlite3.connect(self.database_path, uri=True) if self._use_uri else None
        )
        if not self._use_uri:
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, uri=self._use_uri)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS debate_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    symbol TEXT,
                    interval TEXT,
                    market_snapshot_json TEXT NOT NULL,
                    verdict_json TEXT NOT NULL,
                    risk_veto INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS debate_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL REFERENCES debate_runs(id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL,
                    phase TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    UNIQUE(run_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS debate_agents (
                    run_id INTEGER NOT NULL REFERENCES debate_runs(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    provider TEXT,
                    model TEXT,
                    PRIMARY KEY(run_id, role)
                );
                CREATE TABLE IF NOT EXISTS decision_evaluations (
                    run_id INTEGER PRIMARY KEY REFERENCES debate_runs(id) ON DELETE CASCADE,
                    evaluated_at TEXT NOT NULL,
                    evaluation_json TEXT NOT NULL
                );
                """
            )

    def save_transcript(
        self,
        transcript: DebateTranscript,
        market_snapshot: Mapping[str, object],
        *,
        agent_metadata: Mapping[str, Mapping[str, str]] | None = None,
    ) -> int:
        """Atomically save the complete transcript; return its local run ID.

        agent_metadata may contain provider/model names only. Secret-like keys
        are redacted before persistence even if accidentally included.
        """
        verdict = asdict(transcript.verdict)
        symbol = market_snapshot.get("symbol")
        interval = market_snapshot.get("interval")
        events: list[tuple[str, str, object]] = []

        for item in transcript.proposals:
            events.append(("proposal", item.agent, asdict(item)))
        for item in transcript.critiques:
            events.append(("critique", item.critic, asdict(item)))
        for item in transcript.revisions:
            events.append(("revision", item.agent, asdict(item)))
        for item in transcript.tribunal_votes:
            events.append(("tribunal_vote", item.judge, asdict(item)))
        events.append(("risk_veto", "Risk Guardian", {"risk_veto": transcript.risk_veto}))
        events.append((
            "deterministic_risk_gate",
            "Local Risk Engine",
            {
                "approved": transcript.deterministic_risk_approved,
                "reason": transcript.deterministic_risk_reason,
            },
        ))
        events.append(("verdict", "Chief Judge", verdict))

        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO debate_runs
                    (created_at, symbol, interval, market_snapshot_json, verdict_json, risk_veto)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    str(symbol) if symbol is not None else None,
                    str(interval) if interval is not None else None,
                    _json(market_snapshot),
                    _json(verdict),
                    int(transcript.risk_veto),
                ),
            )
            run_id = int(cursor.lastrowid)
            for sequence, (phase, actor, payload) in enumerate(events, start=1):
                connection.execute(
                    """
                    INSERT INTO debate_events
                        (run_id, sequence, phase, actor, payload_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (run_id, sequence, phase, actor, _json(payload)),
                )
            for role, metadata in (agent_metadata or {}).items():
                safe = _redact(metadata)
                connection.execute(
                    """
                    INSERT INTO debate_agents (run_id, role, provider, model)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        role,
                        safe.get("provider") if isinstance(safe, dict) else None,
                        safe.get("model") if isinstance(safe, dict) else None,
                    ),
                )
        return run_id

    def get_run(self, run_id: int) -> dict[str, object] | None:
        """Return one run with ordered events and configured model identities."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM debate_runs WHERE id = ?", (run_id,)
            ).fetchone()
            if row is None:
                return None
            events = connection.execute(
                "SELECT sequence, phase, actor, payload_json FROM debate_events "
                "WHERE run_id = ? ORDER BY sequence",
                (run_id,),
            ).fetchall()
            agents = connection.execute(
                "SELECT role, provider, model FROM debate_agents WHERE run_id = ? ORDER BY role",
                (run_id,),
            ).fetchall()
            evaluation = connection.execute(
                "SELECT evaluated_at, evaluation_json FROM decision_evaluations WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        return {
            "id": row["id"],
            "created_at": row["created_at"],
            "symbol": row["symbol"],
            "interval": row["interval"],
            "market_snapshot": json.loads(row["market_snapshot_json"]),
            "verdict": json.loads(row["verdict_json"]),
            "risk_veto": bool(row["risk_veto"]),
            "events": [
                {
                    "sequence": item["sequence"],
                    "phase": item["phase"],
                    "actor": item["actor"],
                    "payload": json.loads(item["payload_json"]),
                }
                for item in events
            ],
            "agents": [dict(item) for item in agents],
            "evaluation": (
                {
                    "evaluated_at": evaluation["evaluated_at"],
                    "result": json.loads(evaluation["evaluation_json"]),
                }
                if evaluation is not None else None
            ),
        }

    def save_evaluation(self, run_id: int, evaluation: Mapping[str, object]) -> None:
        """Attach one final forward evaluation to a previously saved debate run."""
        with self._connect() as connection:
            exists = connection.execute(
                "SELECT 1 FROM debate_runs WHERE id = ?", (run_id,)
            ).fetchone()
            if exists is None:
                raise ValueError(f"Unknown debate run ID: {run_id}")
            connection.execute(
                """
                INSERT INTO decision_evaluations (run_id, evaluated_at, evaluation_json)
                VALUES (?, ?, ?)
                """,
                (run_id, datetime.now(timezone.utc).isoformat(), _json(evaluation)),
            )

    def list_runs(self, limit: int = 50) -> list[dict[str, object]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500.")
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, created_at, symbol, interval, verdict_json, risk_veto
                FROM debate_runs ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "symbol": row["symbol"],
                "interval": row["interval"],
                "verdict": json.loads(row["verdict_json"]),
                "risk_veto": bool(row["risk_veto"]),
            }
            for row in rows
        ]
