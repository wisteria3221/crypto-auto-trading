"""Tests for indicator caching and async processing (Task 9.2)."""
import pytest
import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import IndicatorResult
from src.domain.value_objects.indicator_type import IndicatorType
from src.domain.value_objects.timeframe import Timeframe
from src.frameworks.indicators.cached_indicator_calculator import CachedIndicatorCalculator


@pytest.fixture
def sample_ohlcv_data() -> list[OHLCV]:
    """Generate sample OHLCV data."""
    pair = CurrencyPair(base="BTC", quote="USDT", exchange_id="binance")
    base_time = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

    data = []
    for i in range(30):
        data.append(OHLCV(
            currency_pair=pair,
            timeframe=Timeframe.M1,
            open=Decimal("50000"),
            high=Decimal("50100"),
            low=Decimal("49900"),
            close=Decimal("50050"),
            volume=Decimal("100"),
            timestamp=base_time.replace(minute=i),
            is_closed=True
        ))
    return data


@pytest.fixture
def mock_base_calculator() -> AsyncMock:
    """Create mock base calculator."""
    calculator = AsyncMock()

    async def mock_calculate(indicator_type, data, params):
        # Simulate CPU-intensive calculation delay
        await asyncio.sleep(0.1)
        return IndicatorResult(
            indicator_type=indicator_type,
            values={"test": [Decimal("1.0")]},
            timestamp=datetime.now(timezone.utc),
            parameters=params
        )

    calculator.calculate.side_effect = mock_calculate
    calculator.calculate_batch.return_value = []

    return calculator


@pytest.mark.unit
class TestIndicatorCaching:
    """Test indicator result caching functionality."""

    @pytest.mark.asyncio
    async def test_cache_hit_on_same_request(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Same indicator request should return cached result."""
        calculator = CachedIndicatorCalculator(mock_base_calculator)

        params = {"period": 10}

        # First call - cache miss
        result1 = await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)

        # Second call - cache hit
        result2 = await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)

        # Base calculator should only be called once
        assert mock_base_calculator.calculate.call_count == 1
        assert result1.indicator_type == result2.indicator_type
        assert result1.values == result2.values

    @pytest.mark.asyncio
    async def test_cache_miss_on_different_params(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Different parameters should cause cache miss."""
        calculator = CachedIndicatorCalculator(mock_base_calculator)

        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, {"period": 10})
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, {"period": 20})

        # Should call base calculator twice
        assert mock_base_calculator.calculate.call_count == 2

    @pytest.mark.asyncio
    async def test_cache_miss_on_different_data(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Different OHLCV data should cause cache miss."""
        calculator = CachedIndicatorCalculator(mock_base_calculator)

        params = {"period": 10}

        # First data set
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data[:20], params)

        # Different data set
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data[:25], params)

        # Should call base calculator twice
        assert mock_base_calculator.calculate.call_count == 2

    @pytest.mark.asyncio
    async def test_cache_key_generation(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Cache key should be generated from indicator type, data hash, and params."""
        calculator = CachedIndicatorCalculator(mock_base_calculator)

        # These should generate the same cache key
        await calculator.calculate(IndicatorType.RSI, sample_ohlcv_data, {"period": 14})
        await calculator.calculate(IndicatorType.RSI, sample_ohlcv_data, {"period": 14})

        assert mock_base_calculator.calculate.call_count == 1

        # Different indicator type should generate different cache key
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, {"period": 14})

        assert mock_base_calculator.calculate.call_count == 2


