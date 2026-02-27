"""CCXT Exchange Gateway implementation for unified exchange API access."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Optional

import ccxt.pro as ccxtpro
from ccxt.base.errors import (
    AuthenticationError,
    ExchangeNotAvailable,
    InsufficientFunds,
    InvalidOrder,
    NetworkError,
    RateLimitExceeded,
)

from src.domain.entities.config import ExchangeConfig
from src.domain.entities.market_data import CurrencyPair, OHLCV, OrderBook, OrderBookEntry, Tick
from src.domain.entities.order import Order
from src.domain.entities.portfolio import Balance
from src.domain.exceptions.domain_exceptions import (
    ExchangeAuthError,
    ExchangeConnectionError,
    ExchangeUnavailableError,
    InsufficientFundsError,
    InvalidOrderError,
    RateLimitError,
)
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.interfaces.encryption_service import EncryptionService
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.rate_limiter import RateLimiter


class CCXTExchangeGateway(ExchangeGateway):
    """CCXT-based exchange gateway with WebSocket and REST API support."""

    def __init__(
        self,
        encryption_service: EncryptionService,
        rate_limiter: RateLimiter,
        event_publisher: Optional[EventPublisher] = None,
    ) -> None:
        """Initialize the CCXT exchange gateway.

        Args:
            encryption_service: Service for decrypting API credentials
            rate_limiter: Service for rate limiting API requests
            event_publisher: Optional event publisher for ConnectionLost events
        """
        self._encryption_service = encryption_service
        self._rate_limiter = rate_limiter
        self._event_publisher = event_publisher
        self._exchanges: dict[str, Any] = {}  # exchange_id -> ccxt.pro exchange instance
        self._connected: bool = False

    async def connect(self, exchange_id: str, config: ExchangeConfig) -> None:
        """Connect to an exchange.

        Args:
            exchange_id: Exchange identifier (e.g., "coincheck")
            config: Exchange configuration including encrypted credentials

        Raises:
            ExchangeAuthError: If authentication fails
            ExchangeConnectionError: If connection fails
        """
        try:
            # Decrypt API credentials
            api_key = await self._encryption_service.decrypt(config.api_key_encrypted)
            api_secret = await self._encryption_service.decrypt(config.api_secret_encrypted)

            # Get CCXT exchange class
            exchange_class = getattr(ccxtpro, exchange_id)

            # Create exchange instance
            exchange = exchange_class({
                "apiKey": api_key,
                "secret": api_secret,
                "enableRateLimit": True,  # CCXT's built-in rate limiting
                "timeout": 30000,  # 30 seconds timeout
            })

            # Load markets to verify connection and credentials
            await exchange.load_markets()

            # Store the connected exchange
            self._exchanges[exchange_id] = exchange
            self._connected = True

        except AuthenticationError as e:
            raise ExchangeAuthError(f"Authentication failed for {exchange_id}: {e}") from e
        except (NetworkError, ExchangeNotAvailable) as e:
            raise ExchangeConnectionError(f"Connection failed to {exchange_id}: {e}") from e
        except Exception as e:
            raise ExchangeConnectionError(f"Unexpected error connecting to {exchange_id}: {e}") from e

    async def disconnect(self, exchange_id: str) -> None:
        """Disconnect from an exchange.

        Args:
            exchange_id: Exchange identifier
        """
        if exchange_id in self._exchanges:
            exchange = self._exchanges[exchange_id]
            await exchange.close()
            del self._exchanges[exchange_id]

        if not self._exchanges:
            self._connected = False

    async def subscribe_ticks(self, pairs: list[CurrencyPair], callback: Callable) -> None:
        """Subscribe to real-time tick data via WebSocket.

        Args:
            pairs: List of currency pairs to subscribe to
            callback: Async callback function to receive tick data
        """
        async def watch_ticker_loop(pair: CurrencyPair) -> None:
            """Continuously watch ticker for a currency pair."""
            exchange = self._exchanges.get(pair.exchange_id)
            if not exchange:
                return

            retry_count = 0
            max_retries = 10

            while retry_count < max_retries:
                try:
                    ticker_data = await exchange.watch_ticker(pair.symbol)

                    # Convert CCXT ticker to Tick entity
                    tick = Tick(
                        currency_pair=pair,
                        price=Decimal(str(ticker_data["last"])),
                        volume=Decimal(str(ticker_data.get("baseVolume", 0))),
                        timestamp=datetime.fromtimestamp(
                            ticker_data["timestamp"] / 1000, tz=timezone.utc
                        ),
                        bid=Decimal(str(ticker_data.get("bid", ticker_data["last"]))),
                        ask=Decimal(str(ticker_data.get("ask", ticker_data["last"]))),
                        exchange_id=pair.exchange_id,
                    )

                    # Call the callback with the tick
                    await callback(tick)

                    # Reset retry count on successful tick
                    retry_count = 0

                except Exception as e:
                    # Connection lost, publish event if event_publisher is available
                    if self._event_publisher:
                        from src.domain.events.domain_events import ConnectionLost

                        event = ConnectionLost(
                            exchange_id=pair.exchange_id,
                            error_message=str(e),
                            timestamp=datetime.now(timezone.utc),
                        )
                        await self._event_publisher.publish(event)

                    retry_count += 1

                    # Exponential backoff: 1s, 2s, 4s, 8s, 16s, capped at 60s
                    backoff_time = min(2 ** (retry_count - 1), 60)
                    await asyncio.sleep(backoff_time)
                    continue

        # Start watching tickers for all pairs
        for pair in pairs:
            asyncio.create_task(watch_ticker_loop(pair))

    async def fetch_orderbook(self, pair: CurrencyPair) -> OrderBook:
        """Fetch order book snapshot.

        Args:
            pair: Currency pair to fetch order book for

        Returns:
            OrderBook entity

        Raises:
            RateLimitError: If rate limit is exceeded
            ExchangeConnectionError: If the exchange is not connected
        """
        await self._rate_limiter.acquire()

        exchange = self._exchanges.get(pair.exchange_id)
        if not exchange:
            raise ExchangeConnectionError(f"Not connected to {pair.exchange_id}")

        try:
            orderbook_data = await exchange.fetch_order_book(pair.symbol)

            # Convert to OrderBook entity
            bids = [
                OrderBookEntry(price=Decimal(str(bid[0])), amount=Decimal(str(bid[1])))
                for bid in orderbook_data["bids"]
            ]
            asks = [
                OrderBookEntry(price=Decimal(str(ask[0])), amount=Decimal(str(ask[1])))
                for ask in orderbook_data["asks"]
            ]

            return OrderBook(
                currency_pair=pair,
                bids=bids,
                asks=asks,
                timestamp=datetime.fromtimestamp(
                    orderbook_data["timestamp"] / 1000, tz=timezone.utc
                ),
                exchange_id=pair.exchange_id,
            )

        except RateLimitExceeded as e:
            raise RateLimitError(f"Rate limit exceeded: {e}") from e
        except ExchangeNotAvailable as e:
            raise ExchangeUnavailableError(f"Exchange unavailable: {e}") from e

    async def fetch_ohlcv(
        self, pair: CurrencyPair, timeframe: Timeframe, limit: int
    ) -> list[OHLCV]:
        """Fetch OHLCV (candlestick) data.

        Args:
            pair: Currency pair to fetch data for
            timeframe: Timeframe (e.g., 1m, 5m, 1h)
            limit: Number of candles to fetch

        Returns:
            List of OHLCV entities

        Raises:
            RateLimitError: If rate limit is exceeded
        """
        await self._rate_limiter.acquire()

        exchange = self._exchanges.get(pair.exchange_id)
        if not exchange:
            raise ExchangeConnectionError(f"Not connected to {pair.exchange_id}")

        try:
            ohlcv_data = await exchange.fetch_ohlcv(
                pair.symbol,
                timeframe=timeframe.value,
                limit=limit,
            )

            # Convert to OHLCV entities
            ohlcv_list = []
            for candle in ohlcv_data:
                timestamp_ms, open_price, high, low, close, volume = candle

                ohlcv = OHLCV(
                    currency_pair=pair,
                    timeframe=timeframe,
                    open=Decimal(str(open_price)),
                    high=Decimal(str(high)),
                    low=Decimal(str(low)),
                    close=Decimal(str(close)),
                    volume=Decimal(str(volume)),
                    timestamp=datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc),
                    is_closed=True,  # Historical data is always closed
                )
                ohlcv_list.append(ohlcv)

            return ohlcv_list

        except RateLimitExceeded as e:
            raise RateLimitError(f"Rate limit exceeded: {e}") from e

    async def place_order(self, order: Order) -> Order:
        """Place an order on the exchange.

        Args:
            order: Order entity to place

        Returns:
            Updated order with exchange_order_id and status

        Raises:
            InsufficientFundsError: If insufficient funds
            InvalidOrderError: If order parameters are invalid
            RateLimitError: If rate limit is exceeded
        """
        await self._rate_limiter.acquire()

        exchange = self._exchanges.get(order.exchange_id)
        if not exchange:
            raise ExchangeConnectionError(f"Not connected to {order.exchange_id}")

        try:
            # Convert order type and side to CCXT format
            order_type = order.order_type.value  # "market", "limit", etc.
            side = order.side.value  # "buy" or "sell"

            # Place order via CCXT
            result = await exchange.create_order(
                symbol=order.currency_pair.symbol,
                type=order_type,
                side=side,
                amount=float(order.quantity),
                price=float(order.price) if order.price else None,
                params={"clientOrderId": order.order_id},  # Use our order_id as client ID
            )

            # Update order with exchange response
            order.exchange_order_id = result["id"]
            order.status = self._map_order_status(result["status"])
            order.filled_quantity = Decimal(str(result.get("filled", 0)))
            order.average_fill_price = (
                Decimal(str(result["average"])) if result.get("average") else None
            )
            order.updated_at = datetime.now(timezone.utc)

            return order

        except InsufficientFunds as e:
            raise InsufficientFundsError(f"Insufficient funds: {e}") from e
        except InvalidOrder as e:
            raise InvalidOrderError(f"Invalid order: {e}") from e
        except RateLimitExceeded as e:
            raise RateLimitError(f"Rate limit exceeded: {e}") from e

    async def cancel_order(self, exchange_order_id: str) -> bool:
        """Cancel an order.

        Args:
            exchange_order_id: Exchange's order ID

        Returns:
            True if cancellation was successful
        """
        await self._rate_limiter.acquire()

        # Determine which exchange this order belongs to
        # For simplicity, we'll try the first connected exchange
        # In production, we should track which exchange each order belongs to
        for exchange in self._exchanges.values():
            try:
                await exchange.cancel_order(exchange_order_id)
                return True
            except Exception:
                continue

        return False

    async def get_order_status(self, exchange_order_id: str) -> OrderStatus:
        """Get the current status of an order.

        Args:
            exchange_order_id: Exchange's order ID

        Returns:
            Order status
        """
        await self._rate_limiter.acquire()

        for exchange in self._exchanges.values():
            try:
                order_data = await exchange.fetch_order(exchange_order_id)
                return self._map_order_status(order_data["status"])
            except Exception:
                continue

        return OrderStatus.FAILED

    async def fetch_balances(self) -> dict[str, Balance]:
        """Fetch account balances.

        Returns:
            Dictionary of currency -> Balance
        """
        await self._rate_limiter.acquire()

        balances: dict[str, Balance] = {}

        for exchange_id, exchange in self._exchanges.items():
            try:
                balance_data = await exchange.fetch_balance()

                # Convert CCXT balance format to Balance entities
                for currency, amounts in balance_data.items():
                    if currency in ["free", "used", "total", "info"]:
                        continue  # Skip CCXT meta fields

                    if isinstance(amounts, dict):
                        balances[currency] = Balance(
                            exchange_id=exchange_id,
                            currency=currency,
                            free=Decimal(str(amounts.get("free", 0))),
                            used=Decimal(str(amounts.get("used", 0))),
                            total=Decimal(str(amounts.get("total", 0))),
                            updated_at=datetime.now(timezone.utc),
                        )

            except Exception:
                # Continue to next exchange if one fails
                continue

        return balances

    def is_connected(self) -> bool:
        """Check if connected to any exchange.

        Returns:
            True if connected to at least one exchange
        """
        return self._connected and len(self._exchanges) > 0

    def _map_order_status(self, ccxt_status: str) -> OrderStatus:
        """Map CCXT order status to domain OrderStatus.

        Args:
            ccxt_status: CCXT order status string

        Returns:
            Domain OrderStatus enum
        """
        status_map = {
            "open": OrderStatus.SUBMITTED,
            "closed": OrderStatus.FILLED,
            "canceled": OrderStatus.CANCELLED,
            "cancelled": OrderStatus.CANCELLED,
            "rejected": OrderStatus.FAILED,
            "expired": OrderStatus.CANCELLED,
        }

        return status_map.get(ccxt_status, OrderStatus.PENDING)
