"""Conservative capability registry for account-ledger sources.

A documented endpoint is not proof that the endpoint works on Binance Demo.
Only DEMO_VERIFIED capabilities may be used as evidence for Demo coverage.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from trading_engine.ledger import REQUIRED_LEDGER_SOURCES


class CapabilityStatus(str, Enum):
    DEMO_VERIFIED = "demo_verified"
    DOCUMENTED_NOT_DEMO_VERIFIED = "documented_not_demo_verified"
    NOT_TESTED = "not_tested"
    PROBE_FAILED_UNVERIFIED = "probe_failed_unverified"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class AccountActivityCapability:
    source: str
    status: CapabilityStatus
    api_family: str
    endpoint: str | None
    reason: str

    def __post_init__(self) -> None:
        if self.source not in REQUIRED_LEDGER_SOURCES:
            raise ValueError("Unknown account activity source.")
        if not isinstance(self.status, CapabilityStatus):
            raise ValueError("status must be a CapabilityStatus.")
        if not isinstance(self.api_family, str) or not self.api_family.strip():
            raise ValueError("api_family must be a non-empty string.")
        if self.endpoint is not None and (
            not isinstance(self.endpoint, str) or not self.endpoint.startswith("/")
        ):
            raise ValueError("endpoint must be an absolute API path or None.")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string.")


# The Spot Demo guide documents using the Spot REST API base URL. It does not
# establish that Wallet SAPI account-history endpoints are available on Demo.
_DEFAULT_CAPABILITIES = (
    AccountActivityCapability(
        "trade_history_all_symbols",
        CapabilityStatus.DOCUMENTED_NOT_DEMO_VERIFIED,
        "Spot REST",
        "/api/v3/myTrades",
        "Spot myTrades is documented per symbol; Demo behavior and complete symbol inventory still require a controlled read-only test.",
    ),
    AccountActivityCapability(
        "spot_deposits",
        CapabilityStatus.PROBE_FAILED_UNVERIFIED,
        "Wallet SAPI",
        "/sapi/v1/capital/deposit/hisrec",
        "A signed read-only probe against the Spot Demo host returned a redacted request failure. HTTP status and cause are unavailable; do not claim Demo support or complete coverage.",
    ),
    AccountActivityCapability(
        "spot_withdrawals",
        CapabilityStatus.PROBE_FAILED_UNVERIFIED,
        "Wallet SAPI",
        "/sapi/v1/capital/withdraw/history",
        "A signed read-only probe against the Spot Demo host returned a redacted request failure. HTTP status and cause are unavailable; do not claim Demo support or complete coverage.",
    ),
    AccountActivityCapability(
        "account_transfers",
        CapabilityStatus.NOT_TESTED,
        "Wallet SAPI",
        None,
        "Transfer-history coverage, read-only endpoint, and Demo availability have not been verified.",
    ),
    AccountActivityCapability(
        "rewards_and_distributions",
        CapabilityStatus.PROBE_FAILED_UNVERIFIED,
        "Wallet SAPI",
        "/sapi/v1/asset/assetDividend",
        "The asset-dividend history probe against the Spot Demo host returned a redacted request failure. This endpoint does not establish coverage of every rewards product.",
    ),
    AccountActivityCapability(
        "conversions_and_dust",
        CapabilityStatus.PROBE_FAILED_UNVERIFIED,
        "Wallet SAPI",
        "/sapi/v1/convert/tradeFlow",
        "The Convert trade-history probe against the Spot Demo host returned a redacted request failure. Dust history remains untested.",
    ),
)


def default_account_activity_capabilities() -> tuple[AccountActivityCapability, ...]:
    """Return an immutable, conservative snapshot of current capability knowledge."""
    return _DEFAULT_CAPABILITIES


def demo_verified_sources(
    capabilities: tuple[AccountActivityCapability, ...] | None = None,
) -> frozenset[str]:
    """Return only sources explicitly verified against Demo, never inferred support."""
    selected = _DEFAULT_CAPABILITIES if capabilities is None else capabilities
    if not isinstance(selected, tuple):
        raise ValueError("capabilities must be a tuple.")
    if any(not isinstance(item, AccountActivityCapability) for item in selected):
        raise ValueError("Every capability must be AccountActivityCapability.")
    return frozenset(
        item.source for item in selected
        if item.status is CapabilityStatus.DEMO_VERIFIED
    )
