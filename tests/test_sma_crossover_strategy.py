"""Test SMA Crossover strategy implementation."""
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import SignalType, StrategyParameter
from src.domain.value_objects.timeframe import Timeframe
from src.frameworks.strategies.sma_crossover_strategy import SMACrossoverStrategy
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator


@pytest.fixture
def currency_pair():
    """Create a sample currency pair."""
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


@pytest.fixture
def mock_indicator_calculator():
    """Create a mock indicator calculator."""
    return AsyncMock(spec=IndicatorCalculator)


@pytest.fixture
def sma_crossover_strategy(currency_pair, mock_indicator_calculator):
    """Create an SMA Crossover strategy instance."""
    return SMACrossoverStrategy(
        strategy_id="sma-crossover-1",
        currency_pair=currency_pair,
        timeframe=Timeframe.M15,
        short_period=10,
        long_period=20,
        indicator_calculator=mock_indicator_calculator
    )


@pytest.fixture
def sample_ohlcv_data():
    """Generate sample OHLCV data for testing."""
    base_time = datetime.now(timezone.utc) - timedelta(hours=10)
    data = []

    for i in range(50):
        timestamp = base_time + timedelta(minutes=15 * i)
        # Generate simple trending price data
        price = Decimal("50000") + Decimal(str(i * 100))

        data.append(OHLCV(
            currency_pair=CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck"),
            timeframe=Timeframe.M15,
            open=price,
            high=price + Decimal("50"),
            low=price - Decimal("50"),
            close=price,
            volume=Decimal("10.5"),
            timestamp=timestamp,
            is_closed=True
        ))

    return data


def test_strategy_initialization(sma_crossover_strategy, currency_pair):
    """Test strategy is properly initialized with correct parameters."""
    assert sma_crossover_strategy.strategy_id == "sma-crossover-1"
    assert sma_crossover_strategy.name == "SMA Crossover"
    assert sma_crossover_strategy.is_active is True

    # Check parameters
    assert "short_period" in sma_crossover_strategy.parameters
    assert sma_crossover_strategy.parameters["short_period"].value == 10

    assert "long_period" in sma_crossover_strategy.parameters
    assert sma_crossover_strategy.parameters["long_period"].value == 20

    # Check target pairs and timeframes
    assert len(sma_crossover_strategy.target_pairs) == 1
    assert sma_crossover_strategy.target_pairs[0] == currency_pair

    assert len(sma_crossover_strategy.target_timeframes) == 1
    assert sma_crossover_strategy.target_timeframes[0] == Timeframe.M15


def test_validate_parameters_valid(sma_crossover_strategy):
    """Test parameter validation passes for valid parameters."""
    assert sma_crossover_strategy.validate_parameters() is True


def test_validate_parameters_invalid_short_greater_than_long(currency_pair, mock_indicator_calculator):
    """Test parameter validation fails when short period > long period."""
    strategy = SMACrossoverStrategy(
        strategy_id="invalid-sma",
        currency_pair=currency_pair,
        timeframe=Timeframe.M15,
        short_period=30,
        long_period=20,
        indicator_calculator=mock_indicator_calculator
    )

    assert strategy.validate_parameters() is False


def test_validate_parameters_invalid_periods_too_small(currency_pair, mock_indicator_calculator):
    """Test parameter validation fails for periods below minimum."""
    strategy = SMACrossoverStrategy(
        strategy_id="invalid-sma",
        currency_pair=currency_pair,
        timeframe=Timeframe.M15,
        short_period=1,
        long_period=2,
        indicator_calculator=mock_indicator_calculator
    )

    assert strategy.validate_parameters() is False


@pytest.mark.asyncio
async def test_evaluate_golden_cross_generates_buy_signal(
    sma_crossover_strategy, sample_ohlcv_data, mock_indicator_calculator
):
    """Test that a golden cross (short SMA crosses above long SMA) generates a BUY signal."""
    # Setup: Configure mock to return SMA values indicating a golden cross
    # At the last data point, short SMA should be > long SMA
    # At the previous data point, short SMA should be < long SMA

    short_sma_values = [Decimal("49000")] * 48 + [Decimal("50500"), Decimal("51000")]
    long_sma_values = [Decimal("50000")] * 48 + [Decimal("50800"), Decimal("50900")]

    # Mock the indicator calculator to return these values
    mock_indicator_calculator.calculate.side_effect = [
        # First call for short SMA
        MagicMock(values={"sma": short_sma_values}),
        # Second call for long SMA
        MagicMock(values={"sma": long_sma_values})
    ]

    signal = await sma_crossover_strategy.evaluate(sample_ohlcv_data)

    assert signal is not None
    assert signal.signal_type == SignalType.BUY
    assert signal.strategy_id == sma_crossover_strategy.strategy_id
    assert signal.confidence > 0.0
    assert signal.is_valid() is True


