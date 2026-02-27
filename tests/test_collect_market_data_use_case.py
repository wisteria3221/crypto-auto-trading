"""Tests for CollectMarketDataUseCase (Task 11.2)."""
import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable
from unittest.mock import AsyncMock, Mock

import pytest

from src.domain.entities.market_data import CurrencyPair, OHLCV, OrderBook, Tick
from src.domain.events.domain_events import MarketDataUpdated
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.collect_market_data import CollectMarketDataUseCase
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.rate_limiter import RateLimiter
from src.use_cases.interfaces.repositories import MarketDataRepository


@pytest.fixture
def currency_pair() -> CurrencyPair:
    """Create test currency pair."""
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


@pytest.fixture
def mock_exchange_gateway() -> ExchangeGateway:
    """Create mock exchange gateway."""
    gateway = AsyncMock(spec=ExchangeGateway)
    gateway.is_connected.return_value = True
    return gateway


@pytest.fixture
def mock_repository() -> MarketDataRepository:
    """Create mock market data repository."""
    return AsyncMock(spec=MarketDataRepository)


@pytest.fixture
def mock_event_publisher() -> EventPublisher:
    """Create mock event publisher."""
    return AsyncMock(spec=EventPublisher)


@pytest.fixture
def mock_rate_limiter() -> RateLimiter:
    """Create mock rate limiter."""
    limiter = AsyncMock(spec=RateLimiter)
    limiter.is_limited.return_value = False
    return limiter


@pytest.fixture
def use_case(
    mock_exchange_gateway: ExchangeGateway,
    mock_repository: MarketDataRepository,
    mock_event_publisher: EventPublisher,
    mock_rate_limiter: RateLimiter,
) -> CollectMarketDataUseCase:
    """Create use case instance."""
    return CollectMarketDataUseCase(
        exchange_gateway=mock_exchange_gateway,
        market_data_repository=mock_repository,
        event_publisher=mock_event_publisher,
        rate_limiter=mock_rate_limiter,
    )


