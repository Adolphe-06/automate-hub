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
