import math

import pytest

from trading_engine.risk import RiskLimits, evaluate_proposed_position


def limits():
    return RiskLimits(max_position_fraction=0.02, max_daily_loss_fraction=0.03)


def test_approves_position_within_limits():
    result = evaluate_proposed_position(
        equity_quote=1000, proposed_quote=10, daily_pnl_quote=-5, limits=limits()
    )
    assert result.approved is True


def test_rejects_position_above_limit():
    result = evaluate_proposed_position(
        equity_quote=1000, proposed_quote=21, daily_pnl_quote=0, limits=limits()
    )
    assert result.approved is False
    assert "position-size" in result.reason


def test_rejects_daily_loss_limit():
    result = evaluate_proposed_position(
        equity_quote=1000, proposed_quote=10, daily_pnl_quote=-31, limits=limits()
    )
    assert result.approved is False
    assert "Daily loss" in result.reason


@pytest.mark.parametrize("equity,proposed", [(0, 1), (100, 0), (-1, 2)])
def test_rejects_non_positive_values(equity, proposed):
    result = evaluate_proposed_position(
        equity_quote=equity, proposed_quote=proposed, daily_pnl_quote=0, limits=limits()
    )
    assert result.approved is False


def test_rejects_invalid_limits():
    with pytest.raises(ValueError):
        RiskLimits(max_position_fraction=0, max_daily_loss_fraction=0.03)


def test_rejects_loss_exactly_at_daily_limit():
    result = evaluate_proposed_position(
        equity_quote=1000, proposed_quote=10, daily_pnl_quote=-30, limits=limits()
    )
    assert result.approved is False


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, "1000"])
def test_risk_fails_closed_for_invalid_equity(bad):
    result = evaluate_proposed_position(
        equity_quote=bad, proposed_quote=10, daily_pnl_quote=0, limits=limits()
    )
    assert result.approved is False
    assert "finite number" in result.reason


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, "10"])
def test_risk_fails_closed_for_invalid_proposed_size(bad):
    result = evaluate_proposed_position(
        equity_quote=1000, proposed_quote=bad, daily_pnl_quote=0, limits=limits()
    )
    assert result.approved is False


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, "0"])
def test_risk_fails_closed_for_invalid_daily_pnl(bad):
    result = evaluate_proposed_position(
        equity_quote=1000, proposed_quote=10, daily_pnl_quote=bad, limits=limits()
    )
    assert result.approved is False


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True])
def test_risk_limits_reject_non_finite_and_boolean_values(bad):
    with pytest.raises(ValueError):
        RiskLimits(max_position_fraction=bad, max_daily_loss_fraction=0.03)
