"""
CCXT取引所ゲートウェイのテスト。

タスク 8.1: CCXT Exchange Gateway を実装する。
ExchangeGateway インターフェースを実装し、ccxt.pro の WebSocket 接続（watchTicker, watchTrades）、
REST API（fetch_orderbook, fetch_ohlcv, create_order, cancel_order, fetch_order, fetch_balance）をラップする。
暗号化サービスを用いた API キーの復号、レートリミッターによる二重制御を含む。
(要件: 1, 4)
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.entities.config import ExchangeConfig, RateLimitConfig
from src.domain.entities.market_data import CurrencyPair, OHLCV, OrderBook, OrderBookEntry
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
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestCCXTExchangeGatewayModuleExists:
    """ccxt_exchange_gateway.py モジュールの存在確認テスト。"""

    def test_module_file_exists(self) -> None:
        """src/adapters/gateways/ccxt_exchange_gateway.py ファイルが存在すること。"""
        module_path = PROJECT_ROOT / "src" / "adapters" / "gateways" / "ccxt_exchange_gateway.py"
        assert module_path.is_file(), "src/adapters/gateways/ccxt_exchange_gateway.py が存在しません"

    def test_module_is_importable(self) -> None:
        """ccxt_exchange_gateway モジュールがインポート可能であること。"""
        from src.adapters.gateways import ccxt_exchange_gateway  # noqa: F401

        assert ccxt_exchange_gateway is not None


class TestCCXTExchangeGatewayClass:
    """CCXTExchangeGateway クラスの定義テスト。"""

    def test_class_exists(self) -> None:
        """CCXTExchangeGateway クラスが定義されていること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        assert CCXTExchangeGateway is not None

    def test_implements_exchange_gateway_interface(self) -> None:
        """CCXTExchangeGateway が ExchangeGateway ABC を実装していること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        assert issubclass(CCXTExchangeGateway, ExchangeGateway)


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


class TestCCXTExchangeGatewayInitialization:
    """CCXTExchangeGateway の初期化テスト。"""

    @pytest.mark.asyncio
    async def test_gateway_initialization(
        self, mock_encryption_service: AsyncMock, mock_rate_limiter: AsyncMock
    ) -> None:
        """ゲートウェイが正しく初期化されること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        gateway = CCXTExchangeGateway(
            encryption_service=mock_encryption_service,
            rate_limiter=mock_rate_limiter,
        )
        assert gateway is not None
        assert not gateway.is_connected()


class TestCCXTExchangeGatewayConnection:
    """CCXTExchangeGateway の接続・切断テスト。"""

    @pytest.mark.asyncio
    async def test_connect_success(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
    ) -> None:
        """取引所への接続が成功すること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )
            await gateway.connect("coincheck", exchange_config)

            # APIキーが復号化されること
            assert mock_encryption_service.decrypt.call_count == 2

            # マーケット情報がロードされること
            mock_exchange.load_markets.assert_called_once()

            # 接続状態になること
            assert gateway.is_connected()

    @pytest.mark.asyncio
    async def test_connect_with_invalid_credentials(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
    ) -> None:
        """無効な認証情報で接続するとExchangeAuthErrorが発生すること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            import ccxt
            mock_exchange.load_markets = AsyncMock(side_effect=ccxt.AuthenticationError("Invalid API key"))
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )

            with pytest.raises(ExchangeAuthError):
                await gateway.connect("coincheck", exchange_config)

    @pytest.mark.asyncio
    async def test_disconnect(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
    ) -> None:
        """取引所から切断できること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.close = AsyncMock()
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )
            await gateway.connect("coincheck", exchange_config)
            await gateway.disconnect("coincheck")

            # 取引所が閉じられること
            mock_exchange.close.assert_called_once()

            # 切断状態になること
            assert not gateway.is_connected()


class TestCCXTExchangeGatewayWebSocket:
    """CCXTExchangeGateway の WebSocket テスト。"""

    @pytest.mark.asyncio
    async def test_subscribe_ticks(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """ティックデータの購読ができること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.watch_ticker = AsyncMock(
                return_value={
                    "symbol": "BTC/JPY",
                    "last": 5000000,
                    "bid": 4999000,
                    "ask": 5001000,
                    "baseVolume": 1.5,
                    "timestamp": 1234567890000,
                }
            )
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )
            await gateway.connect("coincheck", exchange_config)

            callback = AsyncMock()
            await gateway.subscribe_ticks([currency_pair], callback)

            # コールバックが呼ばれること
            assert callback.called


