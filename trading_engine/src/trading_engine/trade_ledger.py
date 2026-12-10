"""Strict normalization of Binance Spot trade fills for ledger ingestion."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any


@dataclass(frozen=True)
class SpotTradeFill:
    symbol: str
    trade_id: int
    order_id: int
    price: Decimal
    quantity: Decimal
    quote_quantity: Decimal
    commission: Decimal
    commission_asset: str
    timestamp_ms: int
    is_buyer: bool
    is_maker: bool


def _decimal_field(record: dict[str, Any], name: str, *, positive: bool = False) -> Decimal:
    value = record.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a decimal string.")
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"{name} is not a valid decimal.") from None
    if not parsed.is_finite() or parsed < 0 or (positive and parsed <= 0):
        raise ValueError(f"{name} must be finite and {'positive' if positive else 'non-negative'}.")
    return parsed


def normalize_spot_trade_fills(records: object, *, expected_symbol: str) -> tuple[SpotTradeFill, ...]:
    """Validate and normalize raw myTrades records without guessing fee conversion.

    Commission is preserved in its original asset. A commission paid in a
    non-quote asset must be valued separately at the relevant historical price
    before it can contribute to quote-denominated PnL.
    """
    symbol = expected_symbol.strip().upper()
    if not symbol or not symbol.isalnum():
        raise ValueError("expected_symbol must contain only letters and digits.")
    if not isinstance(records, list):
        raise ValueError("Trade records must be a list.")

    normalized: list[SpotTradeFill] = []
    seen_ids: set[int] = set()
    previous_id = -1
    previous_time = -1
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"Trade record {index} must be an object.")
        record_symbol = record.get("symbol")
        if record_symbol != symbol:
            raise ValueError(f"Trade record {index} has an unexpected symbol.")
        trade_id = record.get("id")
        order_id = record.get("orderId")
        timestamp = record.get("time")
        for name, value in (("id", trade_id), ("orderId", order_id), ("time", timestamp)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"Trade record {index}: {name} must be a non-negative integer.")
        if trade_id in seen_ids or trade_id <= previous_id:
            raise ValueError("Trade IDs must be unique and strictly increasing.")
        if timestamp < previous_time:
            raise ValueError("Trade timestamps must be chronological.")
        commission_asset = record.get("commissionAsset")
        if not isinstance(commission_asset, str) or not commission_asset.isalnum():
            raise ValueError(f"Trade record {index}: commissionAsset is invalid.")
        is_buyer = record.get("isBuyer")
        is_maker = record.get("isMaker")
        if not isinstance(is_buyer, bool) or not isinstance(is_maker, bool):
            raise ValueError(f"Trade record {index}: isBuyer and isMaker must be booleans.")

        normalized.append(SpotTradeFill(
            symbol=symbol,
            trade_id=trade_id,
            order_id=order_id,
            price=_decimal_field(record, "price", positive=True),
            quantity=_decimal_field(record, "qty", positive=True),
            quote_quantity=_decimal_field(record, "quoteQty"),
            commission=_decimal_field(record, "commission"),
            commission_asset=commission_asset.upper(),
            timestamp_ms=timestamp,
            is_buyer=is_buyer,
            is_maker=is_maker,
        ))
        seen_ids.add(trade_id)
        previous_id = trade_id
        previous_time = timestamp

    return tuple(normalized)
