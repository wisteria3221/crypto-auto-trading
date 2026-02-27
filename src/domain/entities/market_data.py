"""Market data entities: CurrencyPair, Tick, OHLCV, OrderBookEntry, OrderBook."""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from src.domain.value_objects.timeframe import Timeframe


@dataclass(frozen=True)
class CurrencyPair:
    """Currency trading pair."""

    base: str
    quote: str
    exchange_id: str

    @property
    def symbol(self) -> str:
        return f"{self.base}/{self.quote}"


@dataclass
class Tick:
    """Real-time price tick."""

    currency_pair: CurrencyPair
    price: Decimal
    volume: Decimal
    timestamp: datetime
    bid: Decimal
    ask: Decimal
    exchange_id: str


@dataclass
class OHLCV:
    """Open-High-Low-Close-Volume candlestick."""

    currency_pair: CurrencyPair
    timeframe: Timeframe
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    timestamp: datetime
    is_closed: bool


@dataclass(frozen=True)
class OrderBookEntry:
    """Single order book entry (bid or ask)."""

    price: Decimal
    amount: Decimal


@dataclass
class OrderBook:
    """Order book snapshot."""

    currency_pair: CurrencyPair
    bids: list[OrderBookEntry]
    asks: list[OrderBookEntry]
    timestamp: datetime
    exchange_id: str
