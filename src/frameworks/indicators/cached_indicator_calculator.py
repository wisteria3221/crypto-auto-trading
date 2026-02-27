"""CachedIndicatorCalculator with caching and async processing support."""
import asyncio
import hashlib
import json
import time
from collections import OrderedDict
from typing import Any, Optional

from src.domain.entities.market_data import OHLCV
from src.domain.entities.strategy import IndicatorResult
from src.domain.value_objects.indicator_type import IndicatorType
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator


class CachedIndicatorCalculator(IndicatorCalculator):
    """Indicator calculator with LRU cache and async processing support."""

    def __init__(
        self,
        base_calculator: IndicatorCalculator,
        max_cache_size: int = 1000,
        cache_ttl_seconds: float = 300,  # 5 minutes default
        use_thread_pool: bool = False,
        deduplicate: bool = True
    ):
        """Initialize cached calculator.

        Args:
            base_calculator: Underlying calculator to delegate to
            max_cache_size: Maximum number of cached results (LRU eviction)
            cache_ttl_seconds: Time-to-live for cached entries in seconds
            use_thread_pool: Run calculations in thread pool (for CPU-intensive work)
            deduplicate: Deduplicate concurrent identical requests
        """
        self._base_calculator = base_calculator
        self._max_cache_size = max_cache_size
        self._cache_ttl_seconds = cache_ttl_seconds
        self._use_thread_pool = use_thread_pool
        self._deduplicate = deduplicate

        # LRU cache: OrderedDict maintains insertion order
        self._cache: OrderedDict[str, tuple[IndicatorResult, float]] = OrderedDict()

        # Statistics
        self._total_requests = 0
        self._cache_hits = 0
        self._cache_misses = 0

        # In-flight request tracking for deduplication
        self._in_flight: dict[str, asyncio.Future[IndicatorResult]] = {}
        self._lock = asyncio.Lock()

    async def calculate(
        self, indicator_type: IndicatorType, data: list[OHLCV], params: dict
    ) -> IndicatorResult:
        """Calculate indicator with caching.

        Args:
            indicator_type: Type of indicator
            data: OHLCV data
            params: Indicator parameters

        Returns:
            Cached or freshly calculated IndicatorResult
        """
        self._total_requests += 1

        # Generate cache key
        cache_key = self._generate_cache_key(indicator_type, data, params)

        # Check cache
        cached_result = self._get_from_cache(cache_key)
        if cached_result is not None:
            self._cache_hits += 1
            return cached_result

        self._cache_misses += 1

        # Handle concurrent identical requests if deduplication is enabled
        if self._deduplicate:
            async with self._lock:
                # Check if request is already in flight
                if cache_key in self._in_flight:
                    # Wait for the in-flight calculation to complete
                    return await self._in_flight[cache_key]

                # Create future for this request
                future: asyncio.Future[IndicatorResult] = asyncio.Future()
                self._in_flight[cache_key] = future

            try:
                # Perform calculation
                result = await self._do_calculate(indicator_type, data, params)

                # Store in cache
                self._put_in_cache(cache_key, result)

                # Complete the future
                future.set_result(result)

                return result
            finally:
                # Remove from in-flight tracking
                async with self._lock:
                    self._in_flight.pop(cache_key, None)
        else:
            # No deduplication - just calculate
            result = await self._do_calculate(indicator_type, data, params)
            self._put_in_cache(cache_key, result)
            return result

    async def calculate_batch(
        self, indicators: list[dict], data: list[OHLCV]
    ) -> list[IndicatorResult]:
        """Calculate multiple indicators with caching.

        Args:
            indicators: List of indicator specs
            data: OHLCV data

        Returns:
            List of IndicatorResults
        """
        if not indicators:
            return []

        # Check which indicators are already cached
        tasks = []
        for indicator_spec in indicators:
            indicator_type = indicator_spec["indicator_type"]
            params = indicator_spec.get("params", {})

            # Use the regular calculate method which handles caching
            tasks.append(self.calculate(indicator_type, data, params))

        # Execute all calculations concurrently
        results = await asyncio.gather(*tasks)
        return list(results)

    async def _do_calculate(
        self, indicator_type: IndicatorType, data: list[OHLCV], params: dict
    ) -> IndicatorResult:
        """Perform the actual calculation.

        Args:
            indicator_type: Type of indicator
            data: OHLCV data
            params: Parameters

        Returns:
            IndicatorResult
        """
        if self._use_thread_pool:
            # Run in thread pool for CPU-intensive calculations
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(
                None,
                lambda: asyncio.run(
                    self._base_calculator.calculate(indicator_type, data, params)
                )
            )
        else:
            # Direct async call
            return await self._base_calculator.calculate(indicator_type, data, params)

    def _generate_cache_key(
        self, indicator_type: IndicatorType, data: list[OHLCV], params: dict
    ) -> str:
        """Generate cache key from indicator type, data, and parameters.

        Args:
            indicator_type: Type of indicator
            data: OHLCV data
            params: Parameters

        Returns:
            Cache key string
        """
        # Create hash of OHLCV data
        data_hash = self._hash_ohlcv_data(data)

        # Create hash of parameters (sorted for consistency)
        params_str = json.dumps(params, sort_keys=True)
        params_hash = hashlib.md5(params_str.encode()).hexdigest()[:8]

        # Combine into cache key
        cache_key = f"{indicator_type.value}:{data_hash}:{params_hash}"
        return cache_key

    def _hash_ohlcv_data(self, data: list[OHLCV]) -> str:
        """Generate hash of OHLCV data.

        Args:
            data: OHLCV data list

        Returns:
            Hash string
        """
        # Create deterministic representation of data
        data_repr = []
        for candle in data:
            data_repr.append(
                f"{candle.timestamp.isoformat()}:{candle.close}"
            )

        # Hash the representation
        data_str = "|".join(data_repr)
        return hashlib.md5(data_str.encode()).hexdigest()[:16]

    def _get_from_cache(self, cache_key: str) -> Optional[IndicatorResult]:
        """Get result from cache if available and not expired.

        Args:
            cache_key: Cache key

        Returns:
            Cached IndicatorResult or None if not found/expired
        """
        if cache_key not in self._cache:
            return None

        result, timestamp = self._cache[cache_key]

        # Check TTL
        if time.time() - timestamp > self._cache_ttl_seconds:
            # Expired - remove from cache
            del self._cache[cache_key]
            return None

        # Move to end (most recently used)
        self._cache.move_to_end(cache_key)

        return result

    def _put_in_cache(self, cache_key: str, result: IndicatorResult) -> None:
        """Store result in cache with LRU eviction.

        Args:
            cache_key: Cache key
            result: IndicatorResult to cache
        """
        # Evict oldest entry if cache is full
        if len(self._cache) >= self._max_cache_size:
            self._cache.popitem(last=False)  # Remove oldest (FIFO)

        # Store with current timestamp
        self._cache[cache_key] = (result, time.time())

    def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with cache statistics
        """
        hit_rate = self._cache_hits / self._total_requests if self._total_requests > 0 else 0.0

        return {
            "total_requests": self._total_requests,
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "hit_rate": hit_rate,
            "cache_size": len(self._cache),
            "max_cache_size": self._max_cache_size
        }

    def clear_cache(self) -> None:
        """Clear all cached results."""
        self._cache.clear()
