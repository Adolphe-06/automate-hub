from trading_engine.backtest import BacktestConfig, run_backtest
from trading_engine.market_data import Candle
import pytest


def candles(closes):
    rows = []
    for i, close in enumerate(closes):
        rows.append(Candle(i * 60_000, close, close + 1, close - 1, close, 10, (i + 1) * 60_000 - 1))
    return rows


def test_backtest_is_deterministic_and_returns_metrics():
    data = candles([10, 9, 8, 8, 9, 10, 11, 12, 13, 14, 15, 16])
    result = run_backtest(data, BacktestConfig(
        starting_quote=1_000, fast_period=2, slow_period=3, fee_bps=0, slippage_bps=0
    ))
    assert result.ending_quote > 1_000
    assert result.trade_count == 1
    assert result.total_return == pytest.approx(result.ending_quote / 1_000 - 1)
    assert result.max_drawdown >= 0
    assert len(result.equity_curve) == len(data) - 3 + 1


def test_fees_and_slippage_do_not_improve_result():
    data = candles([10, 9, 8, 9, 10, 11, 12, 13, 14])
    free = run_backtest(data, BacktestConfig(
        starting_quote=1_000, fast_period=2, slow_period=3, fee_bps=0, slippage_bps=0
    ))
    costly = run_backtest(data, BacktestConfig(
        starting_quote=1_000, fast_period=2, slow_period=3, fee_bps=20, slippage_bps=10
    ))
    assert costly.ending_quote < free.ending_quote


def test_rejects_too_short_history():
    with pytest.raises(ValueError, match="Need more"):
        run_backtest(candles([1, 2, 3]), BacktestConfig(fast_period=1, slow_period=3))


def test_rejects_bad_periods():
    with pytest.raises(ValueError, match="fast_period"):
        BacktestConfig(fast_period=5, slow_period=5)


def test_rejects_non_chronological_candles():
    data = candles([10, 11, 12, 13, 14])
    data[2] = Candle(0, 12, 13, 11, 12, 10, 179_999)
    with pytest.raises(ValueError, match="chronological"):
        run_backtest(data, BacktestConfig(fast_period=1, slow_period=2))


def test_max_drawdown_includes_final_liquidation_costs():
    data = candles([100, 100, 100, 100, 100, 100])
    result = run_backtest(data, BacktestConfig(
        starting_quote=1_000, fast_period=1, slow_period=2,
        fee_bps=100, slippage_bps=100,
    ))
    # The position is marked before exit costs, then liquidated at the final close.
    # Realized equity must therefore produce a larger drawdown than the interim mark.
    assert result.ending_quote < result.equity_curve[-2]
    assert result.max_drawdown == pytest.approx(
        (1_000 - result.ending_quote) / 1_000
    )
