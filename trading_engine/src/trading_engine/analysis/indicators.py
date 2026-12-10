"""Small, dependency-free technical indicators for research and testing."""
from collections.abc import Sequence


def sma(values: Sequence[float], period: int) -> float:
    if period <= 0:
        raise ValueError("period must be positive")
    if len(values) < period:
        raise ValueError("not enough values for SMA")
    window = values[-period:]
    return sum(window) / period


def rsi(values: Sequence[float], period: int = 14) -> float:
    """Window-based RSI; returns 100 with gains only and 50 for a flat window."""
    if period <= 0:
        raise ValueError("period must be positive")
    if len(values) < period + 1:
        raise ValueError("not enough values for RSI")
    changes = [values[i] - values[i - 1] for i in range(len(values) - period, len(values))]
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    average_gain = sum(gains) / period
    average_loss = sum(losses) / period
    if average_loss == 0:
        return 50.0 if average_gain == 0 else 100.0
    relative_strength = average_gain / average_loss
    return 100.0 - (100.0 / (1.0 + relative_strength))
