"""SendNotificationUseCaseのテスト (タスク 22.5).

通知設定に従って適切なチャネルへ通知を送信するユースケースをテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.entities.notification import (
    ChannelType,
    Notification,
    NotificationChannel,
    NotificationConfig,
    NotificationEventType,
    NotificationRule,
)
from src.domain.value_objects.risk_types import Severity
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import ConfigRepository, NotificationRepository
from src.use_cases.send_notification import SendNotificationUseCase


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 2, 22, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def slack_channel() -> NotificationChannel:
    return NotificationChannel(
        channel_type=ChannelType.SLACK,
        endpoint="https://hooks.slack.com/services/xxx",
        is_active=True,
    )


@pytest.fixture
def notification_config(slack_channel) -> NotificationConfig:
    rule = NotificationRule(
        event_type=NotificationEventType.TRADE_EXECUTED,
        channels=[ChannelType.SLACK],
        is_active=True,
    )
    risk_rule = NotificationRule(
        event_type=NotificationEventType.RISK_HALT,
        channels=[ChannelType.SLACK],
        is_active=True,
    )
    connection_rule = NotificationRule(
        event_type=NotificationEventType.CONNECTION_LOST,
        channels=[ChannelType.SLACK],
        is_active=True,
    )
    return NotificationConfig(
        channels=[slack_channel],
        rules=[rule, risk_rule, connection_rule],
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
def use_case(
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
# notify テスト
# ---------------------------------------------------------------------------


class TestSendNotificationUseCaseNotify:
    @pytest.mark.asyncio
    async def test_notify_sends_to_active_channels(
        self, use_case, mock_notification_gateway, mock_notification_repo
    ):
        """アクティブなチャネルへ通知を送信する."""
        await use_case.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="BTC を購入しました",
            details={"price": "5000000"},
        )
        mock_notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_notify_saves_notification_to_repo(
        self, use_case, mock_notification_repo
    ):
        """通知履歴をリポジトリに保存する."""
        await use_case.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="テスト通知",
        )
        mock_notification_repo.save.assert_called_once()
        saved_notification = mock_notification_repo.save.call_args[0][0]
        assert isinstance(saved_notification, Notification)

    @pytest.mark.asyncio
    async def test_notify_with_no_matching_channels_does_not_send(
        self, use_case, mock_notification_gateway
    ):
        """対応するルールがないイベントは送信しない."""
        await use_case.notify(
            event_type=NotificationEventType.PNL_THRESHOLD,
            message="PNL 通知",
        )
        mock_notification_gateway.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_notify_saves_notification_even_when_no_channels(
        self, use_case, mock_notification_repo
    ):
        """チャネルがない場合も通知履歴は保存する."""
        await use_case.notify(
            event_type=NotificationEventType.PNL_THRESHOLD,
            message="PNL 通知",
        )
        mock_notification_repo.save.assert_called_once()

    @pytest.mark.asyncio
    async def test_notify_marks_notification_as_sent_on_success(
        self, use_case, mock_notification_repo
    ):
        """送信成功時、通知を is_sent=True でリポジトリに保存する."""
        await use_case.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="テスト通知",
        )
        saved_notification: Notification = mock_notification_repo.save.call_args[0][0]
        assert saved_notification.is_sent is True

    @pytest.mark.asyncio
    async def test_notify_send_failure_still_saves_notification(
        self,
        mock_notification_repo,
        mock_config_repo,
    ):
        """送信失敗時も通知履歴は保存する."""
        failing_gateway = AsyncMock(spec=NotificationGateway)
        failing_gateway.send.return_value = False
        uc = SendNotificationUseCase(
            notification_gateway=failing_gateway,
            notification_repository=mock_notification_repo,
            config_repository=mock_config_repo,
        )
        await uc.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="テスト通知",
        )
        mock_notification_repo.save.assert_called_once()

    @pytest.mark.asyncio
    async def test_notify_passes_correct_message_to_gateway(
        self, use_case, mock_notification_gateway
    ):
        """メッセージが正しくゲートウェイへ渡される."""
        await use_case.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="テスト通知メッセージ",
            details={"key": "value"},
        )
        call_kwargs = mock_notification_gateway.send.call_args[1]
        assert call_kwargs["message"] == "テスト通知メッセージ"
        assert call_kwargs["details"] == {"key": "value"}

    @pytest.mark.asyncio
    async def test_notify_handles_config_repo_error(
        self, mock_notification_gateway, mock_notification_repo
    ):
        """設定取得エラー時は送信をスキップする."""
        error_config_repo = AsyncMock(spec=ConfigRepository)
        error_config_repo.get_trading_config.side_effect = Exception("DB error")

        uc = SendNotificationUseCase(
            notification_gateway=mock_notification_gateway,
            notification_repository=mock_notification_repo,
            config_repository=error_config_repo,
        )
        # 例外が発生しないことを確認する
        await uc.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="テスト",
        )
        mock_notification_gateway.send.assert_not_called()


# ---------------------------------------------------------------------------
# notify_connection_lost テスト
# ---------------------------------------------------------------------------


class TestSendNotificationUseCaseNotifyConnectionLost:
    @pytest.mark.asyncio
    async def test_notify_connection_lost_sends_notification(
        self, use_case, mock_notification_gateway
    ):
        """接続断通知を送信する."""
        await use_case.notify_connection_lost(exchange_id="coincheck")
        mock_notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_notify_connection_lost_includes_exchange_id(
        self, use_case, mock_notification_gateway
    ):
        """メッセージに取引所IDを含める."""
        await use_case.notify_connection_lost(exchange_id="coincheck")
        call_kwargs = mock_notification_gateway.send.call_args[1]
        assert "coincheck" in call_kwargs["message"]

    @pytest.mark.asyncio
    async def test_notify_connection_lost_uses_connection_lost_event_type(
        self, use_case, mock_notification_repo
    ):
        """CONNECTION_LOST イベントタイプで通知を保存する."""
        await use_case.notify_connection_lost(exchange_id="coincheck")
        saved: Notification = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.CONNECTION_LOST
