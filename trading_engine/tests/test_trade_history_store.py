from decimal import Decimal

import pytest

from trading_engine.exchange.trade_history_store import SpotTradeHistoryStore
from trading_engine.trade_ledger import SpotTradeFill


def fill(trade_id=10, *, symbol="BTCUSDT", price="100", commission_asset="BNB"):
    return SpotTradeFill(
        symbol=symbol, trade_id=trade_id, order_id=trade_id + 100,
        price=Decimal(price), quantity=Decimal("0.25"),
        quote_quantity=Decimal("25"), commission=Decimal("0.001"),
        commission_asset=commission_asset, timestamp_ms=1_700_000_000_000 + trade_id,
        is_buyer=True, is_maker=False,
    )


def test_checkpoint_initialization_is_not_overwritten(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    assert store.initialize_symbol("btcusdt", 50) == 50
    assert store.initialize_symbol("BTCUSDT", 5) == 50
    assert store.get_next_trade_id("BTCUSDT") == 50


def test_commit_persists_fill_and_advances_checkpoint(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 10)
    assert store.commit_symbol_import(
        "BTCUSDT", expected_start_id=10, fills=(fill(10), fill(11)),
        complete_from_start_id=True,
    ) == 12
    assert store.count_fills() == 2
    saved = store.list_fills("BTCUSDT")
    assert saved[0].price == Decimal("100")
    assert saved[0].commission_asset == "BNB"


def test_replaying_identical_import_is_idempotent(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 10)
    store.commit_symbol_import(
        "BTCUSDT", expected_start_id=10, fills=(fill(10),),
        complete_from_start_id=True,
    )
    # An exact replay is idempotent and does not duplicate the row.
    assert store.commit_symbol_import(
        "BTCUSDT", expected_start_id=10, fills=(fill(10),),
        complete_from_start_id=True,
    ) == 11
    assert store.count_fills() == 1


def test_conflicting_existing_trade_rolls_back(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 10)
    store.commit_symbol_import(
        "BTCUSDT", expected_start_id=10, fills=(fill(10),),
        complete_from_start_id=True,
    )
    # A stale batch with changed content must be rejected.
    with pytest.raises(ValueError, match="Conflicting or unknown record"):
        store.commit_symbol_import(
            "BTCUSDT", expected_start_id=10, fills=(fill(10, price="101"),),
            complete_from_start_id=True,
        )
    assert store.count_fills() == 1


def test_incomplete_import_never_advances_checkpoint(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 10)
    with pytest.raises(ValueError, match="Incomplete imports"):
        store.commit_symbol_import(
            "BTCUSDT", expected_start_id=10, fills=(fill(10),),
            complete_from_start_id=False,
        )
    assert store.get_next_trade_id("BTCUSDT") == 10
    assert store.count_fills() == 0


def test_checkpoint_compare_and_swap_prevents_concurrent_overwrite(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 10)
    store.commit_symbol_import(
        "BTCUSDT", expected_start_id=10, fills=(fill(10),),
        complete_from_start_id=True,
    )
    with pytest.raises(ValueError, match="Checkpoint changed"):
        store.commit_symbol_import(
            "BTCUSDT", expected_start_id=10, fills=(fill(11),),
            complete_from_start_id=True,
        )
    assert store.get_next_trade_id("BTCUSDT") == 11
    assert store.count_fills() == 1


def test_empty_complete_import_keeps_checkpoint(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 25)
    assert store.commit_symbol_import(
        "BTCUSDT", expected_start_id=25, fills=(),
        complete_from_start_id=True,
    ) == 25


def test_rejects_invalid_symbol_and_uninitialized_checkpoint(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    with pytest.raises(ValueError, match="letters and digits"):
        store.initialize_symbol("BTC/USDT", 1)
    with pytest.raises(ValueError, match="not been initialized"):
        store.commit_symbol_import(
            "BTCUSDT", expected_start_id=1, fills=(),
            complete_from_start_id=True,
        )


def test_rejects_fill_for_different_symbol(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 10)
    with pytest.raises(ValueError, match="for this symbol"):
        store.commit_symbol_import(
            "BTCUSDT", expected_start_id=10,
            fills=(fill(10, symbol="ETHUSDT"),), complete_from_start_id=True,
        )


def test_rejects_non_tuple_fills(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 10)
    with pytest.raises(ValueError, match="must be a tuple"):
        store.commit_symbol_import(
            "BTCUSDT", expected_start_id=10, fills=[fill(10)],
            complete_from_start_id=True,
        )



def test_rejects_duplicate_or_out_of_order_ids_in_one_batch(tmp_path):
    store = SpotTradeHistoryStore(tmp_path / "history.sqlite")
    store.initialize_symbol("BTCUSDT", 10)
    with pytest.raises(ValueError, match="unique and increasing"):
        store.commit_symbol_import(
            "BTCUSDT", expected_start_id=10, fills=(fill(11), fill(10)),
            complete_from_start_id=True,
        )
    assert store.count_fills() == 0
    assert store.get_next_trade_id("BTCUSDT") == 10
