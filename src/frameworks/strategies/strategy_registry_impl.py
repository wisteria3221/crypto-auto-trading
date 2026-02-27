"""Strategy registry implementation for managing trading strategies."""
import threading
from typing import Optional

from src.domain.entities.strategy import TradingStrategy
from src.use_cases.interfaces.strategy_registry import StrategyRegistry


class StrategyRegistryImpl(StrategyRegistry):
    """Thread-safe in-memory implementation of strategy registry."""

    def __init__(self):
        """Initialize the strategy registry with an empty strategy dictionary."""
        self._strategies: dict[str, TradingStrategy] = {}
        self._lock = threading.RLock()

    def register(self, strategy: TradingStrategy) -> None:
        """Register a new strategy or update an existing one.

        Args:
            strategy: TradingStrategy instance to register
        """
        with self._lock:
            self._strategies[strategy.strategy_id] = strategy

    def unregister(self, strategy_id: str) -> None:
        """Unregister a strategy by its ID.

        Args:
            strategy_id: ID of the strategy to unregister
        """
        with self._lock:
            self._strategies.pop(strategy_id, None)

    def get(self, strategy_id: str) -> Optional[TradingStrategy]:
        """Get a strategy by its ID.

        Args:
            strategy_id: ID of the strategy to retrieve

        Returns:
            TradingStrategy if found, None otherwise
        """
        with self._lock:
            return self._strategies.get(strategy_id)

    def get_active_strategies(self) -> list[TradingStrategy]:
        """Get all active strategies.

        Returns:
            List of active TradingStrategy instances
        """
        with self._lock:
            return [
                strategy for strategy in self._strategies.values()
                if strategy.is_active
            ]

    def get_all_strategies(self) -> list[TradingStrategy]:
        """Get all registered strategies (active and inactive).

        Returns:
            List of all registered TradingStrategy instances
        """
        with self._lock:
            return list(self._strategies.values())
