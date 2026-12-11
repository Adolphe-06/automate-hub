import pytest

from trading_engine.account_activity_capabilities import (
    AccountActivityCapability,
    CapabilityStatus,
    default_account_activity_capabilities,
    demo_verified_sources,
)


def test_default_registry_does_not_claim_unverified_demo_support():
    capabilities = default_account_activity_capabilities()
    assert len(capabilities) == 6
    assert demo_verified_sources() == frozenset()
    by_source = {item.source: item for item in capabilities}
    assert by_source["trade_history_all_symbols"].status is CapabilityStatus.DOCUMENTED_NOT_DEMO_VERIFIED
    assert by_source["spot_deposits"].status is CapabilityStatus.PROBE_FAILED_UNVERIFIED
    assert by_source["spot_withdrawals"].status is CapabilityStatus.PROBE_FAILED_UNVERIFIED
    assert by_source["rewards_and_distributions"].status is CapabilityStatus.PROBE_FAILED_UNVERIFIED
    assert by_source["conversions_and_dust"].status is CapabilityStatus.PROBE_FAILED_UNVERIFIED
    assert by_source["account_transfers"].status is CapabilityStatus.NOT_TESTED


def test_only_explicit_demo_verified_sources_are_returned():
    capability = AccountActivityCapability(
        source="spot_deposits",
        status=CapabilityStatus.DEMO_VERIFIED,
        api_family="Wallet SAPI",
        endpoint="/sapi/v1/capital/deposit/hisrec",
        reason="Controlled read-only Demo test passed.",
    )
    assert demo_verified_sources((capability,)) == frozenset({"spot_deposits"})


@pytest.mark.parametrize("kwargs", [
    {"source": "unknown", "status": CapabilityStatus.NOT_TESTED, "api_family": "Spot", "endpoint": None, "reason": "x"},
    {"source": "spot_deposits", "status": "not_tested", "api_family": "Spot", "endpoint": None, "reason": "x"},
    {"source": "spot_deposits", "status": CapabilityStatus.NOT_TESTED, "api_family": "", "endpoint": None, "reason": "x"},
    {"source": "spot_deposits", "status": CapabilityStatus.NOT_TESTED, "api_family": "Spot", "endpoint": "api/v3/account", "reason": "x"},
    {"source": "spot_deposits", "status": CapabilityStatus.NOT_TESTED, "api_family": "Spot", "endpoint": None, "reason": ""},
])
def test_capability_validation(kwargs):
    with pytest.raises(ValueError):
        AccountActivityCapability(**kwargs)


def test_demo_verified_sources_rejects_mutable_or_invalid_collections():
    with pytest.raises(ValueError):
        demo_verified_sources([])
    with pytest.raises(ValueError):
        demo_verified_sources(("not a capability",))
