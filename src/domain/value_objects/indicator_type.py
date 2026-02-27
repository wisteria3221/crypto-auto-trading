"""IndicatorType value object for technical indicator types."""
from enum import Enum


class IndicatorType(Enum):
    """Supported technical indicator types."""

    SMA = "sma"
    EMA = "ema"
    RSI = "rsi"
    MACD = "macd"
    BB = "bb"
    ATR = "atr"
    STOCH = "stoch"
    VWAP = "vwap"
