"""Timeframe value object for OHLCV data intervals."""
from enum import Enum


class Timeframe(Enum):
    """Supported OHLCV timeframes."""

    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
