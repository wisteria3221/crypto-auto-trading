"""
CCXT例外マッピングのテスト。

タスク 8.2: CCXT例外からドメイン例外への変換をテストする。
NetworkError, ExchangeNotAvailable, RateLimitExceeded, InsufficientFunds,
InvalidOrder, AuthenticationError の各例外が適切にマッピングされることを確認する。
(要件: 1, 4)
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from ccxt.base.errors import (
    AuthenticationError as CCXTAuthenticationError,
    ExchangeNotAvailable as CCXTExchangeNotAvailable,
    InsufficientFunds as CCXTInsufficientFunds,
    InvalidOrder as CCXTInvalidOrder,
    NetworkError as CCXTNetworkError,
    RateLimitExceeded as CCXTRateLimitExceeded,
)

from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway
from src.domain.entities.config import ExchangeConfig, RateLimitConfig
from src.domain.entities.market_data import CurrencyPair
from src.domain.exceptions.domain_exceptions import (
    ExchangeAuthError,
    ExchangeConnectionError,
    ExchangeUnavailableError,
    InsufficientFundsError,
    InvalidOrderError,
    RateLimitError,
)


@pytest.fixture
def gateway(mock_encryption_service: AsyncMock, mock_rate_limiter: AsyncMock) -> CCXTExchangeGateway:
    """テスト用のゲートウェイインスタンス。"""
    return CCXTExchangeGateway(
        encryption_service=mock_encryption_service,
        rate_limiter=mock_rate_limiter,
    )


@pytest.fixture
def mock_encryption_service() -> AsyncMock:
    """暗号化サービスのモック。"""
    service = AsyncMock()
    service.decrypt.return_value = "decrypted_secret"
    return service


@pytest.fixture
def mock_rate_limiter() -> AsyncMock:
    """レートリミッターのモック。"""
    limiter = AsyncMock()
    limiter.acquire.return_value = None
    limiter.is_limited.return_value = False
    return limiter


@pytest.fixture
def exchange_config() -> ExchangeConfig:
    """テスト用の取引所設定。"""
    from datetime import datetime, timezone

    return ExchangeConfig(
        exchange_id="coincheck",
        name="Coincheck",
        is_active=True,
        api_key_encrypted=b"encrypted_key",
        api_secret_encrypted=b"encrypted_secret",
        permissions=["spot", "trade"],
        rate_limit=RateLimitConfig(
            max_requests_per_second=10,
            max_requests_per_minute=100,
            burst_limit=5,
            current_usage=0,
        ),
        max_position_amount=Decimal("1000000"),
        ip_whitelist=None,
        key_rotation_interval_days=90,
        last_key_rotation=datetime.now(timezone.utc),
    )


@pytest.fixture
def currency_pair() -> CurrencyPair:
    """テスト用の通貨ペア。"""
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


class TestCCXTExceptionMappingConnection:
    """接続時の例外マッピングテスト。"""

    @pytest.mark.asyncio
    async def test_authentication_error_maps_to_exchange_auth_error(
        self,
        gateway: CCXTExchangeGateway,
        exchange_config: ExchangeConfig,
    ) -> None:
        """CCXT AuthenticationError が ExchangeAuthError にマッピングされること。"""
        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock(
                side_effect=CCXTAuthenticationError("Invalid API key")
            )
            mock_ccxt.return_value = mock_exchange

            with pytest.raises(ExchangeAuthError) as exc_info:
                await gateway.connect("coincheck", exchange_config)

            assert "Authentication failed" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_network_error_maps_to_exchange_connection_error(
        self,
        gateway: CCXTExchangeGateway,
        exchange_config: ExchangeConfig,
    ) -> None:
        """CCXT NetworkError が ExchangeConnectionError にマッピングされること。"""
        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock(side_effect=CCXTNetworkError("Network timeout"))
            mock_ccxt.return_value = mock_exchange

            with pytest.raises(ExchangeConnectionError) as exc_info:
                await gateway.connect("coincheck", exchange_config)

            assert "Connection failed" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_exchange_not_available_maps_to_exchange_connection_error(
        self,
        gateway: CCXTExchangeGateway,
        exchange_config: ExchangeConfig,
    ) -> None:
        """CCXT ExchangeNotAvailable が ExchangeConnectionError にマッピングされること。"""
        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock(
                side_effect=CCXTExchangeNotAvailable("Exchange under maintenance")
            )
            mock_ccxt.return_value = mock_exchange

            with pytest.raises(ExchangeConnectionError) as exc_info:
                await gateway.connect("coincheck", exchange_config)

            assert "Connection failed" in str(exc_info.value)


class TestCCXTExceptionMappingMarketData:
    """マーケットデータ取得時の例外マッピングテスト。"""

    @pytest.mark.asyncio
    async def test_rate_limit_exceeded_maps_to_rate_limit_error(
        self,
        gateway: CCXTExchangeGateway,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """CCXT RateLimitExceeded が RateLimitError にマッピングされること。"""
        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.fetch_order_book = AsyncMock(
                side_effect=CCXTRateLimitExceeded("Rate limit exceeded")
            )
            mock_ccxt.return_value = mock_exchange

            await gateway.connect("coincheck", exchange_config)

            with pytest.raises(RateLimitError) as exc_info:
                await gateway.fetch_orderbook(currency_pair)

            assert "Rate limit exceeded" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_exchange_not_available_in_fetch_maps_to_exchange_unavailable_error(
        self,
        gateway: CCXTExchangeGateway,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """データ取得時の ExchangeNotAvailable が ExchangeUnavailableError にマッピングされること。"""
        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.fetch_order_book = AsyncMock(
                side_effect=CCXTExchangeNotAvailable("Temporary unavailable")
            )
            mock_ccxt.return_value = mock_exchange

            await gateway.connect("coincheck", exchange_config)

            with pytest.raises(ExchangeUnavailableError) as exc_info:
                await gateway.fetch_orderbook(currency_pair)

            assert "Exchange unavailable" in str(exc_info.value)


class TestCCXTExceptionMappingOrders:
    """注文時の例外マッピングテスト。"""

    @pytest.mark.asyncio
    async def test_insufficient_funds_maps_to_insufficient_funds_error(
        self,
        gateway: CCXTExchangeGateway,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """CCXT InsufficientFunds が InsufficientFundsError にマッピングされること。"""
        from datetime import datetime, timezone

        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.create_order = AsyncMock(
                side_effect=CCXTInsufficientFunds("Insufficient balance")
            )
            mock_ccxt.return_value = mock_exchange

            await gateway.connect("coincheck", exchange_config)

            order = Order(
                order_id="order_123",
                exchange_order_id=None,
                currency_pair=currency_pair,
                order_type=OrderType.MARKET,
                side=OrderSide.BUY,
                quantity=Decimal("999999"),
                price=None,
                stop_price=None,
                status=OrderStatus.PENDING,
                filled_quantity=Decimal("0"),
                average_fill_price=None,
                signal_id=None,
                exchange_id="coincheck",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                error_message=None,
                cancel_condition=None,
            )

            with pytest.raises(InsufficientFundsError) as exc_info:
                await gateway.place_order(order)

            assert "Insufficient funds" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_invalid_order_maps_to_invalid_order_error(
        self,
        gateway: CCXTExchangeGateway,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """CCXT InvalidOrder が InvalidOrderError にマッピングされること。"""
        from datetime import datetime, timezone

        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.create_order = AsyncMock(
                side_effect=CCXTInvalidOrder("Invalid order parameters")
            )
            mock_ccxt.return_value = mock_exchange

            await gateway.connect("coincheck", exchange_config)

            order = Order(
                order_id="order_123",
                exchange_order_id=None,
                currency_pair=currency_pair,
                order_type=OrderType.LIMIT,
                side=OrderSide.BUY,
                quantity=Decimal("0.0001"),  # Invalid quantity
                price=Decimal("1"),
                stop_price=None,
                status=OrderStatus.PENDING,
                filled_quantity=Decimal("0"),
                average_fill_price=None,
                signal_id=None,
                exchange_id="coincheck",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                error_message=None,
                cancel_condition=None,
            )

            with pytest.raises(InvalidOrderError) as exc_info:
                await gateway.place_order(order)

            assert "Invalid order" in str(exc_info.value)
