import pytest

from trading_engine.ledger import REQUIRED_LEDGER_SOURCES
from trading_engine.account_activity_capabilities import AccountActivityCapability, CapabilityStatus
from trading_engine.ledger_evidence import (
    SourceCoverageEvidence,
    SymbolCoverageEvidence,
    build_ledger_reconciliation,
)


START = 1_700_000_000_000
END = START + 86_400_000


def sources(**overrides):
    result = []
    for source in sorted(REQUIRED_LEDGER_SOURCES):
        values = overrides.get(source, {})
        result.append(SourceCoverageEvidence(
            source=source,
            start_time_ms=START,
            end_time_ms=END,
            supported=values.get("supported", True),
            pages_exhausted=values.get("pages_exhausted", True),
            records_validated=values.get("records_validated", True),
            record_count=values.get("record_count", 0),
            error_code=values.get("error_code"),
        ))
    return result


def verified_capabilities():
    return tuple(
        AccountActivityCapability(
            source=source,
            status=CapabilityStatus.DEMO_VERIFIED,
            api_family="Test adapter",
            endpoint=None,
            reason="Controlled Demo verification fixture.",
        )
        for source in sorted(REQUIRED_LEDGER_SOURCES)
    )


def symbols(**overrides):
    return SymbolCoverageEvidence(
        start_time_ms=START,
        end_time_ms=END,
        inventory_complete=overrides.get("inventory_complete", True),
        all_discovered_symbols_imported=overrides.get("all_discovered_symbols_imported", True),
        historical_inventory_method=overrides.get("historical_inventory_method", "verified historical exchange export"),
        error_code=overrides.get("error_code"),
    )


def test_complete_ledger_requires_every_source_and_symbol_evidence():
    result = build_ledger_reconciliation(
        start_time_ms=START, end_time_ms=END,
        source_evidence=sources(), symbol_evidence=symbols(),
        capabilities=verified_capabilities(),
    )
    assert result.complete is True
    assert result.missing_sources == ()


def test_complete_source_records_without_demo_capability_do_not_count():
    result = build_ledger_reconciliation(
        start_time_ms=START, end_time_ms=END,
        source_evidence=sources(), symbol_evidence=symbols(),
    )
    assert result.complete is False
    assert result.missing_sources == tuple(sorted(REQUIRED_LEDGER_SOURCES))


def test_missing_source_evidence_fails_closed():
    evidence = [item for item in sources() if item.source != "spot_withdrawals"]
    result = build_ledger_reconciliation(
        start_time_ms=START, end_time_ms=END,
        source_evidence=evidence, symbol_evidence=symbols(),
    )
    assert result.complete is False
    assert "spot_withdrawals" in result.missing_sources
    assert result.pagination_complete is False


@pytest.mark.parametrize("field", ["supported", "pages_exhausted", "records_validated"])
def test_any_unverified_source_flag_blocks_coverage(field):
    result = build_ledger_reconciliation(
        start_time_ms=START, end_time_ms=END,
        source_evidence=sources(spot_deposits={field: False}),
        symbol_evidence=symbols(),
    )
    assert result.complete is False
    assert "spot_deposits" in result.missing_sources


def test_incomplete_historical_symbol_inventory_blocks_coverage():
    result = build_ledger_reconciliation(
        start_time_ms=START, end_time_ms=END,
        source_evidence=sources(),
        symbol_evidence=symbols(inventory_complete=False),
    )
    assert result.complete is False
    assert result.all_symbols_covered is False


def test_unclassified_activity_blocks_coverage():
    result = build_ledger_reconciliation(
        start_time_ms=START, end_time_ms=END,
        source_evidence=sources(), symbol_evidence=symbols(),
        unclassified_activity_count=1,
    )
    assert result.complete is False
    assert "unclassified_activity" in result.reason


def test_duplicate_or_wrong_interval_evidence_is_rejected():
    all_sources = sources()
    with pytest.raises(ValueError, match="Duplicate"):
        build_ledger_reconciliation(
            start_time_ms=START, end_time_ms=END,
            source_evidence=all_sources + [all_sources[0]],
            symbol_evidence=symbols(),
        )
    wrong_interval = SourceCoverageEvidence(
        source="spot_deposits", start_time_ms=START + 1, end_time_ms=END,
        supported=True, pages_exhausted=True, records_validated=True, record_count=1,
    )
    with pytest.raises(ValueError, match="interval"):
        build_ledger_reconciliation(
            start_time_ms=START, end_time_ms=END,
            source_evidence=[wrong_interval], symbol_evidence=symbols(),
        )


def test_symbol_interval_must_match_ledger_interval():
    with pytest.raises(ValueError, match="interval"):
        build_ledger_reconciliation(
            start_time_ms=START, end_time_ms=END,
            source_evidence=sources(),
            symbol_evidence=SymbolCoverageEvidence(
                start_time_ms=START + 1, end_time_ms=END,
                inventory_complete=True, all_discovered_symbols_imported=True,
                historical_inventory_method="verified archive",
            ),
        )
