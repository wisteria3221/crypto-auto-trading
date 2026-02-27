"""Tests for PandasTaIndicatorCalculator (Task 9.1)."""
import pytest
from datetime import datetime, timezone
from decimal import Decimal

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import IndicatorResult
from src.domain.value_objects.indicator_type import IndicatorType
from src.domain.value_objects.timeframe import Timeframe
from src.frameworks.indicators.pandas_ta_calculator import PandasTaIndicatorCalculator


@pytest.fixture
def sample_ohlcv_data() -> list[OHLCV]:
    """Generate sample OHLCV data for testing indicators."""
    pair = CurrencyPair(base="BTC", quote="USDT", exchange_id="binance")
    base_time = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    # Generate 50 candles with realistic price movements
    data = []
    base_price = Decimal("50000")
    for i in range(50):
        price_change = Decimal(str((i % 10 - 5) * 100))  # Simple oscillation
        open_price = base_price + price_change
        close_price = open_price + Decimal("50")
        high_price = max(open_price, close_price) + Decimal("25")
        low_price = min(open_price, close_price) - Decimal("25")

        ohlcv = OHLCV(
            currency_pair=pair,
            timeframe=Timeframe.M1,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=Decimal("100.5"),
            timestamp=base_time.replace(minute=i),
            is_closed=True
        )
        data.append(ohlcv)

    return data


@pytest.mark.unit
class TestPandasTaCalculatorSMA:
    """Test SMA (Simple Moving Average) calculation."""

    @pytest.mark.asyncio
    async def test_sma_calculation(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """SMA should calculate simple moving average correctly."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            indicator_type=IndicatorType.SMA,
            data=sample_ohlcv_data,
            params={"period": 10}
        )

        assert isinstance(result, IndicatorResult)
        assert result.indicator_type == IndicatorType.SMA
        assert "sma" in result.values
        assert isinstance(result.values["sma"], list)
        assert len(result.values["sma"]) == len(sample_ohlcv_data)
        assert result.parameters == {"period": 10}

    @pytest.mark.asyncio
    async def test_sma_with_different_periods(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """SMA should handle different period parameters."""
        calculator = PandasTaIndicatorCalculator()

        result_20 = await calculator.calculate(
            IndicatorType.SMA, sample_ohlcv_data, {"period": 20}
        )
        result_5 = await calculator.calculate(
            IndicatorType.SMA, sample_ohlcv_data, {"period": 5}
        )

        # Different periods should produce different results
        assert result_20.values["sma"] != result_5.values["sma"]
        assert result_20.parameters["period"] == 20
        assert result_5.parameters["period"] == 5


@pytest.mark.unit
class TestPandasTaCalculatorEMA:
    """Test EMA (Exponential Moving Average) calculation."""

    @pytest.mark.asyncio
    async def test_ema_calculation(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """EMA should calculate exponential moving average correctly."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            indicator_type=IndicatorType.EMA,
            data=sample_ohlcv_data,
            params={"period": 12}
        )

        assert result.indicator_type == IndicatorType.EMA
        assert "ema" in result.values
        assert isinstance(result.values["ema"], list)
        assert len(result.values["ema"]) == len(sample_ohlcv_data)


@pytest.mark.unit
class TestPandasTaCalculatorRSI:
    """Test RSI (Relative Strength Index) calculation."""

    @pytest.mark.asyncio
    async def test_rsi_calculation(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """RSI should calculate relative strength index correctly."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            indicator_type=IndicatorType.RSI,
            data=sample_ohlcv_data,
            params={"period": 14}
        )

        assert result.indicator_type == IndicatorType.RSI
        assert "rsi" in result.values
        assert isinstance(result.values["rsi"], list)
        # RSI values should be between 0 and 100
        for value in result.values["rsi"]:
            if value is not None:
                assert 0 <= value <= 100

    @pytest.mark.asyncio
    async def test_rsi_default_period(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """RSI should use default period of 14 if not specified."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            IndicatorType.RSI, sample_ohlcv_data, {}
        )

        assert result.parameters["period"] == 14


@pytest.mark.unit
class TestPandasTaCalculatorMACD:
    """Test MACD (Moving Average Convergence Divergence) calculation."""

    @pytest.mark.asyncio
    async def test_macd_calculation(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """MACD should calculate three lines: macd, signal, histogram."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            indicator_type=IndicatorType.MACD,
            data=sample_ohlcv_data,
            params={"fast": 12, "slow": 26, "signal": 9}
        )

        assert result.indicator_type == IndicatorType.MACD
        assert "macd" in result.values
        assert "signal" in result.values
        assert "histogram" in result.values
        assert all(isinstance(result.values[k], list) for k in ["macd", "signal", "histogram"])


@pytest.mark.unit
class TestPandasTaCalculatorBB:
    """Test BB (Bollinger Bands) calculation."""

    @pytest.mark.asyncio
    async def test_bb_calculation(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """BB should calculate upper, middle, and lower bands."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            indicator_type=IndicatorType.BB,
            data=sample_ohlcv_data,
            params={"period": 20, "std_dev": 2.0}
        )

        assert result.indicator_type == IndicatorType.BB
        assert "upper" in result.values
        assert "middle" in result.values
        assert "lower" in result.values
        assert all(isinstance(result.values[k], list) for k in ["upper", "middle", "lower"])


