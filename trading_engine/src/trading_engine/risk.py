"""Deterministic risk checks; this module never places exchange orders."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RiskLimits:
    """Explicit limits supplied by configuration; fractions are between 0 and 1."""

    max_position_fraction: float
    max_daily_loss_fraction: float

    def __post_init__(self) -> None:
        for name, value in (
            ("max_position_fraction", self.max_position_fraction),
            ("max_daily_loss_fraction", self.max_daily_loss_fraction),
        ):
            if not 0 < value <= 1:
                raise ValueError(f"{name} must be greater than 0 and at most 1")


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reason: str


def evaluate_proposed_position(
    *,
    equity_quote: float,
    proposed_quote: float,
    daily_pnl_quote: float,
    limits: RiskLimits,
) -> RiskDecision:
    """Evaluate a proposed quote-currency position without submitting an order.

    daily_pnl_quote is negative when the account is down for the day.
    """
    if equity_quote <= 0:
        return RiskDecision(False, "Account equity must be positive.")
    if proposed_quote <= 0:
        return RiskDecision(False, "Proposed position must be positive.")
    if daily_pnl_quote <= -(equity_quote * limits.max_daily_loss_fraction):
        return RiskDecision(False, "Daily loss limit has been reached.")
    if proposed_quote > equity_quote * limits.max_position_fraction:
        return RiskDecision(False, "Proposed position exceeds the position-size limit.")
    return RiskDecision(True, "Risk checks passed; human approval is still required.")
