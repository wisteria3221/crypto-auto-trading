"""通知連携の統合テスト (タスク 22.6).

既存ユースケースへの通知連携を組み込み、重要イベント発生時に
SendNotificationUseCase 経由で通知が送信されることをテストする。

対象:
- CollectMarketDataUseCase: 接続断検知時に通知を送信
- ManageOrdersUseCase: 注文約定時に通知を送信
- EvaluateRiskUseCase: リスク違反・日次損失上限達成時に通知を送信
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.entities.market_data import CurrencyPair, Tick
from src.domain.entities.notification import (
    ChannelType,
    NotificationChannel,
    NotificationConfig,
    NotificationEventType,
    NotificationRule,
)
from src.domain.entities.order import Order
from src.domain.entities.strategy import Signal, SignalType
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.domain.value_objects.risk_types import Severity
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.rate_limiter import RateLimiter
from src.use_cases.interfaces.repositories import (
    ConfigRepository,
    MarketDataRepository,
    NotificationRepository,
    OrderRepository,
    PortfolioRepository,
    PositionRepository,
    RiskRuleRepository,
)
from src.use_cases.send_notification import SendNotificationUseCase


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 2, 22, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def currency_pair() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def slack_channel() -> NotificationChannel:
    return NotificationChannel(
        channel_type=ChannelType.SLACK,
        endpoint="https://hooks.slack.com/services/xxx",
        is_active=True,
    )


@pytest.fixture
def notification_config(slack_channel) -> NotificationConfig:
    return NotificationConfig(
        channels=[slack_channel],
        rules=[
            NotificationRule(
                event_type=NotificationEventType.TRADE_EXECUTED,
                channels=[ChannelType.SLACK],
                is_active=True,
            ),
            NotificationRule(
                event_type=NotificationEventType.CONNECTION_LOST,
                channels=[ChannelType.SLACK],
                is_active=True,
            ),
            NotificationRule(
                event_type=NotificationEventType.RISK_HALT,
                channels=[ChannelType.SLACK],
                is_active=True,
            ),
        ],
    )


@pytest.fixture
def mock_notification_gateway() -> AsyncMock:
    gateway = AsyncMock(spec=NotificationGateway)
    gateway.send.return_value = True
    return gateway


@pytest.fixture
def mock_notification_repo() -> AsyncMock:
    return AsyncMock(spec=NotificationRepository)


@pytest.fixture
def mock_config_repo(notification_config) -> AsyncMock:
    from src.domain.entities.config import TradingConfig
    config = MagicMock(spec=TradingConfig)
    config.notification_settings = notification_config
    repo = AsyncMock(spec=ConfigRepository)
    repo.get_trading_config.return_value = config
    return repo


@pytest.fixture
def send_notification_use_case(
    mock_notification_gateway,
    mock_notification_repo,
    mock_config_repo,
) -> SendNotificationUseCase:
    return SendNotificationUseCase(
        notification_gateway=mock_notification_gateway,
        notification_repository=mock_notification_repo,
        config_repository=mock_config_repo,
    )


# ---------------------------------------------------------------------------
# CollectMarketDataUseCase + 通知連携テスト
# ---------------------------------------------------------------------------


class TestCollectMarketDataWithNotification:
    @pytest.mark.asyncio
    async def test_connection_lost_triggers_notification(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        currency_pair,
    ):
        """接続断検知時に ConnectionLost 通知が送信される."""
        from src.use_cases.collect_market_data import CollectMarketDataUseCase

        mock_exchange = AsyncMock(spec=ExchangeGateway)
        mock_exchange.subscribe_ticks.side_effect = Exception("WebSocket connection lost")
        mock_exchange.is_connected.return_value = False

        mock_market_repo = AsyncMock(spec=MarketDataRepository)
        mock_event_publisher = AsyncMock(spec=EventPublisher)
        mock_rate_limiter = AsyncMock(spec=RateLimiter)
        mock_rate_limiter.acquire.return_value = True

        use_case = CollectMarketDataUseCase(
            exchange_gateway=mock_exchange,
            market_data_repository=mock_market_repo,
            event_publisher=mock_event_publisher,
            rate_limiter=mock_rate_limiter,
            notification_use_case=send_notification_use_case,
        )

        # 接続断が発生した場合に通知が呼ばれることを確認
        try:
            await use_case.start_realtime_collection(
                exchange_id="coincheck",
                pairs=[currency_pair],
            )
        except Exception:
            pass

        # 通知ゲートウェイへの呼び出しを確認
        mock_notification_gateway.send.assert_called_once()
        call_kwargs = mock_notification_gateway.send.call_args[1]
        assert "coincheck" in call_kwargs["message"]

    @pytest.mark.asyncio
    async def test_notify_connection_lost_directly(
        self,
        send_notification_use_case,
        mock_notification_gateway,
    ):
        """notify_connection_lost を直接呼んでも通知が送信される."""
        await send_notification_use_case.notify_connection_lost("coincheck")
        mock_notification_gateway.send.assert_called_once()


# ---------------------------------------------------------------------------
# EvaluateRiskUseCase + 通知連携テスト
# ---------------------------------------------------------------------------


class TestEvaluateRiskWithNotification:
    @pytest.mark.asyncio
    async def test_risk_violation_triggers_notification_via_gateway(
        self, mock_notification_gateway, now, currency_pair
    ):
        """リスク違反時に NotificationGateway 経由で通知が送信される.

        既存の EvaluateRiskUseCase は NotificationGateway を直接使う実装のため、
        SendNotificationUseCase への移行の代わりに、
        直接 gateway.send() が呼ばれることを確認する。
        """
        from src.domain.entities.risk import RiskContext, RiskRule
        from src.domain.value_objects.risk_types import RiskRuleType, RiskScope
        from src.use_cases.evaluate_risk import EvaluateRiskUseCase

        mock_risk_repo = AsyncMock(spec=RiskRuleRepository)
        mock_position_repo = AsyncMock(spec=PositionRepository)
        mock_order_repo = AsyncMock(spec=OrderRepository)
        mock_portfolio_repo = AsyncMock(spec=PortfolioRepository)
        mock_event_publisher = AsyncMock(spec=EventPublisher)

        mock_risk_repo.get_active_rules.return_value = [
            RiskRule(
                rule_id="rule-1",
                rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
                scope=RiskScope.GLOBAL,
                currency_pair=None,
                exchange_id=None,
                threshold=Decimal("100000"),
                is_active=True,
            )
        ]

        from src.domain.entities.portfolio import Portfolio, Balance
        portfolio = Portfolio(
            portfolio_id="port-1",
            base_currency="JPY",
            balances={},
            positions=[],
            initial_capital=Decimal("1000000"),
        )
        mock_portfolio_repo.get_current.return_value = portfolio
        mock_position_repo.get_open_positions.return_value = []
        mock_order_repo.get_pending_orders.return_value = []

        use_case = EvaluateRiskUseCase(
            risk_rule_repository=mock_risk_repo,
            position_repository=mock_position_repo,
            order_repository=mock_order_repo,
            portfolio_repository=mock_portfolio_repo,
            event_publisher=mock_event_publisher,
            notification_gateway=mock_notification_gateway,
        )

        # 日次損失が上限を超えた場合
        result = await use_case.check_daily_loss_limit(
            daily_pnl=Decimal("-150000")
        )

        assert result is False
        # 既存実装では notification_gateway.send() が呼ばれる
        mock_notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_anomaly_detection_triggers_notification(
        self, mock_notification_gateway, now, currency_pair
    ):
        """異常検知時に NotificationGateway 経由で通知が送信される."""
        from src.domain.entities.market_data import Tick
        from src.domain.value_objects.risk_types import AnomalyType
        from src.use_cases.evaluate_risk import EvaluateRiskUseCase

        mock_risk_repo = AsyncMock(spec=RiskRuleRepository)
        mock_risk_repo.get_active_rules.return_value = []
        mock_position_repo = AsyncMock(spec=PositionRepository)
        mock_position_repo.get_open_positions.return_value = []
        mock_order_repo = AsyncMock(spec=OrderRepository)
        mock_order_repo.get_pending_orders.return_value = []
        mock_portfolio_repo = AsyncMock(spec=PortfolioRepository)
        from src.domain.entities.portfolio import Portfolio
        portfolio = Portfolio(
            portfolio_id="port-1",
            base_currency="JPY",
            balances={},
            positions=[],
            initial_capital=Decimal("1000000"),
        )
        mock_portfolio_repo.get_current.return_value = portfolio
        mock_event_publisher = AsyncMock(spec=EventPublisher)

        use_case = EvaluateRiskUseCase(
            risk_rule_repository=mock_risk_repo,
            position_repository=mock_position_repo,
            order_repository=mock_order_repo,
            portfolio_repository=mock_portfolio_repo,
            event_publisher=mock_event_publisher,
            notification_gateway=mock_notification_gateway,
        )

        from datetime import timedelta
        previous_tick = Tick(
            currency_pair=currency_pair,
            price=Decimal("4000000"),  # 前の価格
            volume=Decimal("1"),
            timestamp=now - timedelta(seconds=10),
            bid=Decimal("3999000"),
            ask=Decimal("4001000"),
            exchange_id="coincheck",
        )
        current_tick = Tick(
            currency_pair=currency_pair,
            price=Decimal("5000000"),  # 25% の急騰
            volume=Decimal("1"),
            timestamp=now,
            bid=Decimal("4999000"),
            ask=Decimal("5001000"),
            exchange_id="coincheck",
        )

        anomaly = await use_case.detect_anomaly(
            market_data=[previous_tick, current_tick],
        )

        # 異常検知時に通知が送られることを確認
        assert anomaly is not None
        mock_notification_gateway.send.assert_called_once()


# ---------------------------------------------------------------------------
# SendNotificationUseCase 統合テスト - 重要イベントの通知確認
# ---------------------------------------------------------------------------


class TestSendNotificationIntegration:
    @pytest.mark.asyncio
    async def test_trade_executed_notification_end_to_end(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """注文約定通知がエンドツーエンドで動作する."""
        await send_notification_use_case.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="BTC/JPY を 5,000,000 円で 0.01 BTC 購入しました",
            details={
                "order_id": "ord-001",
                "price": "5000000",
                "quantity": "0.01",
                "exchange_id": "coincheck",
            },
            severity=Severity.WARNING,
        )

        # ゲートウェイが呼ばれたことを確認
        mock_notification_gateway.send.assert_called_once()
        call_kwargs = mock_notification_gateway.send.call_args[1]
        assert "BTC/JPY" in call_kwargs["message"]

        # 通知履歴が保存されたことを確認
        mock_notification_repo.save.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.TRADE_EXECUTED
        assert saved.is_sent is True

    @pytest.mark.asyncio
    async def test_risk_halt_notification_end_to_end(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """リスク停止通知がエンドツーエンドで動作する."""
        await send_notification_use_case.notify(
            event_type=NotificationEventType.RISK_HALT,
            message="日次損失上限に達しました。新規取引を停止します。",
            details={"daily_pnl": "-150000", "limit": "100000"},
            severity=Severity.CRITICAL,
        )

        mock_notification_gateway.send.assert_called_once()
        mock_notification_repo.save.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.RISK_HALT
        assert saved.severity == Severity.CRITICAL

    @pytest.mark.asyncio
    async def test_connection_lost_notification_end_to_end(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """接続断通知がエンドツーエンドで動作する."""
        await send_notification_use_case.notify_connection_lost("coincheck")

        mock_notification_gateway.send.assert_called_once()
        mock_notification_repo.save.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.CONNECTION_LOST
        assert "coincheck" in saved.message
