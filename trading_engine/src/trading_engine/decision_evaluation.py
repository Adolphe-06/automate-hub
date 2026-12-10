"""Out-of-sample scoring of timestamped council decisions against later candles.

Only candles after a decision timestamp are used to calculate its outcome.
This module evaluates research decisions; it never creates exchange orders.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

from trading_engine.market_data import Candle

Action = Literal["BUY", "CLOSE", "WAIT"]


@dataclass(frozen=True)
class DecisionSample:
    action: Action
    decision_close_time: int
    confidence: float
    horizon_bars: int

    def __post_init__(self) -> None:
        if self.action not in ("BUY", "CLOSE", "WAIT"):
            raise ValueError("action must be BUY, CLOSE or WAIT.")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1.")
        if self.horizon_bars < 1:
            raise ValueError("horizon_bars must be positive.")


@dataclass(frozen=True)
class DecisionOutcome:
    action: Action
    decision_close_time: int
    confidence: float
    entry_time: int
    exit_time: int
    counterfactual_buy_return: float
    buy_would_win: bool


@dataclass(frozen=True)
class DecisionEvaluation:
    evaluated_count: int
    skipped_count: int
    buy_count: int
    close_count: int
    wait_count: int
    buy_precision: float
    average_buy_return: float
    average_wait_opportunity_return: float
    wait_avoided_loss_rate: float
    outcomes: tuple[DecisionOutcome, ...]


def evaluate_decisions(
    decisions: Sequence[DecisionSample],
    candles: Sequence[Candle],
    *,
    fee_bps: float = 10.0,
    slippage_bps: float = 5.0,
) -> DecisionEvaluation:
    """Score decisions using next-open entry and horizon-close exit prices.

    A BUY is counted as successful only when its simulated net return is > 0.
    WAIT and CLOSE do not open a position in this evaluator; their reported
    counterfactual return answers what a hypothetical BUY would have returned.
    Decisions without enough future candles are skipped, not guessed.
    """
    if not 0 <= fee_bps < 10_000 or not 0 <= slippage_bps < 10_000:
        raise ValueError("fee_bps and slippage_bps must be in [0, 10000).")
    if not candles:
        raise ValueError("At least one candle is required.")
    for previous, current in zip(candles, candles[1:]):
        if current.open_time <= previous.open_time:
            raise ValueError("Candles must be strictly chronological.")
        if current.close_time <= current.open_time:
            raise ValueError("Candle close_time must be after open_time.")

    close_to_index = {candle.close_time: index for index, candle in enumerate(candles)}
    fee = fee_bps / 10_000
    slip = slippage_bps / 10_000
    outcomes: list[DecisionOutcome] = []
    skipped = 0

    for decision in decisions:
        if decision.decision_close_time not in close_to_index:
            raise ValueError("Every decision timestamp must match a candle close_time.")
        decision_index = close_to_index[decision.decision_close_time]
        entry_index = decision_index + 1
        exit_index = entry_index + decision.horizon_bars - 1
        if exit_index >= len(candles):
            skipped += 1
            continue

        entry_candle = candles[entry_index]
        exit_candle = candles[exit_index]
        entry_price = entry_candle.open * (1 + slip)
        exit_price = exit_candle.close * (1 - slip)
        net_return = (exit_price * (1 - fee)) / (entry_price * (1 + fee)) - 1
        outcomes.append(DecisionOutcome(
            action=decision.action,
            decision_close_time=decision.decision_close_time,
            confidence=decision.confidence,
            entry_time=entry_candle.open_time,
            exit_time=exit_candle.close_time,
            counterfactual_buy_return=net_return,
            buy_would_win=net_return > 0,
        ))

    buys = [item for item in outcomes if item.action == "BUY"]
    waits = [item for item in outcomes if item.action == "WAIT"]
    avoided = [item for item in waits if item.counterfactual_buy_return < 0]
    return DecisionEvaluation(
        evaluated_count=len(outcomes),
        skipped_count=skipped,
        buy_count=len(buys),
        close_count=sum(item.action == "CLOSE" for item in outcomes),
        wait_count=len(waits),
        buy_precision=(sum(item.buy_would_win for item in buys) / len(buys)) if buys else 0.0,
        average_buy_return=(
            sum(item.counterfactual_buy_return for item in buys) / len(buys)
        ) if buys else 0.0,
        average_wait_opportunity_return=(
            sum(item.counterfactual_buy_return for item in waits) / len(waits)
        ) if waits else 0.0,
        wait_avoided_loss_rate=(len(avoided) / len(waits)) if waits else 0.0,
        outcomes=tuple(outcomes),
    )