@pytest.mark.unit
class TestPandasTaCalculatorATR:
    """Test ATR (Average True Range) calculation."""

    @pytest.mark.asyncio
    async def test_atr_calculation(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """ATR should calculate average true range."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            indicator_type=IndicatorType.ATR,
            data=sample_ohlcv_data,
            params={"period": 14}
        )

        assert result.indicator_type == IndicatorType.ATR
        assert "atr" in result.values
        assert isinstance(result.values["atr"], list)


@pytest.mark.unit
class TestPandasTaCalculatorSTOCH:
    """Test STOCH (Stochastic Oscillator) calculation."""

    @pytest.mark.asyncio
    async def test_stoch_calculation(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """STOCH should calculate %K and %D lines."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            indicator_type=IndicatorType.STOCH,
            data=sample_ohlcv_data,
            params={"k_period": 14, "d_period": 3}
        )

        assert result.indicator_type == IndicatorType.STOCH
        assert "k" in result.values
        assert "d" in result.values
        assert all(isinstance(result.values[k], list) for k in ["k", "d"])


@pytest.mark.unit
class TestPandasTaCalculatorVWAP:
    """Test VWAP (Volume Weighted Average Price) calculation."""

    @pytest.mark.asyncio
    async def test_vwap_calculation(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """VWAP should calculate volume weighted average price."""
        calculator = PandasTaIndicatorCalculator()

        result = await calculator.calculate(
            indicator_type=IndicatorType.VWAP,
            data=sample_ohlcv_data,
            params={}
        )

        assert result.indicator_type == IndicatorType.VWAP
        assert "vwap" in result.values
        assert isinstance(result.values["vwap"], list)


@pytest.mark.unit
class TestPandasTaCalculatorBatch:
    """Test batch calculation of multiple indicators."""

    @pytest.mark.asyncio
    async def test_calculate_batch(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """Batch calculation should calculate multiple indicators efficiently."""
        calculator = PandasTaIndicatorCalculator()

        indicators = [
            {"indicator_type": IndicatorType.SMA, "params": {"period": 10}},
            {"indicator_type": IndicatorType.RSI, "params": {"period": 14}},
            {"indicator_type": IndicatorType.MACD, "params": {"fast": 12, "slow": 26, "signal": 9}}
        ]

        results = await calculator.calculate_batch(indicators, sample_ohlcv_data)

        assert len(results) == 3
        assert results[0].indicator_type == IndicatorType.SMA
        assert results[1].indicator_type == IndicatorType.RSI
        assert results[2].indicator_type == IndicatorType.MACD

    @pytest.mark.asyncio
    async def test_batch_empty_list(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """Batch calculation with empty list should return empty results."""
        calculator = PandasTaIndicatorCalculator()

        results = await calculator.calculate_batch([], sample_ohlcv_data)

        assert results == []


@pytest.mark.unit
class TestPandasTaCalculatorEdgeCases:
    """Test edge cases and error handling."""

    @pytest.mark.asyncio
    async def test_insufficient_data(self) -> None:
        """Calculator should handle insufficient data gracefully."""
        calculator = PandasTaIndicatorCalculator()
        pair = CurrencyPair(base="BTC", quote="USDT", exchange_id="binance")

        # Only 5 data points
        short_data = [
            OHLCV(
                currency_pair=pair,
                timeframe=Timeframe.M1,
                open=Decimal("50000"),
                high=Decimal("50100"),
                low=Decimal("49900"),
                close=Decimal("50050"),
                volume=Decimal("10"),
                timestamp=datetime(2026, 1, 1, 0, i, 0, tzinfo=timezone.utc),
                is_closed=True
            )
            for i in range(5)
        ]

        # Should not raise error but may return None values for early periods
        result = await calculator.calculate(
            IndicatorType.SMA, short_data, {"period": 10}
        )

        assert result.indicator_type == IndicatorType.SMA
        assert "sma" in result.values

    @pytest.mark.asyncio
    async def test_empty_data(self) -> None:
        """Calculator should handle empty data list."""
        calculator = PandasTaIndicatorCalculator()

        with pytest.raises(ValueError, match="data list cannot be empty"):
            await calculator.calculate(IndicatorType.SMA, [], {"period": 10})

    @pytest.mark.asyncio
    async def test_unsupported_indicator(self, sample_ohlcv_data: list[OHLCV]) -> None:
        """Calculator should raise error for unsupported indicator types."""
        calculator = PandasTaIndicatorCalculator()

        # Create a mock unsupported indicator type
        with pytest.raises((ValueError, NotImplementedError)):
            await calculator.calculate(
                indicator_type=None,  # type: ignore
                data=sample_ohlcv_data,
                params={}
            )
