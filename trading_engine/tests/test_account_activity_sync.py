from trading_engine.account_activity import normalize_account_activity_records
from trading_engine.account_activity_store import AccountActivityStore
from trading_engine.account_activity_sync import sync_account_activity_source

SOURCE = "spot_deposits"
START = 1_700_000_000_000
END = START + 86_400_000


class FakeProvider:
    def __init__(self, pages):
        self.pages = list(pages)
        self.cursors = []

    def fetch_activity_page(self, *, source, start_time_ms, end_time_ms, cursor):
        self.cursors.append(cursor)
        expected_cursor, batch, next_cursor = self.pages.pop(0)
        assert cursor == expected_cursor
        return batch, next_cursor


def batch(event_id, *, exhausted):
    row = {
        "source": SOURCE,
        "event_id": event_id,
        "event_time_ms": START + 1,
        "asset": "USDT",
        "amount": "1.25",
        "impact": "external_inflow",
        "source_type": "deposit",
    }
    return normalize_account_activity_records(
        [row], expected_source=SOURCE, start_time_ms=START,
        end_time_ms=END, pages_exhausted=exhausted,
    )


def test_sync_commits_multiple_pages_and_exhausts_pagination(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    store.initialize_source(SOURCE, "c0")
    provider = FakeProvider([
        ("c0", batch("a", exhausted=False), "c1"),
        ("c1", batch("b", exhausted=True), "c2"),
    ])
    report = sync_account_activity_source(
        provider, store, source=SOURCE, start_time_ms=START,
        end_time_ms=END, max_pages=5,
    )
    assert report.pages_committed == 2
    assert report.records_seen == 2
    assert report.records_stored == 2
    assert report.pages_exhausted is True
    assert report.source_interval_complete is True
    assert report.next_cursor == "c2"
    assert provider.cursors == ["c0", "c1"]


def test_page_limit_preserves_cursor_for_later_resume(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    store.initialize_source(SOURCE, "c0")
    provider = FakeProvider([
        ("c0", batch("a", exhausted=False), "c1"),
    ])
    report = sync_account_activity_source(
        provider, store, source=SOURCE, start_time_ms=START,
        end_time_ms=END, max_pages=1,
    )
    assert report.page_limit_reached is True
    assert report.source_interval_complete is False
    assert report.next_cursor == "c1"
    assert store.get_next_cursor(SOURCE) == "c1"


def test_sync_keeps_unknown_activity_and_marks_interval_incomplete(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    store.initialize_source(SOURCE, "c0")
    unknown = normalize_account_activity_records(
        [{
            "source": SOURCE, "event_id": "x", "event_time_ms": START + 1,
            "asset": "USDT", "amount": "1", "impact": "unrecognized",
            "source_type": "new-provider-event",
        }],
        expected_source=SOURCE, start_time_ms=START,
        end_time_ms=END, pages_exhausted=True,
    )
    report = sync_account_activity_source(
        FakeProvider([("c0", unknown, "c1")]), store,
        source=SOURCE, start_time_ms=START, end_time_ms=END,
    )
    assert report.pages_exhausted is True
    assert report.unclassified_activity_count == 1
    assert report.source_interval_complete is False
    assert store.list_records()[0].impact.value == "unknown"


def test_sync_rejects_uninitialized_checkpoint_and_wrong_interval(tmp_path):
    store = AccountActivityStore(tmp_path / "activity.sqlite")
    provider = FakeProvider([])
    try:
        sync_account_activity_source(
            provider, store, source=SOURCE, start_time_ms=START, end_time_ms=END
        )
    except ValueError as exc:
        assert "not been initialized" in str(exc)
    else:
        raise AssertionError("Expected missing checkpoint to fail")

    store.initialize_source(SOURCE, "c0")
    wrong_interval = batch("x", exhausted=True)
    wrong_interval = normalize_account_activity_records(
        [{
            "source": SOURCE, "event_id": "x", "event_time_ms": START + 1,
            "asset": "USDT", "amount": "1", "impact": "external_inflow",
            "source_type": "deposit",
        }],
        expected_source=SOURCE, start_time_ms=START,
        end_time_ms=END - 1, pages_exhausted=True,
    )
    provider = FakeProvider([("c0", wrong_interval, "c1")])
    try:
        sync_account_activity_source(
            provider, store, source=SOURCE, start_time_ms=START, end_time_ms=END
        )
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("Expected interval mismatch to fail")
