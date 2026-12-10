import pytest

from trading_engine.ledger import LedgerReconciliation, REQUIRED_LEDGER_SOURCES


def complete_sources():
    return {name: True for name in REQUIRED_LEDGER_SOURCES}


def test_complete_coverage_requires_all_sources_and_full_ranges():
    report = LedgerReconciliation(
        100, 200, complete_sources(), True, True, 0
    )
    assert report.complete
    assert report.missing_sources == ()
    assert report.reason == "complete"


@pytest.mark.parametrize("missing", sorted(REQUIRED_LEDGER_SOURCES))
def test_each_missing_source_blocks_completeness(missing):
    statuses = complete_sources()
    statuses[missing] = False
    report = LedgerReconciliation(100, 200, statuses, True, True, 0)
    assert not report.complete
    assert missing in report.missing_sources


def test_unknown_source_does_not_replace_required_sources():
    report = LedgerReconciliation(
        100, 200, {"unknown_source": True}, True, True, 0
    )
    assert not report.complete
    assert report.missing_sources


def test_pagination_symbol_coverage_and_unknown_activity_block():
    report = LedgerReconciliation(100, 200, complete_sources(), False, False, 2)
    assert not report.complete
    assert "pagination_incomplete" in report.reason
    assert "symbol_coverage_incomplete" in report.reason
    assert "unclassified_activity" in report.reason


def test_rejects_invalid_time_range():
    with pytest.raises(ValueError, match="must not precede"):
        LedgerReconciliation(200, 100, complete_sources(), True, True)


def test_rejects_non_boolean_source_status():
    statuses = complete_sources()
    statuses["spot_deposits"] = 1
    with pytest.raises(ValueError, match="boolean"):
        LedgerReconciliation(100, 200, statuses, True, True)


def test_rejects_negative_unclassified_count():
    with pytest.raises(ValueError, match="non-negative"):
        LedgerReconciliation(100, 200, complete_sources(), True, True, -1)
