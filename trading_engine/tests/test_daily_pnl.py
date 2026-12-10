from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from trading_engine.account_valuation import AccountValuation
from trading_engine.daily_pnl import ExternalFlow, calculate_daily_pnl
from trading_engine.ledger import LedgerReconciliation, REQUIRED_LEDGER_SOURCES


DAY = date(2026, 12, 10)
START = int(datetime(2026, 12, 10, tzinfo=timezone.utc).timestamp() * 1000)
END = int(datetime(2026, 12, 10, 18, tzinfo=timezone.utc).timestamp() * 1000)


def valuation(value: str, *, complete: bool = True, quote: str = "USDT") -> AccountValuation:
    return AccountValuation(complete, quote, Decimal(value) if complete else None, (), "test")


def coverage(**overrides) -> LedgerReconciliation:
    args = dict(
        start_time_ms=START,
        end_time_ms=END,
        source_complete={name: True for name in REQUIRED_LEDGER_SOURCES},
        pagination_complete=True,
        all_symbols_covered=True,
        unclassified_activity_count=0,
    )
    args.update(overrides)
    return LedgerReconciliation(**args)


def calculate(**overrides):
    args = dict(
        utc_day=DAY,
        start_time_ms=START,
        end_time_ms=END,
        starting_valuation=valuation("1000"),
        ending_valuation=valuation("1110"),
        external_flows=(),
        ledger_reconciliation=coverage(),
    )
    args.update(overrides)
    return calculate_daily_pnl(**args)


def test_calculates_equity_pnl_without_external_flows():
    result = calculate()
    assert result.complete
    assert result.pnl_quote == Decimal("110")
    assert result.return_fraction == Decimal("0.11")


def test_deposit_is_removed_from_profit_calculation():
    flow = ExternalFlow(END - 1000, Decimal("500"), "USDT", "deposit-1")
    result = calculate(ending_valuation=valuation("1610"), external_flows=(flow,))
    assert result.complete and result.net_external_flows_quote == Decimal("500")
    assert result.pnl_quote == Decimal("110")


def test_withdrawal_is_added_back_to_equity_change():
    flow = ExternalFlow(END - 1000, Decimal("-200"), "USDT", "withdrawal-1")
    result = calculate(ending_valuation=valuation("910"), external_flows=(flow,))
    assert result.complete and result.pnl_quote == Decimal("110")


def test_missing_ledger_evidence_makes_pnl_unavailable():
    result = calculate(ledger_reconciliation=None)
    assert not result.complete and result.pnl_quote is None


def test_incomplete_source_coverage_makes_pnl_unavailable():
    statuses = {name: True for name in REQUIRED_LEDGER_SOURCES}
    statuses["spot_withdrawals"] = False
    result = calculate(ledger_reconciliation=coverage(source_complete=statuses))
    assert not result.complete and result.pnl_quote is None
    assert "spot_withdrawals" in result.reason


def test_incomplete_pagination_makes_pnl_unavailable():
    result = calculate(ledger_reconciliation=coverage(pagination_complete=False))
    assert not result.complete and result.pnl_quote is None


def test_incomplete_symbol_coverage_makes_pnl_unavailable():
    result = calculate(ledger_reconciliation=coverage(all_symbols_covered=False))
    assert not result.complete and result.pnl_quote is None


def test_unclassified_activity_makes_pnl_unavailable():
    result = calculate(ledger_reconciliation=coverage(unclassified_activity_count=1))
    assert not result.complete and result.pnl_quote is None


def test_ledger_interval_must_match_valuation_interval():
    result = calculate(ledger_reconciliation=coverage(end_time_ms=END - 1))
    assert not result.complete and result.pnl_quote is None


def test_incomplete_valuation_makes_pnl_unavailable():
    result = calculate(starting_valuation=valuation("0", complete=False))
    assert not result.complete and result.pnl_quote is None


def test_quote_asset_mismatch_makes_pnl_unavailable():
    result = calculate(ending_valuation=valuation("1110", quote="USDC"))
    assert not result.complete and result.pnl_quote is None


def test_requires_exact_utc_midnight_start():
    with pytest.raises(ValueError, match="00:00 UTC"):
        calculate(start_time_ms=START + 1)


def test_end_snapshot_must_be_same_utc_day():
    with pytest.raises(ValueError, match="same UTC day"):
        calculate(end_time_ms=END + 10 * 60 * 60 * 1000)


def test_external_flow_must_be_inside_snapshot_window():
    flow = ExternalFlow(START - 1, Decimal("1"), "USDT", "outside")
    with pytest.raises(ValueError, match="outside"):
        calculate(external_flows=(flow,))


def test_duplicate_flow_reference_fails_closed():
    flow1 = ExternalFlow(END - 2000, Decimal("10"), "USDT", "same")
    flow2 = ExternalFlow(END - 1000, Decimal("20"), "USDT", "same")
    with pytest.raises(ValueError, match="Duplicate"):
        calculate(external_flows=(flow1, flow2))


def test_invalid_flow_amount_is_rejected():
    with pytest.raises(ValueError):
        ExternalFlow(END, Decimal("NaN"), "USDT", "bad")


def test_zero_starting_equity_has_no_percentage_return():
    result = calculate(starting_valuation=valuation("0"), ending_valuation=valuation("10"))
    assert result.complete and result.pnl_quote == Decimal("10")
    assert result.return_fraction is None


def test_ledger_rejects_invalid_status_values():
    statuses = {name: True for name in REQUIRED_LEDGER_SOURCES}
    statuses["spot_deposits"] = "yes"
    with pytest.raises(ValueError, match="boolean"):
        coverage(source_complete=statuses)


def test_ledger_rejects_negative_unclassified_count():
    with pytest.raises(ValueError, match="non-negative"):
        coverage(unclassified_activity_count=-1)