class TestCCXTExchangeGatewayRESTAPI:
    """CCXTExchangeGateway の REST API テスト。"""

    @pytest.mark.asyncio
    async def test_fetch_orderbook(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """板情報を取得できること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.fetch_order_book = AsyncMock(
                return_value={
                    "bids": [[5000000, 1.5], [4999000, 2.0]],
                    "asks": [[5001000, 1.2], [5002000, 1.8]],
                    "timestamp": 1234567890000,
                }
            )
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )
            await gateway.connect("coincheck", exchange_config)

            orderbook = await gateway.fetch_orderbook(currency_pair)

            # レートリミッターが呼ばれること
            mock_rate_limiter.acquire.assert_called()

            # OrderBookが返されること
            assert isinstance(orderbook, OrderBook)
            assert len(orderbook.bids) == 2
            assert len(orderbook.asks) == 2
            assert orderbook.bids[0].price == Decimal("5000000")

    @pytest.mark.asyncio
    async def test_fetch_ohlcv(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """OHLCV データを取得できること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.fetch_ohlcv = AsyncMock(
                return_value=[
                    [1234567890000, 5000000, 5100000, 4900000, 5050000, 10.5],
                    [1234567900000, 5050000, 5150000, 5000000, 5100000, 12.3],
                ]
            )
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )
            await gateway.connect("coincheck", exchange_config)

            ohlcv_list = await gateway.fetch_ohlcv(currency_pair, Timeframe.M1, limit=2)

            # レートリミッターが呼ばれること
            mock_rate_limiter.acquire.assert_called()

            # OHLCV リストが返されること
            assert len(ohlcv_list) == 2
            assert all(isinstance(ohlcv, OHLCV) for ohlcv in ohlcv_list)
            assert ohlcv_list[0].open == Decimal("5000000")
            assert ohlcv_list[0].close == Decimal("5050000")

    @pytest.mark.asyncio
    async def test_place_order(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """注文を発行できること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.create_order = AsyncMock(
                return_value={
                    "id": "exchange_order_123",
                    "status": "open",
                    "filled": 0,
                    "average": None,
                }
            )
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )
            await gateway.connect("coincheck", exchange_config)

            order = Order(
                order_id="order_123",
                exchange_order_id=None,
                currency_pair=currency_pair,
                order_type=OrderType.MARKET,
                side=OrderSide.BUY,
                quantity=Decimal("0.1"),
                price=None,
                stop_price=None,
                status=OrderStatus.PENDING,
                filled_quantity=Decimal("0"),
                average_fill_price=None,
                signal_id="signal_123",
                exchange_id="coincheck",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
                error_message=None,
                cancel_condition=None,
            )

            result = await gateway.place_order(order)

            # レートリミッターが呼ばれること
            mock_rate_limiter.acquire.assert_called()

            # 注文が送信されること
            mock_exchange.create_order.assert_called_once()

            # 更新された Order が返されること
            assert result.exchange_order_id == "exchange_order_123"
            assert result.status == OrderStatus.SUBMITTED

    @pytest.mark.asyncio
    async def test_fetch_balances(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
    ) -> None:
        """残高を取得できること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            mock_exchange.fetch_balance = AsyncMock(
                return_value={
                    "BTC": {"free": 1.5, "used": 0.5, "total": 2.0},
                    "JPY": {"free": 500000, "used": 100000, "total": 600000},
                }
            )
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )
            await gateway.connect("coincheck", exchange_config)

            balances = await gateway.fetch_balances()

            # レートリミッターが呼ばれること
            mock_rate_limiter.acquire.assert_called()

            # Balance 辞書が返されること
            assert "BTC" in balances
            assert isinstance(balances["BTC"], Balance)
            assert balances["BTC"].free == Decimal("1.5")
            assert balances["BTC"].total == Decimal("2.0")


class TestCCXTExchangeGatewayRateLimitHandling:
    """CCXTExchangeGateway のレートリミット処理テスト。"""

    @pytest.mark.asyncio
    async def test_rate_limit_exceeded(
        self,
        mock_encryption_service: AsyncMock,
        mock_rate_limiter: AsyncMock,
        exchange_config: ExchangeConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """レートリミット超過時に RateLimitError が発生すること。"""
        from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway

        with patch("ccxt.pro.coincheck") as mock_ccxt:
            mock_exchange = AsyncMock()
            mock_exchange.load_markets = AsyncMock()
            import ccxt
            mock_exchange.fetch_order_book = AsyncMock(
                side_effect=ccxt.RateLimitExceeded("Rate limit exceeded")
            )
            mock_ccxt.return_value = mock_exchange

            gateway = CCXTExchangeGateway(
                encryption_service=mock_encryption_service,
                rate_limiter=mock_rate_limiter,
            )
            await gateway.connect("coincheck", exchange_config)

            with pytest.raises(RateLimitError):
                await gateway.fetch_orderbook(currency_pair)
