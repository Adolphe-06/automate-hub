"""Fail-closed daily Spot equity PnL after verified external-flow reconciliation."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation
from typing import Sequence

from trading_engine.account_valuation import AccountValuation
from trading_engine.ledger import LedgerReconciliation


def _decimal(value: object, field: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} must be a finite decimal amount.")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} must be a finite decimal amount.") from None
    if not result.is_finite():
        raise ValueError(f"{field} must be finite.")
    return result


@dataclass(frozen=True)
class ExternalFlow:
    """A verified external cash flow, expressed in the valuation quote asset.

    Positive amounts are deposits into the Spot account; negative amounts are
    withdrawals out of it. Internal trades are not external flows.
    """

    timestamp_ms: int
    amount_quote: Decimal
    quote_asset: str
    reference: str

    def __post_init__(self) -> None:
        if isinstance(self.timestamp_ms, bool) or not isinstance(self.timestamp_ms, int):
            raise ValueError("timestamp_ms must be an integer.")
        if self.timestamp_ms < 0:
            raise ValueError("timestamp_ms must be non-negative.")
        amount = _decimal(self.amount_quote, "amount_quote")
        if not isinstance(self.quote_asset, str) or not self.quote_asset.strip().isalnum():
            raise ValueError("quote_asset must be a non-empty alphanumeric symbol.")
        if not isinstance(self.reference, str) or not self.reference.strip():
            raise ValueError("A stable external-flow reference is required.")
        object.__setattr__(self, "amount_quote", amount)
        object.__setattr__(self, "quote_asset", self.quote_asset.strip().upper())


@dataclass(frozen=True)
class DailyPnLResult:
    complete: bool
    utc_day: str
    quote_asset: str
    starting_equity_quote: Decimal | None
    ending_equity_quote: Decimal | None
    net_external_flows_quote: Decimal | None
    pnl_quote: Decimal | None
    return_fraction: Decimal | None
    reason: str


def calculate_daily_pnl(
    *,
    utc_day: date,
    start_time_ms: int,
    end_time_ms: int,
    starting_valuation: AccountValuation,
    ending_valuation: AccountValuation,
    external_flows: Sequence[ExternalFlow],
    ledger_reconciliation: LedgerReconciliation | None,
) -> DailyPnLResult:
    """Calculate daily mark-to-market PnL only with complete equity and flow data.

    The starting snapshot must be exactly 00:00 UTC on utc_day. The ending
    snapshot must fall on the same UTC day. PnL = ending equity - starting
    equity - verified net external deposits/withdrawals. Fees already reflected
    in account balances are naturally included in equity. This is portfolio
    equity PnL, not a per-trade realized-PnL report.
    """
    if not isinstance(utc_day, date) or isinstance(utc_day, datetime):
        raise ValueError("utc_day must be a datetime.date.")
    for name, value in (("start_time_ms", start_time_ms), ("end_time_ms", end_time_ms)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer timestamp.")
    midnight = datetime.combine(utc_day, time.min, tzinfo=timezone.utc)
    expected_start_ms = int(midnight.timestamp() * 1000)
    if start_time_ms != expected_start_ms:
        raise ValueError("The starting snapshot must be exactly 00:00 UTC for utc_day.")
    if end_time_ms < start_time_ms:
        raise ValueError("end_time_ms must not precede start_time_ms.")
    end_day = datetime.fromtimestamp(end_time_ms / 1000, tz=timezone.utc).date()
    if end_day != utc_day:
        raise ValueError("The ending snapshot must fall on the same UTC day as utc_day.")

    quote = starting_valuation.quote_asset.strip().upper()
    unavailable = DailyPnLResult(
        False, utc_day.isoformat(), quote, None, None, None, None, None,
        "Daily PnL unavailable: complete opening/closing valuations and a fully reconciled external-flow history are required.",
    )
    if not starting_valuation.complete or not ending_valuation.complete:
        return unavailable
    if starting_valuation.equity_quote is None or ending_valuation.equity_quote is None:
        return unavailable
    if ending_valuation.quote_asset.strip().upper() != quote:
        return unavailable
    if ledger_reconciliation is None or not ledger_reconciliation.complete:
        return DailyPnLResult(
            False, utc_day.isoformat(), quote, None, None, None, None, None,
            "Daily PnL unavailable: " + (
                ledger_reconciliation.reason if ledger_reconciliation is not None
                else "no ledger reconciliation evidence was supplied."
            ),
        )
    if (ledger_reconciliation.start_time_ms != start_time_ms
            or ledger_reconciliation.end_time_ms != end_time_ms):
        return DailyPnLResult(
            False, utc_day.isoformat(), quote, None, None, None, None, None,
            "Daily PnL unavailable: ledger coverage does not match the valuation interval.",
        )

    start_equity = _decimal(starting_valuation.equity_quote, "starting equity")
    end_equity = _decimal(ending_valuation.equity_quote, "ending equity")
    if start_equity < 0 or end_equity < 0:
        raise ValueError("Equity values must be non-negative.")

    net_flows = Decimal("0")
    references: set[str] = set()
    for flow in external_flows:
        if not isinstance(flow, ExternalFlow):
            raise ValueError("Every external flow must be a verified ExternalFlow.")
        if flow.quote_asset != quote:
            return unavailable
        if not start_time_ms <= flow.timestamp_ms <= end_time_ms:
            raise ValueError("An external flow falls outside the snapshot interval.")
        if flow.reference in references:
            raise ValueError("Duplicate external-flow reference detected.")
        references.add(flow.reference)
        net_flows += flow.amount_quote

    pnl = end_equity - start_equity - net_flows
    return DailyPnLResult(
        True,
        utc_day.isoformat(),
        quote,
        start_equity,
        end_equity,
        net_flows,
        pnl,
        pnl / start_equity if start_equity > 0 else None,
        "Daily portfolio equity PnL reconciled against verified external flows.",
    )
