from trading_engine.symbol_scan_store import SpotSymbolScanStore


def test_register_and_resume_pending_symbols(tmp_path):
    store = SpotSymbolScanStore(tmp_path / "history.sqlite")
    assert store.register_symbols(["BTCUSDT", "ETHUSDT"]) == 2
    assert store.register_symbols(["BTCUSDT", "ETHUSDT"]) == 0
    assert store.pending_symbols(1) == ("BTCUSDT",)
    store.mark_scanned("BTCUSDT", 0)
    assert store.pending_symbols(10) == ("ETHUSDT",)
    assert store.counts() == (2, 1)


def test_scan_state_persists_across_instances(tmp_path):
    path = tmp_path / "history.sqlite"
    first = SpotSymbolScanStore(path)
    first.register_symbols(["BTCUSDT"])
    first.mark_scanned("BTCUSDT", 3)
    second = SpotSymbolScanStore(path)
    assert second.pending_symbols(10) == ()
    assert second.counts() == (1, 1)


def test_rejects_duplicate_and_invalid_symbols(tmp_path):
    import pytest

    store = SpotSymbolScanStore(tmp_path / "history.sqlite")
    with pytest.raises(ValueError, match="Duplicate"):
        store.register_symbols(["BTCUSDT", "btcusdt"])
    with pytest.raises(ValueError, match="letters and digits"):
        store.register_symbols(["BTC/USDT"])


def test_rejects_unsafe_batch_limit(tmp_path):
    import pytest

    store = SpotSymbolScanStore(tmp_path / "history.sqlite")
    for limit in (0, 101, True):
        with pytest.raises(ValueError):
            store.pending_symbols(limit)
