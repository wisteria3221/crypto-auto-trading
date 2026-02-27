"""ExchangeGateway interface for exchange API communication."""
from abc import ABC, abstractmethod
from typing import Callable

from src.domain.entities.config import ExchangeConfig
from src.domain.entities.market_data import CurrencyPair, OHLCV, OrderBook
from src.domain.entities.order import Order
from src.domain.entities.portfolio import Balance
from src.domain.value_objects.order_types import OrderStatus
from src.domain.value_objects.timeframe import Timeframe


class ExchangeGateway(ABC):
    """Abstract interface for exchange connectivity."""

    @abstractmethod
    async def connect(self, exchange_id: str, config: ExchangeConfig) -> None: ...

    @abstractmethod
    async def disconnect(self, exchange_id: str) -> None: ...

    @abstractmethod
    async def subscribe_ticks(self, pairs: list[CurrencyPair], callback: Callable) -> None: ...

    @abstractmethod
    async def fetch_orderbook(self, pair: CurrencyPair) -> OrderBook: ...

    @abstractmethod
    async def fetch_ohlcv(self, pair: CurrencyPair, timeframe: Timeframe, limit: int) -> list[OHLCV]: ...

    @abstractmethod
    async def place_order(self, order: Order) -> Order: ...

    @abstractmethod
    async def cancel_order(self, exchange_order_id: str) -> bool: ...

    @abstractmethod
    async def get_order_status(self, exchange_order_id: str) -> OrderStatus: ...

    @abstractmethod
    async def fetch_balances(self) -> dict[str, Balance]: ...

    @abstractmethod
    def is_connected(self) -> bool: ...
