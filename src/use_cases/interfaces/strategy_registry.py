"""StrategyRegistry interface for strategy management."""
from abc import ABC, abstractmethod
from typing import Optional

from src.domain.entities.strategy import TradingStrategy


class StrategyRegistry(ABC):
    @abstractmethod
    def register(self, strategy: TradingStrategy) -> None: ...
    @abstractmethod
    def unregister(self, strategy_id: str) -> None: ...
    @abstractmethod
    def get(self, strategy_id: str) -> Optional[TradingStrategy]: ...
    @abstractmethod
    def get_active_strategies(self) -> list[TradingStrategy]: ...
    @abstractmethod
    def get_all_strategies(self) -> list[TradingStrategy]: ...
