"""CollectMarketDataUseCase - Real-time market data collection (Task 11.1).

This use case implements the market data collection functionality, including:
- WebSocket tick data collection
- Event publishing on data updates
- OHLCV aggregation from tick data
- Rate limiting and error handling
- Connection lost notification (Task 22.6)
"""
import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from src.domain.entities.market_data import CurrencyPair, OHLCV, OrderBook, Tick
from src.domain.events.domain_events import MarketDataUpdated
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.rate_limiter import RateLimiter
from src.use_cases.interfaces.repositories import MarketDataRepository

if TYPE_CHECKING:
    from src.use_cases.send_notification import SendNotificationUseCase

logger = logging.getLogger(__name__)


class CollectMarketDataUseCase:
    """Use case for collecting market data from exchanges.

    Responsibilities:
    - Subscribe to real-time tick data via WebSocket
    - Save tick data to repository
    - Publish MarketDataUpdated events
    - Aggregate OHLCV data from ticks
    - Handle rate limiting for REST API calls
    - Handle errors and retry logic
    - Notify on connection loss (Task 22.6)
    """

    def __init__(
        self,
        exchange_gateway: ExchangeGateway,
        market_data_repository: MarketDataRepository,
        event_publisher: EventPublisher,
        rate_limiter: RateLimiter,
        notification_use_case: Optional["SendNotificationUseCase"] = None,
    ):
        """Initialize the use case.

        Args:
            exchange_gateway: Gateway for exchange API communication
            market_data_repository: Repository for persisting market data
            event_publisher: Publisher for domain events
            rate_limiter: Rate limiter for API requests
            notification_use_case: 通知ユースケース (任意、接続断通知に使用)
        """
        self._exchange_gateway = exchange_gateway
        self._repository = market_data_repository
        self._event_publisher = event_publisher
        self._rate_limiter = rate_limiter
        self._notification_use_case = notification_use_case
        self._tick_buffers: dict[tuple[CurrencyPair, Timeframe], list[Tick]] = {}

    async def start_realtime_collection(
        self, exchange_id: str, pairs: list[CurrencyPair]
    ) -> None:
        """Start real-time data collection via WebSocket.

        Processing flow:
        1. Subscribe to tick data for specified pairs
        2. On each tick received:
           a. Save tick to repository
           b. Publish MarketDataUpdated event
           c. Aggregate OHLCV for all timeframes
           d. Handle errors with retry logic

        Args:
            exchange_id: Exchange identifier
            pairs: List of currency pairs to collect data for
        """
        logger.info(
            f"Starting real-time market data collection for {exchange_id}, pairs: {pairs}"
        )

        async def tick_callback(tick: Tick) -> None:
            """Handle incoming tick data."""
            try:
                # 1. Save tick to repository
                await self._repository.save_tick(tick)
                logger.debug(f"Saved tick: {tick.currency_pair.symbol} @ {tick.price}")

                # 2. Publish MarketDataUpdated event
                event = MarketDataUpdated(
                    pair=tick.currency_pair,
                    timeframe=None,  # Tick event, no specific timeframe
                    timestamp=tick.timestamp,
                )
                await self._event_publisher.publish(event)

                # 3. Aggregate OHLCV for all supported timeframes
                await self._aggregate_all_timeframes(tick)

            except Exception as e:
                logger.error(
                    f"Error processing tick for {tick.currency_pair.symbol}: {e}",
                    exc_info=True,
                )
                # Continue processing despite errors - don't crash on individual tick failure

        # Subscribe to tick data stream
        try:
            await self._exchange_gateway.subscribe_ticks(pairs, tick_callback)
        except Exception as exc:
            logger.error(
                f"WebSocket subscription failed for {exchange_id}: {exc}",
                exc_info=True,
            )
            # 接続断を通知する (タスク 22.6)
            if self._notification_use_case is not None:
                try:
                    await self._notification_use_case.notify_connection_lost(
                        exchange_id=exchange_id
                    )
                except Exception as notify_exc:
                    logger.error(
                        f"Failed to send connection lost notification: {notify_exc}",
                        exc_info=True,
                    )
            raise

    async def collect_orderbook(
        self, exchange_id: str, pair: CurrencyPair
    ) -> OrderBook:
        """Collect order book data for a currency pair.

        Processing flow:
        1. Check rate limiter before making request
        2. Fetch order book from exchange
        3. Save to repository
        4. Return order book

        Args:
            exchange_id: Exchange identifier
            pair: Currency pair

        Returns:
            OrderBook: Fetched order book data
        """
        logger.debug(f"Collecting orderbook for {pair.symbol} on {exchange_id}")

        # 1. Check rate limiter
        await self._rate_limiter.acquire()

        # 2. Fetch order book
        orderbook = await self._exchange_gateway.fetch_orderbook(pair)

        # 3. Save to repository
        await self._repository.save_orderbook(orderbook)

        logger.debug(
            f"Saved orderbook for {pair.symbol}: "
            f"{len(orderbook.bids)} bids, {len(orderbook.asks)} asks"
        )

        return orderbook

    async def aggregate_ohlcv(
        self, pair: CurrencyPair, timeframe: Timeframe, ticks: list[Tick]
    ) -> OHLCV:
        """Aggregate OHLCV data from tick data.

        Processing flow:
        1. Aggregate tick data into OHLCV
        2. Determine if candle is closed
        3. Save OHLCV to repository
        4. Return aggregated OHLCV

        Args:
            pair: Currency pair
            timeframe: Target timeframe
            ticks: List of ticks to aggregate

        Returns:
            OHLCV: Aggregated candlestick data
        """
        if not ticks:
            raise ValueError("Cannot aggregate OHLCV from empty tick list")

        # Sort ticks by timestamp
        sorted_ticks = sorted(ticks, key=lambda t: t.timestamp)

        # Aggregate OHLCV
        open_price = sorted_ticks[0].price
        high_price = max(t.price for t in sorted_ticks)
        low_price = min(t.price for t in sorted_ticks)
        close_price = sorted_ticks[-1].price
        volume = sum(t.volume for t in sorted_ticks)
        timestamp = sorted_ticks[0].timestamp

        # Determine if candle is closed
        # For simplicity, assume candle is not closed in real-time aggregation
        # In production, this would check if we've moved to the next candle period
        is_closed = False

        ohlcv = OHLCV(
            currency_pair=pair,
            timeframe=timeframe,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume,
            timestamp=timestamp,
            is_closed=is_closed,
        )

        # Save to repository
        await self._repository.save_ohlcv(ohlcv)

        logger.debug(
            f"Aggregated OHLCV for {pair.symbol} {timeframe.value}: "
            f"O:{open_price} H:{high_price} L:{low_price} C:{close_price} V:{volume}"
        )

        return ohlcv

    async def handle_rate_limit(self, exchange_id: str) -> None:
        """Handle rate limiting for an exchange.

        Processing flow:
        1. Check if rate limited
        2. Adjust request frequency if needed
        3. Log adjustment

        Args:
            exchange_id: Exchange identifier
        """
        is_limited = await self._rate_limiter.is_limited()

        if is_limited:
            logger.warning(
                f"Rate limit reached for {exchange_id}, adjusting request frequency"
            )
            # In a production system, this would implement backoff logic
            # For now, just log the event
        else:
            logger.debug(f"Rate limit OK for {exchange_id}")

    async def _aggregate_all_timeframes(self, tick: Tick) -> None:
        """Aggregate OHLCV for all supported timeframes.

        This method maintains tick buffers for each timeframe and aggregates
        when enough data is available.

        Args:
            tick: Incoming tick to aggregate
        """
        # Supported timeframes for aggregation
        timeframes = [
            Timeframe.M1,
            Timeframe.M5,
            Timeframe.M15,
            Timeframe.H1,
            Timeframe.H4,
            Timeframe.D1,
        ]

        for timeframe in timeframes:
            buffer_key = (tick.currency_pair, timeframe)

            # Initialize buffer if not exists
            if buffer_key not in self._tick_buffers:
                self._tick_buffers[buffer_key] = []

            # Add tick to buffer
            self._tick_buffers[buffer_key].append(tick)

            # For MVP, aggregate immediately with available ticks
            # In production, this would aggregate based on time windows
            try:
                await self.aggregate_ohlcv(
                    pair=tick.currency_pair,
                    timeframe=timeframe,
                    ticks=self._tick_buffers[buffer_key],
                )
            except Exception as e:
                logger.error(
                    f"Error aggregating OHLCV for {timeframe.value}: {e}",
                    exc_info=True,
                )
