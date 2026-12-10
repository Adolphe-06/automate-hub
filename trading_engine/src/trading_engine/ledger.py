"""Explicit evidence contract for a complete Spot account activity ledger."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

REQUIRED_LEDGER_SOURCES = frozenset({
    "spot_deposits",
    "spot_withdrawals",
    "account_transfers",
    "rewards_and_distributions",
    "trade_history_all_symbols",
    "conversions_and_dust",
})


@dataclass(frozen=True)
class LedgerReconciliation:
    """Coverage assertions produced by an account-ledger importer.

    This object is not itself proof that Binance returned truthful data. It is
    an auditable contract: the importer must set a source to True only after
    retrieving the complete time range, exhausting pagination, and validating
    the returned records. Unknown or unsupported activity must remain
    unclassified and block PnL.
    """

    start_time_ms: int
    end_time_ms: int
    source_complete: Mapping[str, bool]
    pagination_complete: bool
    all_symbols_covered: bool
    unclassified_activity_count: int = 0

    def __post_init__(self) -> None:
        for name, value in (
            ("start_time_ms", self.start_time_ms),
            ("end_time_ms", self.end_time_ms),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer.")
        if self.end_time_ms < self.start_time_ms:
            raise ValueError("Ledger coverage end must not precede its start.")
        if not isinstance(self.source_complete, Mapping):
            raise ValueError("source_complete must be a mapping of source statuses.")
        if any(not isinstance(key, str) or not isinstance(value, bool)
               for key, value in self.source_complete.items()):
            raise ValueError("Every ledger source status must be a boolean.")
        if not isinstance(self.pagination_complete, bool):
            raise ValueError("pagination_complete must be a boolean.")
        if not isinstance(self.all_symbols_covered, bool):
            raise ValueError("all_symbols_covered must be a boolean.")
        if (isinstance(self.unclassified_activity_count, bool)
                or not isinstance(self.unclassified_activity_count, int)
                or self.unclassified_activity_count < 0):
            raise ValueError("unclassified_activity_count must be a non-negative integer.")

    @property
    def missing_sources(self) -> tuple[str, ...]:
        return tuple(sorted(
            source for source in REQUIRED_LEDGER_SOURCES
            if self.source_complete.get(source) is not True
        ))

    @property
    def complete(self) -> bool:
        return (
            not self.missing_sources
            and self.pagination_complete
            and self.all_symbols_covered
            and self.unclassified_activity_count == 0
        )

    @property
    def reason(self) -> str:
        problems = list(self.missing_sources)
        if not self.pagination_complete:
            problems.append("pagination_incomplete")
        if not self.all_symbols_covered:
            problems.append("symbol_coverage_incomplete")
        if self.unclassified_activity_count:
            problems.append("unclassified_activity")
        return "complete" if not problems else "incomplete: " + ", ".join(problems)