@pytest.mark.unit
class TestAsyncProcessing:
    """Test async processing for CPU-intensive calculations."""

    @pytest.mark.asyncio
    async def test_calculation_runs_in_thread_pool(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """CPU-intensive calculations should run in thread pool."""
        calculator = CachedIndicatorCalculator(mock_base_calculator, use_thread_pool=True)

        result = await calculator.calculate(
            IndicatorType.SMA, sample_ohlcv_data, {"period": 10}
        )

        assert result is not None
        assert mock_base_calculator.calculate.call_count == 1

    @pytest.mark.asyncio
    async def test_concurrent_calculations(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Multiple concurrent calculations should be handled properly."""
        calculator = CachedIndicatorCalculator(mock_base_calculator)

        # Launch 3 concurrent calculations with different parameters
        tasks = [
            calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, {"period": 10}),
            calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, {"period": 20}),
            calculator.calculate(IndicatorType.RSI, sample_ohlcv_data, {"period": 14}),
        ]

        results = await asyncio.gather(*tasks)

        assert len(results) == 3
        assert all(isinstance(r, IndicatorResult) for r in results)
        # All should have been calculated (cache miss)
        assert mock_base_calculator.calculate.call_count == 3

    @pytest.mark.asyncio
    async def test_concurrent_same_request_deduplication(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Concurrent identical requests should only calculate once."""
        calculator = CachedIndicatorCalculator(mock_base_calculator, deduplicate=True)

        # Launch 5 identical concurrent requests
        params = {"period": 10}
        tasks = [
            calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)
            for _ in range(5)
        ]

        results = await asyncio.gather(*tasks)

        # Should only calculate once despite 5 concurrent requests
        assert mock_base_calculator.calculate.call_count == 1
        assert len(results) == 5
        # All results should be identical
        assert all(r.values == results[0].values for r in results)


@pytest.mark.unit
class TestBatchCalculationWithCache:
    """Test batch calculation with caching."""

    @pytest.mark.asyncio
    async def test_batch_with_partial_cache_hit(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Batch calculation should use cache for some indicators."""
        calculator = CachedIndicatorCalculator(mock_base_calculator)

        # Pre-populate cache with SMA
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, {"period": 10})

        # Now batch calculate including the cached SMA
        indicators = [
            {"indicator_type": IndicatorType.SMA, "params": {"period": 10}},  # Cache hit
            {"indicator_type": IndicatorType.RSI, "params": {"period": 14}},  # Cache miss
        ]

        results = await calculator.calculate_batch(indicators, sample_ohlcv_data)

        # Only RSI should have been calculated (SMA from cache)
        # Note: calculate.call_count includes the pre-population call
        assert mock_base_calculator.calculate.call_count == 2  # 1 pre-populate + 1 RSI
        assert len(results) == 2


@pytest.mark.unit
class TestCacheEviction:
    """Test cache size limits and eviction."""

    @pytest.mark.asyncio
    async def test_cache_size_limit(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Cache should respect size limits and evict old entries."""
        # Create calculator with small cache size
        calculator = CachedIndicatorCalculator(mock_base_calculator, max_cache_size=3)

        # Add 5 different entries
        for period in [10, 20, 30, 40, 50]:
            await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, {"period": period})

        assert mock_base_calculator.calculate.call_count == 5

        # Request first entry again - should be evicted (cache miss)
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, {"period": 10})

        # Should have been calculated again (evicted from cache)
        assert mock_base_calculator.calculate.call_count == 6

    @pytest.mark.asyncio
    async def test_cache_ttl_expiration(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Cached entries should expire after TTL."""
        # Create calculator with 0.2 second TTL
        calculator = CachedIndicatorCalculator(mock_base_calculator, cache_ttl_seconds=0.2)

        params = {"period": 10}

        # First calculation
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)
        assert mock_base_calculator.calculate.call_count == 1

        # Immediate re-request - cache hit
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)
        assert mock_base_calculator.calculate.call_count == 1

        # Wait for TTL expiration
        await asyncio.sleep(0.3)

        # Request again - cache expired, should recalculate
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)
        assert mock_base_calculator.calculate.call_count == 2


@pytest.mark.unit
class TestCacheStatistics:
    """Test cache statistics and monitoring."""

    @pytest.mark.asyncio
    async def test_cache_hit_rate(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Cache should track hit rate statistics."""
        calculator = CachedIndicatorCalculator(mock_base_calculator)

        params = {"period": 10}

        # 1 miss, 2 hits
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)

        stats = calculator.get_cache_stats()

        assert stats["total_requests"] == 3
        assert stats["cache_hits"] == 2
        assert stats["cache_misses"] == 1
        assert stats["hit_rate"] == pytest.approx(2/3, rel=0.01)

    @pytest.mark.asyncio
    async def test_clear_cache(
        self, mock_base_calculator: AsyncMock, sample_ohlcv_data: list[OHLCV]
    ) -> None:
        """Cache should be clearable."""
        calculator = CachedIndicatorCalculator(mock_base_calculator)

        params = {"period": 10}

        # Populate cache
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)

        # Clear cache
        calculator.clear_cache()

        # Next request should be cache miss
        await calculator.calculate(IndicatorType.SMA, sample_ohlcv_data, params)

        assert mock_base_calculator.calculate.call_count == 2
