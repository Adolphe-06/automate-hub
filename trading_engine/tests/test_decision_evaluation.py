import pytest

from trading_engine.decision_evaluation import DecisionSample, evaluate_decisions
from trading_engine.market_data import Candle


def make_candles(closes, opens=None):
    opens = opens or closes
    return [
        Candle(
            open_time=i * 60_000,
            open=float(opens[i]),
            high=float(max(opens[i], closes[i]) + 1),
            low=float(min(opens[i], closes[i]) - 1),
            close=float(closes[i]),
            volume=100.0,
            close_time=(i + 1) * 60_000 - 1,
        )
        for i in range(len(closes))
    ]


def test_buy_decision_is_scored_only_on_future_candles():
    data = make_candles([10, 10, 10, 12], [10, 10, 10, 10])
    result = evaluate_decisions(
        [DecisionSample("BUY", data[1].close_time, 0.8, 2)],
        data, fee_bps=0, slippage_bps=0,
    )
    assert result.evaluated_count == 1
    assert result.buy_count == 1
    assert result.buy_precision == 1.0
    assert result.average_buy_return == pytest.approx(0.2)


def test_wait_measures_avoided_loss_and_missed_opportunity():
    data = make_candles([10, 10, 10, 8, 12], [10, 10, 10, 10, 8])
    decisions = [
        DecisionSample("WAIT", data[1].close_time, 0.7, 1),
        DecisionSample("WAIT", data[2].close_time, 0.7, 1),
    ]
    result = evaluate_decisions(decisions, data, fee_bps=0, slippage_bps=0)
    assert result.wait_count == 2
    assert result.wait_avoided_loss_rate == 0.5
    assert result.average_wait_opportunity_return == pytest.approx(-0.1)


def test_insufficient_future_history_is_skipped():
    data = make_candles([10, 11, 12])
    result = evaluate_decisions(
        [DecisionSample("BUY", data[-1].close_time, 0.5, 1)], data
    )
    assert result.evaluated_count == 0
    assert result.skipped_count == 1


def test_decision_must_match_a_candle_close():
    data = make_candles([10, 11, 12])
    with pytest.raises(ValueError, match="timestamp"):
        evaluate_decisions([DecisionSample("BUY", 123, 0.5, 1)], data)


def test_costs_reduce_a_positive_counterfactual_return():
    data = make_candles([10, 10, 10, 12], [10, 10, 10, 10])
    decision = [DecisionSample("BUY", data[1].close_time, 0.9, 1)]
    free = evaluate_decisions(decision, data, fee_bps=0, slippage_bps=0)
    costly = evaluate_decisions(decision, data, fee_bps=30, slippage_bps=20)
    assert costly.average_buy_return < free.average_buy_return


def test_invalid_horizon_and_confidence_are_rejected():
    with pytest.raises(ValueError, match="horizon"):
        DecisionSample("BUY", 1, 0.5, 0)
    with pytest.raises(ValueError, match="confidence"):
        DecisionSample("WAIT", 1, 1.2, 1)
