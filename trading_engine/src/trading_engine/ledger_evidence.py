"""Evidence-based assembly of Spot ledger coverage.

This module does not fetch Binance account movements. It prevents callers from
turning a collection of optimistic booleans into a complete ledger: every
required source needs interval-matched, validated, exhausted evidence, and
symbol coverage needs its own explicit evidence object.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from trading_engine.ledger import LedgerReconciliation, REQUIRED_LEDGER_SOURCES
from trading_engine.account_activity_capabilities import (
    AccountActivityCapability,
    default_account_activity_capabilities,
    demo_verified_sources,
)


@dataclass(frozen=True)
class SourceCoverageEvidence:
    source: str
    start_time_ms: int
    end_time_ms: int
    supported: bool
    pages_exhausted: bool
    records_validated: bool
    record_count: int
    error_code: str | None = None

    def __post_init__(self) -> None:
        if self.source not in REQUIRED_LEDGER_SOURCES:
            raise ValueError("Unknown ledger source.")
        for name, value in (("start_time_ms", self.start_time_ms),
                            ("end_time_ms", self.end_time_ms),
                            ("record_count", self.record_count)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer.")
        if self.end_time_ms < self.start_time_ms:
            raise ValueError("Evidence end must not precede its start.")
        for name, value in (("supported", self.supported),
                            ("pages_exhausted", self.pages_exhausted),
                            ("records_validated", self.records_validated)):
            if not isinstance(value, bool):
                raise ValueError(f"{name} must be a boolean.")
        if self.error_code is not None and (
            not isinstance(self.error_code, str) or not self.error_code.strip()
        ):
            raise ValueError("error_code must be a non-empty string or None.")

    @property
    def complete(self) -> bool:
        return (
            self.supported
            and self.pages_exhausted
            and self.records_validated
            and self.error_code is None
        )


@dataclass(frozen=True)
class SymbolCoverageEvidence:
    """Evidence that every traded symbol in the interval has been enumerated."""

    start_time_ms: int
    end_time_ms: int
    inventory_complete: bool
    all_discovered_symbols_imported: bool
    historical_inventory_method: str
    error_code: str | None = None

    def __post_init__(self) -> None:
        if (isinstance(self.start_time_ms, bool) or not isinstance(self.start_time_ms, int)
                or self.start_time_ms < 0):
            raise ValueError("start_time_ms must be a non-negative integer.")
        if (isinstance(self.end_time_ms, bool) or not isinstance(self.end_time_ms, int)
                or self.end_time_ms < self.start_time_ms):
            raise ValueError("end_time_ms must be an integer not before start_time_ms.")
        if not isinstance(self.inventory_complete, bool) or not isinstance(
            self.all_discovered_symbols_imported, bool
        ):
            raise ValueError("Symbol coverage flags must be booleans.")
        if not isinstance(self.historical_inventory_method, str) or not self.historical_inventory_method.strip():
            raise ValueError("A description of the historical inventory method is required.")
        if self.error_code is not None and (
            not isinstance(self.error_code, str) or not self.error_code.strip()
        ):
            raise ValueError("error_code must be a non-empty string or None.")

    @property
    def complete(self) -> bool:
        return (
            self.inventory_complete
            and self.all_discovered_symbols_imported
            and self.error_code is None
        )


def build_ledger_reconciliation(
    *,
    start_time_ms: int,
    end_time_ms: int,
    source_evidence: Iterable[SourceCoverageEvidence],
    symbol_evidence: SymbolCoverageEvidence,
    unclassified_activity_count: int = 0,
    capabilities: tuple[AccountActivityCapability, ...] | None = None,
) -> LedgerReconciliation:
    """Build fail-closed reconciliation from explicit per-source evidence."""
    if isinstance(start_time_ms, bool) or not isinstance(start_time_ms, int) or start_time_ms < 0:
        raise ValueError("start_time_ms must be a non-negative integer.")
    if isinstance(end_time_ms, bool) or not isinstance(end_time_ms, int) or end_time_ms < start_time_ms:
        raise ValueError("end_time_ms must be an integer not before start_time_ms.")
    if not isinstance(symbol_evidence, SymbolCoverageEvidence):
        raise ValueError("symbol_evidence must be SymbolCoverageEvidence.")
    if (symbol_evidence.start_time_ms, symbol_evidence.end_time_ms) != (start_time_ms, end_time_ms):
        raise ValueError("Symbol evidence interval must exactly match the ledger interval.")
    if (isinstance(unclassified_activity_count, bool)
            or not isinstance(unclassified_activity_count, int)
            or unclassified_activity_count < 0):
        raise ValueError("unclassified_activity_count must be a non-negative integer.")

    selected_capabilities = (
        default_account_activity_capabilities() if capabilities is None else capabilities
    )
    verified_sources = demo_verified_sources(selected_capabilities)

    evidence_by_source: dict[str, SourceCoverageEvidence] = {}
    for evidence in source_evidence:
        if not isinstance(evidence, SourceCoverageEvidence):
            raise ValueError("Every source item must be SourceCoverageEvidence.")
        if evidence.source in evidence_by_source:
            raise ValueError("Duplicate source coverage evidence.")
        if (evidence.start_time_ms, evidence.end_time_ms) != (start_time_ms, end_time_ms):
            raise ValueError("Every source evidence interval must exactly match the ledger interval.")
        evidence_by_source[evidence.source] = evidence

    statuses = {
        source: (
            evidence_by_source[source].complete and source in verified_sources
            if source in evidence_by_source else False
        )
        for source in REQUIRED_LEDGER_SOURCES
    }
    pagination_complete = all(statuses.values())
    return LedgerReconciliation(
        start_time_ms=start_time_ms,
        end_time_ms=end_time_ms,
        source_complete=statuses,
        pagination_complete=pagination_complete,
        all_symbols_covered=symbol_evidence.complete,
        unclassified_activity_count=unclassified_activity_count,
    )
