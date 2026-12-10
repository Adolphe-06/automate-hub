from decimal import Decimal
import pytest
from trading_engine.account_valuation import value_spot_account

def test_values_free_and_locked_balances_in_quote_currency():
    account = {"balances": [
        {"asset": "USDT", "free": "10", "locked": "2"},
        {"asset": "BTC", "free": "0.1", "locked": "0.02"},
    ]}
    result = value_spot_account(account, {"BTC": "50000"})
    assert result.complete
    assert result.quote_asset == "USDT"
    assert result.equity_quote == Decimal("6012.00")

def test_missing_asset_price_makes_total_unavailable():
    account = {"balances": [
        {"asset": "USDT", "free": "10", "locked": "0"},
        {"asset": "ETH", "free": "2", "locked": "0"},
    ]}
    result = value_spot_account(account, {})
    assert not result.complete and result.equity_quote is None
    assert result.unpriced_assets == ("ETH",)

def test_does_not_assume_stablecoin_parity():
    result = value_spot_account({"balances": [
        {"asset": "USDC", "free": "5", "locked": "0"}]}, {})
    assert not result.complete and result.unpriced_assets == ("USDC",)

def test_zero_balance_does_not_require_a_price():
    result = value_spot_account({"balances": [
        {"asset": "BNB", "free": "0", "locked": "0"}]}, {})
    assert result.complete and result.equity_quote == Decimal("0")

@pytest.mark.parametrize("bad_balance", [
    {"asset": "BTC", "free": "-1", "locked": "0"},
    {"asset": "BTC", "free": "NaN", "locked": "0"},
    {"asset": "BTC", "free": "Infinity", "locked": "0"},
    {"asset": "BTC", "free": True, "locked": "0"},
    {"asset": "BTC", "free": "1", "locked": "bad"},
])
def test_invalid_balance_fails_closed(bad_balance):
    result = value_spot_account({"balances": [bad_balance]}, {"BTC": "50000"})
    assert not result.complete and result.equity_quote is None

def test_duplicate_assets_fail_closed():
    account = {"balances": [
        {"asset": "BTC", "free": "1", "locked": "0"},
        {"asset": "BTC", "free": "2", "locked": "0"},
    ]}
    result = value_spot_account(account, {"BTC": "50000"})
    assert not result.complete and result.equity_quote is None

def test_invalid_price_fails_closed():
    result = value_spot_account({"balances": [
        {"asset": "BTC", "free": "1", "locked": "0"}]}, {"BTC": "0"})
    assert not result.complete and result.equity_quote is None

def test_malformed_account_fails_closed():
    result = value_spot_account({"balances": None}, {})
    assert not result.complete and result.equity_quote is None

def test_quote_asset_must_be_valid():
    with pytest.raises(ValueError):
        value_spot_account({"balances": []}, {}, quote_asset=" ")
