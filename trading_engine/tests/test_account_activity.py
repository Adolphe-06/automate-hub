from decimal import Decimal

import pytest

from trading_engine.account_activity import (
    AccountActivityRecord,
    ActivityImpact,
    normalize_account_activity_records,
)

SOURCE = "spot_deposits"
START = 1_700_000_000_000
END = START + 86_400_000


def row(**overrides):
    value = {
        "source": SOURCE,
        "event_id": "dep-1",
        "event_time_ms": START + 10,
        "asset": "USDT",
        "amount": "12.3400",
        "impact": "external_inflow",
        "source_type": "deposit",
        "status": "completed",
        "reference": "tx-abc",
    }
    value.update(overrides)
    return value


def test_normalizes_canonical_activity_without_losing_decimal_precision():
    batch = normalize_account_activity_records(
        [row()], expected_source=SOURCE, start_time_ms=START,
        end_time_ms=END, pages_exhausted=True,
    )
    assert batch.records[0].amount == Decimal("12.3400")
    assert batch.records[0].impact is ActivityImpact.EXTERNAL_INFLOW
    assert batch.records[0].reference == "tx-abc"
    assert batch.unclassified_activity_count == 0
    assert batch.pages_exhausted is True


def test_unknown_activity_is_preserved_and_counted_as_unclassified():
    batch = normalize_account_activity_records(
        [row(impact="future_unknown_type")], expected_source=SOURCE,
        start_time_ms=START, end_time_ms=END, pages_exhausted=True,
    )
    assert len(batch.records) == 1
    assert batch.records[0].impact is ActivityImpact.UNKNOWN
    assert batch.unclassified_activity_count == 1
    assert batch.classified is False


def test_records_are_sorted_deterministically():
    batch = normalize_account_activity_records(
        [row(event_id="b", event_time_ms=START + 20),
         row(event_id="a", event_time_ms=START + 10)],
        expected_source=SOURCE, start_time_ms=START,
        end_time_ms=END, pages_exhausted=True,
    )
    assert [item.event_id for item in batch.records] == ["a", "b"]


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-1", "0", True, None, "not-a-number"])
def test_rejects_invalid_amounts(bad):
    with pytest.raises(ValueError):
        normalize_account_activity_records(
            [row(amount=bad)], expected_source=SOURCE,
            start_time_ms=START, end_time_ms=END, pages_exhausted=True,
        )


def test_rejects_duplicate_event_ids():
    with pytest.raises(ValueError):
        normalize_account_activity_records(
            [row(), row()], expected_source=SOURCE,
            start_time_ms=START, end_time_ms=END, pages_exhausted=True,
        )


def test_rejects_wrong_source_and_out_of_interval_records():
    with pytest.raises(ValueError):
        normalize_account_activity_records(
            [row(source="spot_withdrawals")], expected_source=SOURCE,
            start_time_ms=START, end_time_ms=END, pages_exhausted=True,
        )
    with pytest.raises(ValueError):
        normalize_account_activity_records(
            [row(event_time_ms=END + 1)], expected_source=SOURCE,
            start_time_ms=START, end_time_ms=END, pages_exhausted=True,
        )


def test_rejects_unexpected_adapter_fields_and_invalid_pages_flag():
    with pytest.raises(ValueError):
        normalize_account_activity_records(
            [row(secret="do-not-accept")], expected_source=SOURCE,
            start_time_ms=START, end_time_ms=END, pages_exhausted=True,
        )
    with pytest.raises(ValueError):
        normalize_account_activity_records(
            [row()], expected_source=SOURCE,
            start_time_ms=START, end_time_ms=END, pages_exhausted=1,
        )


def test_record_requires_decimal_and_valid_identity():
    with pytest.raises(ValueError):
        AccountActivityRecord(
            source=SOURCE, event_id="x", event_time_ms=START, asset="USDT",
            amount=1.0, impact=ActivityImpact.EXTERNAL_INFLOW, source_type="deposit",
        )
