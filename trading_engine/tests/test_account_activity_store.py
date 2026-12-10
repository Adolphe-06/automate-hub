from decimal import Decimal

import pytest

from trading_engine.account_activity import normalize_account_activity_records
from trading_engine.account_activity_store import AccountActivityStore

SOURCE = "spot_deposits"
START = 1_700_000_000_000
END = START + 86_400_000


def make_batch(*, event_id="dep-1", amount="2.5000", pages_exhausted=False):
    row = {
        "source": SOURCE,
        "event_id": event_id,
        "event_time_ms": START + 100,
        "asset": "USDT",
        "amount": amount,
        "impact": "external_inflow",
        "source_type": "deposit",
    }
    return normalize_account_activity_records(
        [row], expected_source=SOURCE, start_time_ms=START,
        end_time_ms=END, pages_exhausted=pages_exhausted,
    )


def test_page_commit_persists_records_and_advances_cursor_atomically(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    assert store.initialize_source(SOURCE, "cursor-0") == "cursor-0"
    assert store.commit_page(
        make_batch(), expected_cursor="cursor-0", next_cursor="cursor-1"
    ) == "cursor-1"
    assert store.get_next_cursor(SOURCE) == "cursor-1"
    assert store.count_records(SOURCE) == 1
    assert store.count_pages(SOURCE) == 1


def test_decimal_precision_and_metadata_survive_reopen(tmp_path):
    path = tmp_path / "activity.sqlite"
    store = AccountActivityStore(path)
    store.initialize_source(SOURCE, "start")
    store.commit_page(
        make_batch(amount="0.000000010000"), expected_cursor="start",
        next_cursor="next",
    )
    reopened = AccountActivityStore(path)
    record = reopened.list_records(source=SOURCE)[0]
    assert record.amount == Decimal("0.000000010000")
    assert record.impact.value == "external_inflow"


def test_exact_replay_is_idempotent(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    store.initialize_source(SOURCE, "c0")
    batch = make_batch()
    store.commit_page(batch, expected_cursor="c0", next_cursor="c1")
    assert store.commit_page(batch, expected_cursor="c0", next_cursor="c1") == "c1"
    assert store.count_records() == 1
    assert store.count_pages() == 1


def test_conflicting_event_id_rolls_back_page_and_cursor(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    store.initialize_source(SOURCE, "c0")
    store.commit_page(make_batch(amount="1"), expected_cursor="c0", next_cursor="c1")
    changed = make_batch(amount="2")
    with pytest.raises(ValueError, match="Conflicting content"):
        store.commit_page(changed, expected_cursor="c1", next_cursor="c2")
    assert store.get_next_cursor(SOURCE) == "c1"
    assert store.count_records() == 1
    assert store.count_pages() == 1


def test_stale_cursor_is_rejected_without_mutation(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    store.initialize_source(SOURCE, "c0")
    store.commit_page(make_batch(), expected_cursor="c0", next_cursor="c1")
    with pytest.raises(ValueError, match="Checkpoint changed"):
        store.commit_page(
            make_batch(event_id="dep-2"), expected_cursor="c0", next_cursor="c2"
        )
    assert store.get_next_cursor(SOURCE) == "c1"
    assert store.count_records() == 1


def test_uninitialized_source_and_invalid_cursor_are_rejected(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    with pytest.raises(ValueError, match="not been initialized"):
        store.commit_page(make_batch(), expected_cursor="c0", next_cursor="c1")
    with pytest.raises(ValueError):
        store.initialize_source(SOURCE, " ")
    with pytest.raises(ValueError):
        store.get_next_cursor(" ")


def test_nonfinal_page_is_persisted_but_not_claimed_complete(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    store.initialize_source(SOURCE, "c0")
    store.commit_page(
        make_batch(pages_exhausted=False),
        expected_cursor="c0", next_cursor="c1",
    )
    assert store.get_next_cursor(SOURCE) == "c1"
    assert store.list_records()[0].event_id == "dep-1"


def test_cursor_must_advance_and_source_must_be_known(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    with pytest.raises(ValueError, match="Unknown account activity source"):
        store.initialize_source("unknown_source", "c0")
    store.initialize_source(SOURCE, "c0")
    with pytest.raises(ValueError, match="must advance"):
        store.commit_page(
            make_batch(), expected_cursor="c0", next_cursor="c0"
        )
    assert store.get_next_cursor(SOURCE) == "c0"
    assert store.count_records() == 0


def test_in_memory_database_is_shared_across_store_operations():
    store = AccountActivityStore(":memory:")
    assert store.initialize_source(SOURCE, "memory-start") == "memory-start"
    store.commit_page(
        make_batch(), expected_cursor="memory-start", next_cursor="memory-next"
    )
    assert store.get_next_cursor(SOURCE) == "memory-next"
    assert store.count_records(SOURCE) == 1
    assert store.count_pages(SOURCE) == 1
    assert store.list_records(source=SOURCE)[0].event_id == "dep-1"
