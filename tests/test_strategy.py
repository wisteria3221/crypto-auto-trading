"""
Tests for trading strategy entities.
TDD Phase: RED -> GREEN for Task 2.2.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pytest


class TestIndicatorType:
    """Test IndicatorType enum."""

    def test_has_required_members(self):
        from src.domain.value_objects.indicator_type import IndicatorType

        for name in ["SMA", "EMA", "RSI", "MACD", "BB", "ATR", "STOCH", "VWAP"]:
            assert hasattr(IndicatorType, name), f"IndicatorType must have {name}"

    def test_values_are_distinct(self):
        from src.domain.value_objects.indicator_type import IndicatorType

        values = [it.value for it in IndicatorType]
        assert len(values) == len(set(values))


class TestStrategyParameter:
    """Test StrategyParameter value object."""

    def test_creation(self):
        from src.domain.entities.strategy import StrategyParameter

        param = StrategyParameter(
            name="short_period",
            value=20,
            min_value=5.0,
            max_value=100.0,
            description="Short SMA period",
        )
        assert param.name == "short_period"
        assert param.value == 20
        assert param.min_value == 5.0
        assert param.max_value == 100.0

    def test_optional_min_max(self):
        from src.domain.entities.strategy import StrategyParameter

        param = StrategyParameter(
            name="mode",
            value="aggressive",
            description="Trading mode",
        )
        assert param.min_value is None
        assert param.max_value is None


class TestSignal:
    """Test Signal entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.strategy import Signal, SignalType

        signal = Signal(
            signal_id="sig-001",
            strategy_id="sma_cross",
            currency_pair=pair,
            signal_type=SignalType.BUY,
            recommended_quantity=Decimal("0.01"),
            confidence=0.85,
            price_at_signal=Decimal("5000000"),
            generated_at=datetime.now(timezone.utc),
            metadata={"reason": "golden_cross"},
        )
        assert signal.signal_type == SignalType.BUY
        assert signal.confidence == 0.85

    def test_signal_type_enum(self):
        from src.domain.entities.strategy import SignalType

        assert hasattr(SignalType, "BUY")
        assert hasattr(SignalType, "SELL")

    def test_is_valid_with_high_confidence(self, pair):
        from src.domain.entities.strategy import Signal, SignalType

        signal = Signal(
            signal_id="sig-002",
            strategy_id="sma_cross",
            currency_pair=pair,
            signal_type=SignalType.BUY,
            recommended_quantity=Decimal("0.01"),
            confidence=0.75,
            price_at_signal=Decimal("5000000"),
            generated_at=datetime.now(timezone.utc),
            metadata={},
        )
        assert signal.is_valid() is True

    def test_is_valid_with_zero_confidence(self, pair):
        from src.domain.entities.strategy import Signal, SignalType

        signal = Signal(
            signal_id="sig-003",
            strategy_id="sma_cross",
            currency_pair=pair,
            signal_type=SignalType.SELL,
            recommended_quantity=Decimal("0.01"),
            confidence=0.0,
            price_at_signal=Decimal("5000000"),
            generated_at=datetime.now(timezone.utc),
            metadata={},
        )
        assert signal.is_valid() is False


class TestIndicatorResult:
    """Test IndicatorResult entity."""

    def test_creation(self):
        from src.domain.entities.strategy import IndicatorResult
        from src.domain.value_objects.indicator_type import IndicatorType

        result = IndicatorResult(
            indicator_type=IndicatorType.SMA,
            values={"sma": Decimal("5000000")},
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 20},
        )
        assert result.indicator_type == IndicatorType.SMA
        assert result.values["sma"] == Decimal("5000000")


class TestTradingStrategy:
    """Test TradingStrategy entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.strategy import StrategyParameter, TradingStrategy
        from src.domain.value_objects.timeframe import Timeframe

        strategy = TradingStrategy(
            strategy_id="sma_cross",
            name="SMA Crossover",
            description="Simple moving average crossover strategy",
            parameters={
                "short_period": StrategyParameter(
                    name="short_period", value=20, min_value=5.0, max_value=100.0,
                    description="Short SMA period",
                ),
            },
            target_pairs=[pair],
            target_timeframes=[Timeframe.H1],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        assert strategy.strategy_id == "sma_cross"
        assert strategy.is_active is True

    def test_validate_parameters_returns_result(self, pair):
        from src.domain.entities.strategy import StrategyParameter, TradingStrategy
        from src.domain.value_objects.timeframe import Timeframe

        strategy = TradingStrategy(
            strategy_id="sma_cross",
            name="SMA Crossover",
            description="SMA crossover",
            parameters={
                "short_period": StrategyParameter(
                    name="short_period", value=20, min_value=5.0, max_value=100.0,
                    description="Short SMA period",
                ),
            },
            target_pairs=[pair],
            target_timeframes=[Timeframe.H1],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        result = strategy.validate_parameters()
        assert isinstance(result, bool)

    def test_validate_parameters_valid(self, pair):
        from src.domain.entities.strategy import StrategyParameter, TradingStrategy
        from src.domain.value_objects.timeframe import Timeframe

        strategy = TradingStrategy(
            strategy_id="sma_cross",
            name="SMA Crossover",
            description="SMA crossover",
            parameters={
                "short_period": StrategyParameter(
                    name="short_period", value=20, min_value=5.0, max_value=100.0,
                    description="Short SMA period",
                ),
            },
            target_pairs=[pair],
            target_timeframes=[Timeframe.H1],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        assert strategy.validate_parameters() is True

    def test_validate_parameters_out_of_range(self, pair):
        from src.domain.entities.strategy import StrategyParameter, TradingStrategy
        from src.domain.value_objects.timeframe import Timeframe

        strategy = TradingStrategy(
            strategy_id="sma_cross",
            name="SMA Crossover",
            description="SMA crossover",
            parameters={
                "short_period": StrategyParameter(
                    name="short_period", value=200, min_value=5.0, max_value=100.0,
                    description="Short SMA period",
                ),
            },
            target_pairs=[pair],
            target_timeframes=[Timeframe.H1],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        assert strategy.validate_parameters() is False
