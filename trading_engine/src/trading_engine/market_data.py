"""Validated OHLCV market data types and Binance candle parsing."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Candle:
    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    close_time: int


def parse_candles(rows: list[list]) -> list[Candle]:
    """Convert Binance kline rows to typed candles and reject malformed values."""
    candles: list[Candle] = []
    for row in rows:
        if len(row) < 7:
            raise ValueError("A Binance kline row must contain at least 7 fields.")
        candle = Candle(
            open_time=int(row[0]),
            open=float(row[1]),
            high=float(row[2]),
            low=float(row[3]),
            close=float(row[4]),
            volume=float(row[5]),
            close_time=int(row[6]),
        )
        numeric_values = (
            candle.open, candle.high, candle.low, candle.close, candle.volume
        )
        if not all(math.isfinite(value) for value in numeric_values):
            raise ValueError("Candle prices and volume must be finite numbers.")
        if candle.open_time < 0 or candle.close_time < candle.open_time:
            raise ValueError("Candle timestamps are invalid.")
        if min(candle.open, candle.high, candle.low, candle.close) <= 0:
            raise ValueError("Candle prices must be positive.")
        if candle.volume < 0 or candle.high < candle.low:
            raise ValueError("Candle range or volume is invalid.")
        if candle.high < max(candle.open, candle.close):
            raise ValueError("Candle high is below its open or close.")
        if candle.low > min(candle.open, candle.close):
            raise ValueError("Candle low is above its open or close.")
        candles.append(candle)
    return candles