@pytest.mark.asyncio
async def test_evaluate_death_cross_generates_sell_signal(
    sma_crossover_strategy, sample_ohlcv_data, mock_indicator_calculator
):
    """Test that a death cross (short SMA crosses below long SMA) generates a SELL signal."""
    # Setup: Configure mock to return SMA values indicating a death cross
    # At the last data point, short SMA should be < long SMA
    # At the previous data point, short SMA should be > long SMA

    short_sma_values = [Decimal("51000")] * 48 + [Decimal("50500"), Decimal("49000")]
    long_sma_values = [Decimal("50000")] * 48 + [Decimal("50200"), Decimal("50100")]

    mock_indicator_calculator.calculate.side_effect = [
        MagicMock(values={"sma": short_sma_values}),
        MagicMock(values={"sma": long_sma_values})
    ]

    signal = await sma_crossover_strategy.evaluate(sample_ohlcv_data)

    assert signal is not None
    assert signal.signal_type == SignalType.SELL
    assert signal.strategy_id == sma_crossover_strategy.strategy_id
    assert signal.confidence > 0.0


@pytest.mark.asyncio
async def test_evaluate_no_crossover_returns_none(
    sma_crossover_strategy, sample_ohlcv_data, mock_indicator_calculator
):
    """Test that no signal is generated when there's no crossover."""
    # Short SMA consistently below long SMA (no crossover)
    short_sma_values = [Decimal("49000")] * 50
    long_sma_values = [Decimal("50000")] * 50

    mock_indicator_calculator.calculate.side_effect = [
        MagicMock(values={"sma": short_sma_values}),
        MagicMock(values={"sma": long_sma_values})
    ]

    signal = await sma_crossover_strategy.evaluate(sample_ohlcv_data)

    assert signal is None


@pytest.mark.asyncio
async def test_evaluate_insufficient_data_returns_none(
    sma_crossover_strategy, mock_indicator_calculator
):
    """Test that no signal is generated when there's insufficient data."""
    # Only 10 candles, but long_period is 20
    insufficient_data = []
    base_time = datetime.now(timezone.utc)

    for i in range(10):
        timestamp = base_time + timedelta(minutes=15 * i)
        insufficient_data.append(OHLCV(
            currency_pair=CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck"),
            timeframe=Timeframe.M15,
            open=Decimal("50000"),
            high=Decimal("50100"),
            low=Decimal("49900"),
            close=Decimal("50000"),
            volume=Decimal("10.5"),
            timestamp=timestamp,
            is_closed=True
        ))

    signal = await sma_crossover_strategy.evaluate(insufficient_data)

    assert signal is None


@pytest.mark.asyncio
async def test_evaluate_with_none_sma_values_returns_none(
    sma_crossover_strategy, sample_ohlcv_data, mock_indicator_calculator
):
    """Test that no signal is generated when SMA values contain None."""
    # SMA values with None at critical positions
    short_sma_values = [None] * 10 + [Decimal("50000")] * 40
    long_sma_values = [None] * 20 + [Decimal("50000")] * 30

    mock_indicator_calculator.calculate.side_effect = [
        MagicMock(values={"sma": short_sma_values}),
        MagicMock(values={"sma": long_sma_values})
    ]

    signal = await sma_crossover_strategy.evaluate(sample_ohlcv_data)

    # Should handle None values gracefully
    assert signal is None


@pytest.mark.asyncio
async def test_evaluate_calculates_recommended_quantity(
    sma_crossover_strategy, sample_ohlcv_data, mock_indicator_calculator
):
    """Test that the strategy calculates a recommended quantity for signals."""
    short_sma_values = [Decimal("49000")] * 48 + [Decimal("50500"), Decimal("51000")]
    long_sma_values = [Decimal("50000")] * 48 + [Decimal("50800"), Decimal("50900")]

    mock_indicator_calculator.calculate.side_effect = [
        MagicMock(values={"sma": short_sma_values}),
        MagicMock(values={"sma": long_sma_values})
    ]

    signal = await sma_crossover_strategy.evaluate(sample_ohlcv_data)

    assert signal is not None
    assert signal.recommended_quantity > Decimal("0")


@pytest.mark.asyncio
async def test_evaluate_signal_contains_metadata(
    sma_crossover_strategy, sample_ohlcv_data, mock_indicator_calculator
):
    """Test that generated signals contain relevant metadata."""
    short_sma_values = [Decimal("49000")] * 48 + [Decimal("50500"), Decimal("51000")]
    long_sma_values = [Decimal("50000")] * 48 + [Decimal("50800"), Decimal("50900")]

    mock_indicator_calculator.calculate.side_effect = [
        MagicMock(values={"sma": short_sma_values}),
        MagicMock(values={"sma": long_sma_values})
    ]

    signal = await sma_crossover_strategy.evaluate(sample_ohlcv_data)

    assert signal is not None
    assert "short_sma" in signal.metadata
    assert "long_sma" in signal.metadata
    assert "crossover_type" in signal.metadata


def test_strategy_description_contains_parameters(sma_crossover_strategy):
    """Test that strategy description contains information about parameters."""
    assert "10" in sma_crossover_strategy.description
    assert "20" in sma_crossover_strategy.description
