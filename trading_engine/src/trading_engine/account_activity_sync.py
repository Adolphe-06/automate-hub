"""Provider-neutral resumable account activity synchronization."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from trading_engine.account_activity import AccountActivityBatch
from trading_engine.account_activity_store import AccountActivityStore


class AccountActivityPageProvider(Protocol):
    """Adapter contract; implementations must use verified provider schemas."""

    def fetch_activity_page(
        self,
        *,
        source: str,
        start_time_ms: int,
        end_time_ms: int,
        cursor: str,
    ) -> tuple[AccountActivityBatch, str]:
        """Return one normalized page and the opaque cursor for the next page."""


@dataclass(frozen=True)
class AccountActivitySyncReport:
    source: str
    start_time_ms: int
    end_time_ms: int
    pages_committed: int
    records_seen: int
    records_stored: int
    next_cursor: str
    pages_exhausted: bool
    unclassified_activity_count: int
    page_limit_reached: bool

    @property
    def source_interval_complete(self) -> bool:
        return (
            self.pages_exhausted
            and not self.page_limit_reached
            and self.unclassified_activity_count == 0
        )


def sync_account_activity_source(
    provider: AccountActivityPageProvider,
    store: AccountActivityStore,
    *,
    source: str,
    start_time_ms: int,
    end_time_ms: int,
    max_pages: int = 100,
) -> AccountActivitySyncReport:
    """Fetch and atomically persist pages, resuming from the saved cursor.

    This reports only the requested source interval's pagination/classification
    state. It does not establish that the provider supports full history, that
    the initial cursor is the first-ever event, or that the source is verified
    on Binance Spot Demo.
    """
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source must be a non-empty string.")
    if (isinstance(start_time_ms, bool) or not isinstance(start_time_ms, int)
            or start_time_ms < 0):
        raise ValueError("start_time_ms must be a non-negative integer.")
    if (isinstance(end_time_ms, bool) or not isinstance(end_time_ms, int)
            or end_time_ms < start_time_ms):
        raise ValueError("end_time_ms must not precede start_time_ms.")
    if (isinstance(max_pages, bool) or not isinstance(max_pages, int)
            or not 1 <= max_pages <= 10_000):
        raise ValueError("max_pages must be an integer between 1 and 10000.")
    if not callable(getattr(provider, "fetch_activity_page", None)):
        raise ValueError("provider must implement fetch_activity_page.")
    cursor = store.get_next_cursor(source)
    if cursor is None:
        raise ValueError("Source checkpoint has not been initialized.")

    pages_committed = 0
    records_seen = 0
    records_stored_before = store.count_records(source)
    unclassified = 0
    exhausted = False

    while pages_committed < max_pages:
        batch, next_cursor = provider.fetch_activity_page(
            source=source,
            start_time_ms=start_time_ms,
            end_time_ms=end_time_ms,
            cursor=cursor,
        )
        if not isinstance(batch, AccountActivityBatch):
            raise ValueError("Provider must return a normalized AccountActivityBatch.")
        if (
            batch.source != source
            or batch.start_time_ms != start_time_ms
            or batch.end_time_ms != end_time_ms
        ):
            raise ValueError("Provider page does not match the requested source and interval.")
        if not isinstance(next_cursor, str) or not next_cursor.strip():
            raise ValueError("Provider next cursor must be a non-empty string.")

        store.commit_page(
            batch,
            expected_cursor=cursor,
            next_cursor=next_cursor,
        )
        cursor = next_cursor
        pages_committed += 1
        records_seen += len(batch.records)
        unclassified += batch.unclassified_activity_count
        if batch.pages_exhausted:
            exhausted = True
            break

    records_stored_after = store.count_records(source)
    return AccountActivitySyncReport(
        source=source,
        start_time_ms=start_time_ms,
        end_time_ms=end_time_ms,
        pages_committed=pages_committed,
        records_seen=records_seen,
        records_stored=records_stored_after - records_stored_before,
        next_cursor=cursor,
        pages_exhausted=exhausted,
        unclassified_activity_count=unclassified,
        page_limit_reached=not exhausted and pages_committed >= max_pages,
    )
