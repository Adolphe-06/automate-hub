"""Provider-neutral normalized account activity records.

Exchange adapters must map verified provider payloads into this canonical
shape. This module intentionally does not guess Binance SAPI response fields.
Amounts remain in their original asset; no implicit FX conversion is performed.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Iterable, Mapping

from trading_engine.ledger import REQUIRED_LEDGER_SOURCES


class ActivityImpact(str, Enum):
    EXTERNAL_INFLOW = "external_inflow"
    EXTERNAL_OUTFLOW = "external_outflow"
    INTERNAL_TRANSFER = "internal_transfer"
    INCOME = "income"
    FEE = "fee"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class AccountActivityRecord:
    source: str
    event_id: str
    event_time_ms: int
    asset: str
    amount: Decimal
    impact: ActivityImpact
    source_type: str
    status: str | None = None
    reference: str | None = None

    def __post_init__(self) -> None:
        if self.source not in REQUIRED_LEDGER_SOURCES:
            raise ValueError("Unknown account activity source.")
        for name, value in (("event_id", self.event_id), ("asset", self.asset),
                            ("source_type", self.source_type)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
        if isinstance(self.event_time_ms, bool) or not isinstance(self.event_time_ms, int) or self.event_time_ms < 0:
            raise ValueError("event_time_ms must be a non-negative integer.")
        if not isinstance(self.asset, str) or not self.asset.isalnum() or self.asset != self.asset.upper():
            raise ValueError("asset must be an uppercase alphanumeric asset code.")
        if isinstance(self.amount, bool) or not isinstance(self.amount, Decimal):
            raise ValueError("amount must be Decimal.")
        if not self.amount.is_finite() or self.amount <= 0:
            raise ValueError("amount must be finite and strictly positive.")
        if not isinstance(self.impact, ActivityImpact):
            raise ValueError("impact must be an ActivityImpact.")
        if self.status is not None and (not isinstance(self.status, str) or not self.status.strip()):
            raise ValueError("status must be a non-empty string or None.")
        if self.reference is not None and (not isinstance(self.reference, str) or not self.reference.strip()):
            raise ValueError("reference must be a non-empty string or None.")


@dataclass(frozen=True)
class AccountActivityBatch:
    source: str
    start_time_ms: int
    end_time_ms: int
    records: tuple[AccountActivityRecord, ...]
    pages_exhausted: bool
    unclassified_activity_count: int

    def __post_init__(self) -> None:
        if self.source not in REQUIRED_LEDGER_SOURCES:
            raise ValueError("Unknown account activity source.")
        if (isinstance(self.start_time_ms, bool) or not isinstance(self.start_time_ms, int)
                or self.start_time_ms < 0):
            raise ValueError("start_time_ms must be a non-negative integer.")
        if (isinstance(self.end_time_ms, bool) or not isinstance(self.end_time_ms, int)
                or self.end_time_ms < self.start_time_ms):
            raise ValueError("end_time_ms must not precede start_time_ms.")
        if not isinstance(self.records, tuple) or any(
            not isinstance(item, AccountActivityRecord) or item.source != self.source
            for item in self.records
        ):
            raise ValueError("records must be a tuple of records from this source.")
        if not isinstance(self.pages_exhausted, bool):
            raise ValueError("pages_exhausted must be a boolean.")
        if (isinstance(self.unclassified_activity_count, bool)
                or not isinstance(self.unclassified_activity_count, int)
                or self.unclassified_activity_count < 0):
            raise ValueError("unclassified_activity_count must be a non-negative integer.")
        if self.unclassified_activity_count != sum(
            item.impact is ActivityImpact.UNKNOWN for item in self.records
        ):
            raise ValueError("unclassified_activity_count must match UNKNOWN records.")
        if any(not self.start_time_ms <= item.event_time_ms <= self.end_time_ms for item in self.records):
            raise ValueError("Every activity record must fall inside the requested interval.")

    @property
    def records_validated(self) -> bool:
        return True

    @property
    def classified(self) -> bool:
        return self.unclassified_activity_count == 0


def _decimal_amount(value: object) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError("amount must be a positive decimal value.")
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("amount must be a positive decimal value.") from None
    if not amount.is_finite() or amount <= 0:
        raise ValueError("amount must be finite and strictly positive.")
    return amount


def normalize_account_activity_records(
    records: Iterable[Mapping[str, object]],
    *,
    expected_source: str,
    start_time_ms: int,
    end_time_ms: int,
    pages_exhausted: bool,
) -> AccountActivityBatch:
    """Normalize adapter-mapped rows; never interprets raw Binance payloads.

    Each row must already use the documented canonical keys. Unknown impact
    values are retained as UNKNOWN and block complete ledger reconciliation.
    """
    if expected_source not in REQUIRED_LEDGER_SOURCES:
        raise ValueError("Unknown expected account activity source.")
    if (isinstance(start_time_ms, bool) or not isinstance(start_time_ms, int)
            or start_time_ms < 0):
        raise ValueError("start_time_ms must be a non-negative integer.")
    if (isinstance(end_time_ms, bool) or not isinstance(end_time_ms, int)
            or end_time_ms < start_time_ms):
        raise ValueError("end_time_ms must not precede start_time_ms.")
    if not isinstance(pages_exhausted, bool):
        raise ValueError("pages_exhausted must be a boolean.")

    normalized: list[AccountActivityRecord] = []
    seen_ids: set[str] = set()
    for row in records:
        if not isinstance(row, Mapping):
            raise ValueError("Every adapter row must be a mapping.")
        if set(row) - {"source", "event_id", "event_time_ms", "asset", "amount",
                       "impact", "source_type", "status", "reference"}:
            raise ValueError("Adapter row contains unexpected fields.")
        if row.get("source") != expected_source:
            raise ValueError("Adapter row source does not match expected_source.")
        event_id = row.get("event_id")
        if not isinstance(event_id, str) or not event_id.strip() or event_id in seen_ids:
            raise ValueError("Activity event IDs must be non-empty and unique.")
        seen_ids.add(event_id)
        try:
            impact = ActivityImpact(row.get("impact"))
        except (ValueError, TypeError):
            impact = ActivityImpact.UNKNOWN
        record = AccountActivityRecord(
            source=expected_source,
            event_id=event_id,
            event_time_ms=row.get("event_time_ms"),  # type: ignore[arg-type]
            asset=row.get("asset"),  # type: ignore[arg-type]
            amount=_decimal_amount(row.get("amount")),
            impact=impact,
            source_type=row.get("source_type"),  # type: ignore[arg-type]
            status=row.get("status"),  # type: ignore[arg-type]
            reference=row.get("reference"),  # type: ignore[arg-type]
        )
        if not start_time_ms <= record.event_time_ms <= end_time_ms:
            raise ValueError("Activity record falls outside the requested interval.")
        normalized.append(record)

    normalized.sort(key=lambda item: (item.event_time_ms, item.event_id))
    result = tuple(normalized)
    return AccountActivityBatch(
        source=expected_source,
        start_time_ms=start_time_ms,
        end_time_ms=end_time_ms,
        records=result,
        pages_exhausted=pages_exhausted,
        unclassified_activity_count=sum(
            item.impact is ActivityImpact.UNKNOWN for item in result
        ),
    )
