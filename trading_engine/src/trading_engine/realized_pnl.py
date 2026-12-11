"""FIFO realized PnL for supplied Binance Spot fills, with conservative fee handling.

The result is scoped to supplied fills. It cannot prove first-ever trade
coverage, account-wide history, or conversion of commissions paid in a third
asset without historical fee prices.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping, Sequence

from trading_engine.trade_ledger import SpotTradeFill


_ZERO = Decimal("0")


@dataclass(frozen=True)
class SymbolRealizedPnL:
    symbol: str
    base_asset: str
    quote_asset: str
    trade_count: int
    matched_sell_quantity: Decimal
    open_quantity: Decimal
    realized_pnl_quote: Decimal
    calculation_complete: bool
    issues: tuple[str, ...]


@dataclass(frozen=True)
class FIFORealizedPnLReport:
    symbols: tuple[SymbolRealizedPnL, ...]
    calculation_complete: bool
    scope_note: str = (
        "Results cover only the supplied fills. They do not prove first-ever "
        "trade coverage or account-wide ledger completeness."
    )


@dataclass
class _SymbolState:
    symbol: str
    base_asset: str
    quote_asset: str
    trade_count: int = 0
    matched_sell_quantity: Decimal = _ZERO
    realized_pnl_quote: Decimal = _ZERO
    lots: list[list[Decimal]] | None = None
    issues: list[str] | None = None

    def __post_init__(self) -> None:
        self.lots = []
        self.issues = []


def _valid_amount(value: object, field: str, *, positive: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, Decimal):
        raise ValueError(f"{field} must be a Decimal.")
    if not value.is_finite() or value < 0 or (positive and value <= 0):
        qualifier = "positive" if positive else "non-negative"
        raise ValueError(f"{field} must be finite and {qualifier}.")
    return value


def _normalize_symbol_assets(
    symbol_assets: Mapping[str, tuple[str, str]],
) -> dict[str, tuple[str, str]]:
    if not isinstance(symbol_assets, Mapping) or not symbol_assets:
        raise ValueError("symbol_assets must map each imported symbol to (base, quote).")
    normalized: dict[str, tuple[str, str]] = {}
    for raw_symbol, assets in symbol_assets.items():
        if not isinstance(raw_symbol, str):
            raise ValueError("Every symbol_assets key must be a string.")
        symbol = raw_symbol.strip().upper()
        if not symbol or not symbol.isalnum() or symbol in normalized:
            raise ValueError("symbol_assets contains an invalid or duplicate symbol.")
        if (not isinstance(assets, tuple) or len(assets) != 2
                or any(not isinstance(item, str) for item in assets)):
            raise ValueError("Each symbol asset mapping must be a (base_asset, quote_asset) tuple.")
        base, quote = (item.strip().upper() for item in assets)
        if (not base or not quote or not base.isalnum() or not quote.isalnum()
                or base == quote or symbol != base + quote):
            raise ValueError(f"Asset mapping for {symbol} is inconsistent.")
        normalized[symbol] = (base, quote)
    return normalized


def _validate_fill_identity(fill: SpotTradeFill) -> None:
    if not isinstance(fill.symbol, str) or not fill.symbol.isalnum() or fill.symbol != fill.symbol.upper():
        raise ValueError("fill symbol must be an uppercase alphanumeric pair.")
    for field, value in (("trade_id", fill.trade_id), ("timestamp_ms", fill.timestamp_ms)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{field} must be a non-negative integer.")
    if not isinstance(fill.is_buyer, bool):
        raise ValueError("is_buyer must be a boolean.")
    if not isinstance(fill.commission_asset, str):
        raise ValueError("commission_asset must be a string.")


def calculate_spot_realized_pnl_fifo(
    fills: Sequence[SpotTradeFill],
    *,
    symbol_assets: Mapping[str, tuple[str, str]],
) -> FIFORealizedPnLReport:
    """Calculate FIFO realized PnL independently for each supplied Spot symbol.

    Buy-side base commissions reduce received base quantity; quote commissions
    increase acquisition cost. Sell-side base commissions increase disposed
    base quantity; quote commissions reduce proceeds. A fee in a third asset
    marks the result incomplete because its historical quote value is unknown.

    A sell that exceeds locally known FIFO inventory is only partially matched
    and marks that symbol incomplete. This commonly signals that earlier buys
    are outside the imported history window.
    """
    if not isinstance(fills, (tuple, list)):
        raise ValueError("fills must be a tuple or list of SpotTradeFill records.")
    if any(not isinstance(item, SpotTradeFill) for item in fills):
        raise ValueError("Every fill must be a normalized SpotTradeFill.")
    for item in fills:
        _validate_fill_identity(item)

    mappings = _normalize_symbol_assets(symbol_assets)
    ordered = sorted(fills, key=lambda item: (item.timestamp_ms, item.symbol, item.trade_id))
    states: dict[str, _SymbolState] = {}
    seen: set[tuple[str, int]] = set()

    for fill in ordered:
        mapping = mappings.get(fill.symbol)
        if mapping is None:
            raise ValueError(f"No base/quote asset mapping was supplied for {fill.symbol}.")
        base, quote = mapping
        state = states.setdefault(fill.symbol, _SymbolState(fill.symbol, base, quote))
        key = (fill.symbol, fill.trade_id)
        if key in seen:
            raise ValueError(f"Duplicate trade fill detected for {fill.symbol}.")
        seen.add(key)

        _valid_amount(fill.price, "price", positive=True)
        quantity = _valid_amount(fill.quantity, "quantity", positive=True)
        quote_quantity = _valid_amount(fill.quote_quantity, "quote_quantity", positive=True)
        commission = _valid_amount(fill.commission, "commission")
        fee_asset = fill.commission_asset.strip().upper()
        if not fee_asset or not fee_asset.isalnum():
            raise ValueError("commission_asset must be a valid asset code.")
        state.trade_count += 1

        assert state.lots is not None and state.issues is not None
        if fill.is_buyer:
            received_base = quantity
            acquisition_cost = quote_quantity
            if commission > 0 and fee_asset == base:
                received_base -= commission
                if received_base <= 0:
                    state.issues.append("base_commission_consumes_entire_buy")
                    continue
            elif commission > 0 and fee_asset == quote:
                acquisition_cost += commission
            elif commission > 0:
                state.issues.append("third_asset_commission_not_valued")

            state.lots.append([received_base, acquisition_cost / received_base])
            continue

        disposed_base = quantity
        net_proceeds = quote_quantity
        if commission > 0 and fee_asset == base:
            disposed_base += commission
        elif commission > 0 and fee_asset == quote:
            net_proceeds -= commission
            if net_proceeds < 0:
                state.issues.append("quote_commission_exceeds_sell_proceeds")
                continue
        elif commission > 0:
            state.issues.append("third_asset_commission_not_valued")

        proceeds_per_base = net_proceeds / disposed_base
        remaining = disposed_base
        while remaining > 0 and state.lots:
            lot_quantity, unit_cost = state.lots[0]
            matched = min(remaining, lot_quantity)
            state.realized_pnl_quote += matched * (proceeds_per_base - unit_cost)
            state.matched_sell_quantity += matched
            remaining -= matched
            lot_quantity -= matched
            if lot_quantity == 0:
                state.lots.pop(0)
            else:
                state.lots[0][0] = lot_quantity
        if remaining > 0:
            state.issues.append("sell_exceeds_known_fifo_inventory")

    reports: list[SymbolRealizedPnL] = []
    for symbol in sorted(states):
        state = states[symbol]
        assert state.lots is not None and state.issues is not None
        reports.append(SymbolRealizedPnL(
            symbol=state.symbol,
            base_asset=state.base_asset,
            quote_asset=state.quote_asset,
            trade_count=state.trade_count,
            matched_sell_quantity=state.matched_sell_quantity,
            open_quantity=sum((lot[0] for lot in state.lots), _ZERO),
            realized_pnl_quote=state.realized_pnl_quote,
            calculation_complete=not state.issues,
            issues=tuple(sorted(set(state.issues))),
        ))

    return FIFORealizedPnLReport(
        symbols=tuple(reports),
        calculation_complete=bool(reports) and all(
            item.calculation_complete for item in reports
        ),
    )