class TestCollectMarketDataUseCase:
    """Test suite for CollectMarketDataUseCase."""

    @pytest.mark.asyncio
    async def test_start_realtime_collection_subscribes_to_ticks(
        self,
        use_case: CollectMarketDataUseCase,
        mock_exchange_gateway: ExchangeGateway,
        currency_pair: CurrencyPair,
    ):
        """Test that starting collection subscribes to tick data."""
        # Act
        await use_case.start_realtime_collection("coincheck", [currency_pair])

        # Assert
        mock_exchange_gateway.subscribe_ticks.assert_called_once()
        call_args = mock_exchange_gateway.subscribe_ticks.call_args
        assert call_args[0][0] == [currency_pair]
        assert callable(call_args[0][1])

    @pytest.mark.asyncio
    async def test_tick_callback_saves_tick_to_repository(
        self,
        use_case: CollectMarketDataUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_repository: MarketDataRepository,
        currency_pair: CurrencyPair,
    ):
        """Test that tick callback saves tick data."""
        # Arrange
        tick = Tick(
            currency_pair=currency_pair,
            price=Decimal("50000.00"),
            volume=Decimal("1.5"),
            timestamp=datetime.now(timezone.utc),
            bid=Decimal("49990.00"),
            ask=Decimal("50010.00"),
            exchange_id="coincheck",
        )

        callback = None

        async def capture_callback(pairs: list[CurrencyPair], cb: Callable):
            nonlocal callback
            callback = cb

        mock_exchange_gateway.subscribe_ticks.side_effect = capture_callback

        # Act
        await use_case.start_realtime_collection("coincheck", [currency_pair])
        await callback(tick)

        # Assert
        mock_repository.save_tick.assert_called_once_with(tick)

    @pytest.mark.asyncio
    async def test_tick_callback_publishes_market_data_updated_event(
        self,
        use_case: CollectMarketDataUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
    ):
        """Test that tick callback publishes MarketDataUpdated event."""
        # Arrange
        tick = Tick(
            currency_pair=currency_pair,
            price=Decimal("50000.00"),
            volume=Decimal("1.5"),
            timestamp=datetime.now(timezone.utc),
            bid=Decimal("49990.00"),
            ask=Decimal("50010.00"),
            exchange_id="coincheck",
        )

        callback = None

        async def capture_callback(pairs: list[CurrencyPair], cb: Callable):
            nonlocal callback
            callback = cb

        mock_exchange_gateway.subscribe_ticks.side_effect = capture_callback

        # Act
        await use_case.start_realtime_collection("coincheck", [currency_pair])
        await callback(tick)

        # Assert
        mock_event_publisher.publish.assert_called()
        event = mock_event_publisher.publish.call_args[0][0]
        assert isinstance(event, MarketDataUpdated)
        assert event.pair == currency_pair
        assert event.timestamp == tick.timestamp

    @pytest.mark.asyncio
    async def test_tick_callback_aggregates_ohlcv(
        self,
        use_case: CollectMarketDataUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_repository: MarketDataRepository,
        currency_pair: CurrencyPair,
    ):
        """Test that tick callback triggers OHLCV aggregation."""
        # Arrange
        tick = Tick(
            currency_pair=currency_pair,
            price=Decimal("50000.00"),
            volume=Decimal("1.5"),
            timestamp=datetime.now(timezone.utc),
            bid=Decimal("49990.00"),
            ask=Decimal("50010.00"),
            exchange_id="coincheck",
        )

        callback = None

        async def capture_callback(pairs: list[CurrencyPair], cb: Callable):
            nonlocal callback
            callback = cb

        mock_exchange_gateway.subscribe_ticks.side_effect = capture_callback

        # Act
        await use_case.start_realtime_collection("coincheck", [currency_pair])
        await callback(tick)

        # Assert - OHLCV should be saved for at least one timeframe
        assert mock_repository.save_ohlcv.call_count >= 1

    @pytest.mark.asyncio
    async def test_collect_orderbook_acquires_rate_limit(
        self,
        use_case: CollectMarketDataUseCase,
        mock_rate_limiter: RateLimiter,
        currency_pair: CurrencyPair,
    ):
        """Test that collecting orderbook checks rate limiter."""
        # Act
        await use_case.collect_orderbook("coincheck", currency_pair)

        # Assert
        mock_rate_limiter.acquire.assert_called_once()

    @pytest.mark.asyncio
    async def test_collect_orderbook_fetches_and_saves(
        self,
        use_case: CollectMarketDataUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_repository: MarketDataRepository,
        currency_pair: CurrencyPair,
    ):
        """Test that orderbook is fetched and saved."""
        # Arrange
        orderbook = OrderBook(
            currency_pair=currency_pair,
            bids=[],
            asks=[],
            timestamp=datetime.now(timezone.utc),
            exchange_id="coincheck",
        )
        mock_exchange_gateway.fetch_orderbook.return_value = orderbook

        # Act
        result = await use_case.collect_orderbook("coincheck", currency_pair)

        # Assert
        mock_exchange_gateway.fetch_orderbook.assert_called_once_with(currency_pair)
        mock_repository.save_orderbook.assert_called_once_with(orderbook)
        assert result == orderbook

    @pytest.mark.asyncio
    async def test_aggregate_ohlcv_saves_aggregated_data(
        self,
        use_case: CollectMarketDataUseCase,
        mock_repository: MarketDataRepository,
        currency_pair: CurrencyPair,
    ):
        """Test OHLCV aggregation from ticks."""
        # Arrange
        now = datetime.now(timezone.utc)
        ticks = [
            Tick(
                currency_pair=currency_pair,
                price=Decimal("50000.00"),
                volume=Decimal("1.0"),
                timestamp=now,
                bid=Decimal("49990.00"),
                ask=Decimal("50010.00"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=currency_pair,
                price=Decimal("50100.00"),
                volume=Decimal("2.0"),
                timestamp=now,
                bid=Decimal("50090.00"),
                ask=Decimal("50110.00"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=currency_pair,
                price=Decimal("49900.00"),
                volume=Decimal("1.5"),
                timestamp=now,
                bid=Decimal("49890.00"),
                ask=Decimal("49910.00"),
                exchange_id="coincheck",
            ),
        ]

        # Act
        ohlcv = await use_case.aggregate_ohlcv(
            pair=currency_pair, timeframe=Timeframe.M1, ticks=ticks
        )

        # Assert
        assert ohlcv.currency_pair == currency_pair
        assert ohlcv.timeframe == Timeframe.M1
        assert ohlcv.open == Decimal("50000.00")
        assert ohlcv.high == Decimal("50100.00")
        assert ohlcv.low == Decimal("49900.00")
        assert ohlcv.close == Decimal("49900.00")
        assert ohlcv.volume == Decimal("4.5")
        mock_repository.save_ohlcv.assert_called_once_with(ohlcv)

    @pytest.mark.asyncio
    async def test_handle_rate_limit_adjusts_on_limit(
        self,
        use_case: CollectMarketDataUseCase,
        mock_rate_limiter: RateLimiter,
    ):
        """Test rate limit handling when limit is reached."""
        # Arrange
        mock_rate_limiter.is_limited.return_value = True

        # Act
        await use_case.handle_rate_limit("coincheck")

        # Assert
        mock_rate_limiter.is_limited.assert_called_once()

    @pytest.mark.asyncio
    async def test_tick_callback_handles_error_gracefully(
        self,
        use_case: CollectMarketDataUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_repository: MarketDataRepository,
        currency_pair: CurrencyPair,
    ):
        """Test that tick callback handles errors without crashing."""
        # Arrange
        tick = Tick(
            currency_pair=currency_pair,
            price=Decimal("50000.00"),
            volume=Decimal("1.5"),
            timestamp=datetime.now(timezone.utc),
            bid=Decimal("49990.00"),
            ask=Decimal("50010.00"),
            exchange_id="coincheck",
        )

        callback = None

        async def capture_callback(pairs: list[CurrencyPair], cb: Callable):
            nonlocal callback
            callback = cb

        mock_exchange_gateway.subscribe_ticks.side_effect = capture_callback
        mock_repository.save_tick.side_effect = Exception("Database error")

        # Act
        await use_case.start_realtime_collection("coincheck", [currency_pair])
        # Should not raise exception
        await callback(tick)

        # Assert - error was logged but didn't crash
        assert True  # If we reach here, error was handled

    @pytest.mark.asyncio
    async def test_aggregate_multiple_timeframes(
        self,
        use_case: CollectMarketDataUseCase,
        mock_repository: MarketDataRepository,
        currency_pair: CurrencyPair,
    ):
        """Test aggregation for multiple timeframes."""
        # Arrange
        now = datetime.now(timezone.utc)
        tick = Tick(
            currency_pair=currency_pair,
            price=Decimal("50000.00"),
            volume=Decimal("1.0"),
            timestamp=now,
            bid=Decimal("49990.00"),
            ask=Decimal("50010.00"),
            exchange_id="coincheck",
        )

        # Act - aggregate for different timeframes
        ohlcv_1m = await use_case.aggregate_ohlcv(
            pair=currency_pair, timeframe=Timeframe.M1, ticks=[tick]
        )
        ohlcv_5m = await use_case.aggregate_ohlcv(
            pair=currency_pair, timeframe=Timeframe.M5, ticks=[tick]
        )

        # Assert
        assert ohlcv_1m.timeframe == Timeframe.M1
        assert ohlcv_5m.timeframe == Timeframe.M5
        assert mock_repository.save_ohlcv.call_count == 2
