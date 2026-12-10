"""Leakage-aware, long-only historical simulation for closed-candle strategies.

This module never connects to an exchange and never places orders. Signals are
computed from candles strictly before the execution candle.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from trading_engine.market_data import Candle


def _valid_number(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


@dataclass(frozen=True)
class BacktestConfig:
    starting_quote: float = 10_000.0
    fast_period: int = 5
    slow_period: int = 20
    fee_bps: float = 10.0
    slippage_bps: float = 5.0

    def __post_init__(self) -> None:
        if not _valid_number(self.starting_quote) or self.starting_quote <= 0:
            raise ValueError("starting_quote must be a finite positive number.")
        if (
            isinstance(self.fast_period, bool)
            or not isinstance(self.fast_period, int)
            or isinstance(self.slow_period, bool)
            or not isinstance(self.slow_period, int)
            or self.fast_period < 1
            or self.slow_period <= self.fast_period
        ):
            raise ValueError("Require integer periods with 1 <= fast_period < slow_period.")
        for name, value in (("fee_bps", self.fee_bps), ("slippage_bps", self.slippage_bps)):
            if not _valid_number(value) or not 0 <= value < 10_000:
                raise ValueError(f"{name} must be finite and in [0, 10000).")


@dataclass(frozen=True)
class SimulatedTrade:
    entry_time: int
    exit_time: int
    entry_price: float
    exit_price: float
    quantity: float
    quote_pnl: float
    return_fraction: float


@dataclass(frozen=True)
class BacktestResult:
    starting_quote: float
    ending_quote: float
    total_return: float
    max_drawdown: float
    win_rate: float
    trade_count: int
    trades: tuple[SimulatedTrade, ...]
    equity_curve: tuple[float, ...]


def _sma(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _validate_candles(candles: Sequence[Candle]) -> None:
    previous: Candle | None = None
    for candle in candles:
        if not isinstance(candle, Candle):
            raise TypeError("Backtest requires parsed Candle objects.")
        prices = (candle.open, candle.high, candle.low, candle.close, candle.volume)
        if not all(_valid_number(value) for value in prices):
            raise ValueError("Candle prices and volume must be finite numbers.")
        if min(candle.open, candle.high, candle.low, candle.close) <= 0:
            raise ValueError("Candle prices must be positive.")
        if candle.volume < 0 or candle.high < candle.low:
            raise ValueError("Candle range or volume is invalid.")
        if candle.high < max(candle.open, candle.close) or candle.low > min(candle.open, candle.close):
            raise ValueError("Candle OHLC values are inconsistent.")
        if (
            isinstance(candle.open_time, bool)
            or not isinstance(candle.open_time, int)
            or isinstance(candle.close_time, bool)
            or not isinstance(candle.close_time, int)
            or candle.open_time < 0
            or candle.close_time <= candle.open_time
        ):
            raise ValueError("Candle timestamps are invalid.")
        if previous is not None and (
            candle.open_time <= previous.open_time
            or candle.close_time <= previous.close_time
        ):
            raise ValueError("Candles must be strictly chronological.")
        previous = candle


def run_backtest(candles: Sequence[Candle], config: BacktestConfig = BacktestConfig()) -> BacktestResult:
    """Run a simple SMA-regime simulation, buying/selling at the next candle open.

    A long position is held when the fast SMA of fully closed prior candles is
    above the slow SMA. Remaining inventory is liquidated at the final close.
    Fees and adverse slippage are applied to both sides.
    """
    _validate_candles(candles)
    if len(candles) <= config.slow_period:
        raise ValueError(f"Need more than {config.slow_period} candles.")

    fee = config.fee_bps / 10_000
    slip = config.slippage_bps / 10_000
    cash = config.starting_quote
    quantity = 0.0
    entry_price = 0.0
    entry_time = 0
    entry_cost = 0.0
    trades: list[SimulatedTrade] = []
    equity_curve: list[float] = [cash]
    peak = cash
    max_drawdown = 0.0

    for index in range(config.slow_period, len(candles)):
        # Only candles [0:index] are known when this candle opens.
        history = candles[:index]
        fast = _sma([c.close for c in history[-config.fast_period:]])
        slow = _sma([c.close for c in history[-config.slow_period:]])
        should_hold = fast > slow
        candle = candles[index]

        if should_hold and quantity == 0:
            execution_price = candle.open * (1 + slip)
            quantity = cash / (execution_price * (1 + fee))
            entry_cost = quantity * execution_price * (1 + fee)
            cash = 0.0
            entry_price = execution_price
            entry_time = candle.open_time
        elif not should_hold and quantity > 0:
            execution_price = candle.open * (1 - slip)
            proceeds = quantity * execution_price * (1 - fee)
            pnl = proceeds - entry_cost
            trades.append(SimulatedTrade(
                entry_time, candle.open_time, entry_price, execution_price,
                quantity, pnl, pnl / entry_cost,
            ))
            cash = proceeds
            quantity = 0.0
            entry_cost = 0.0

        mark_price = candle.close
        equity = cash + quantity * mark_price
        equity_curve.append(equity)
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)

    if quantity > 0:
        last = candles[-1]
        execution_price = last.close * (1 - slip)
        proceeds = quantity * execution_price * (1 - fee)
        pnl = proceeds - entry_cost
        trades.append(SimulatedTrade(
            entry_time, last.close_time, entry_price, execution_price,
            quantity, pnl, pnl / entry_cost,
        ))
        cash = proceeds
        quantity = 0.0
        equity_curve[-1] = cash
        # Include final liquidation fees and slippage in realized drawdown.
        peak = max(peak, cash)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - cash) / peak)

    wins = sum(trade.quote_pnl > 0 for trade in trades)
    ending = cash
    return BacktestResult(
        starting_quote=config.starting_quote,
        ending_quote=ending,
        total_return=(ending / config.starting_quote) - 1,
        max_drawdown=max_drawdown,
        win_rate=(wins / len(trades)) if trades else 0.0,
        trade_count=len(trades),
        trades=tuple(trades),
        equity_curve=tuple(equity_curve),
    )
