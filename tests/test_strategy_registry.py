"""Test strategy registry implementation."""
import pytest
from datetime import datetime, timezone
from decimal import Decimal

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.strategy import TradingStrategy, StrategyParameter
from src.domain.value_objects.timeframe import Timeframe
from src.frameworks.strategies.strategy_registry_impl import StrategyRegistryImpl


@pytest.fixture
def strategy_registry():
    """Create a fresh strategy registry instance."""
    return StrategyRegistryImpl()


@pytest.fixture
def sample_strategy():
    """Create a sample trading strategy for testing."""
    return TradingStrategy(
        strategy_id="test-strategy-1",
        name="Test Strategy",
        description="A test trading strategy",
        parameters={
            "test_param": StrategyParameter(
                name="test_param",
                value=10,
                description="Test parameter",
                min_value=1.0,
                max_value=100.0
            )
        },
        target_pairs=[
            CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")
        ],
        target_timeframes=[Timeframe.M5, Timeframe.M15],
        is_active=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )


@pytest.fixture
def inactive_strategy():
    """Create an inactive strategy for testing."""
    return TradingStrategy(
        strategy_id="test-strategy-2",
        name="Inactive Strategy",
        description="An inactive test strategy",
        parameters={},
        target_pairs=[
            CurrencyPair(base="ETH", quote="USDT", exchange_id="coincheck")
        ],
        target_timeframes=[Timeframe.M15],
        is_active=False,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )


def test_register_strategy(strategy_registry, sample_strategy):
    """Test registering a new strategy."""
    strategy_registry.register(sample_strategy)

    retrieved = strategy_registry.get(sample_strategy.strategy_id)
    assert retrieved is not None
    assert retrieved.strategy_id == sample_strategy.strategy_id
    assert retrieved.name == sample_strategy.name


def test_register_duplicate_strategy_replaces_existing(strategy_registry, sample_strategy):
    """Test that registering a strategy with the same ID replaces the existing one."""
    strategy_registry.register(sample_strategy)

    # Register a modified version with the same ID
    modified_strategy = TradingStrategy(
        strategy_id=sample_strategy.strategy_id,
        name="Modified Strategy",
        description="Modified description",
        parameters={},
        target_pairs=sample_strategy.target_pairs,
        target_timeframes=sample_strategy.target_timeframes,
        is_active=True,
        created_at=sample_strategy.created_at,
        updated_at=datetime.now(timezone.utc)
    )

    strategy_registry.register(modified_strategy)

    retrieved = strategy_registry.get(sample_strategy.strategy_id)
    assert retrieved.name == "Modified Strategy"


def test_unregister_strategy(strategy_registry, sample_strategy):
    """Test unregistering a strategy."""
    strategy_registry.register(sample_strategy)
    strategy_registry.unregister(sample_strategy.strategy_id)

    retrieved = strategy_registry.get(sample_strategy.strategy_id)
    assert retrieved is None


def test_unregister_nonexistent_strategy_does_not_raise(strategy_registry):
    """Test that unregistering a non-existent strategy does not raise an error."""
    # Should not raise an exception
    strategy_registry.unregister("nonexistent-id")


def test_get_nonexistent_strategy_returns_none(strategy_registry):
    """Test getting a non-existent strategy returns None."""
    retrieved = strategy_registry.get("nonexistent-id")
    assert retrieved is None


def test_get_active_strategies_returns_only_active(strategy_registry, sample_strategy, inactive_strategy):
    """Test get_active_strategies returns only active strategies."""
    strategy_registry.register(sample_strategy)
    strategy_registry.register(inactive_strategy)

    active_strategies = strategy_registry.get_active_strategies()

    assert len(active_strategies) == 1
    assert active_strategies[0].strategy_id == sample_strategy.strategy_id
    assert active_strategies[0].is_active is True


def test_get_active_strategies_empty_when_no_active(strategy_registry, inactive_strategy):
    """Test get_active_strategies returns empty list when no active strategies."""
    strategy_registry.register(inactive_strategy)

    active_strategies = strategy_registry.get_active_strategies()

    assert len(active_strategies) == 0


def test_get_active_strategies_returns_multiple(strategy_registry):
    """Test get_active_strategies returns multiple active strategies."""
    strategy1 = TradingStrategy(
        strategy_id="active-1",
        name="Active 1",
        description="First active strategy",
        parameters={},
        target_pairs=[CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")],
        target_timeframes=[Timeframe.M5],
        is_active=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    strategy2 = TradingStrategy(
        strategy_id="active-2",
        name="Active 2",
        description="Second active strategy",
        parameters={},
        target_pairs=[CurrencyPair(base="ETH", quote="USDT", exchange_id="coincheck")],
        target_timeframes=[Timeframe.M15],
        is_active=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    strategy_registry.register(strategy1)
    strategy_registry.register(strategy2)

    active_strategies = strategy_registry.get_active_strategies()

    assert len(active_strategies) == 2
    strategy_ids = {s.strategy_id for s in active_strategies}
    assert "active-1" in strategy_ids
    assert "active-2" in strategy_ids


def test_registry_is_thread_safe(strategy_registry, sample_strategy):
    """Test that registry operations are thread-safe (basic concurrency test)."""
    import threading

    def register_and_get():
        strategy_registry.register(sample_strategy)
        result = strategy_registry.get(sample_strategy.strategy_id)
        assert result is not None

    threads = [threading.Thread(target=register_and_get) for _ in range(10)]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    # Should still be retrievable
    retrieved = strategy_registry.get(sample_strategy.strategy_id)
    assert retrieved is not None
