"""複合通知ゲートウェイ拡張テスト (タスク 27.3).

CompositeNotificationGateway に LINE と Email を統合した
動作をテストする。
"""
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.adapters.gateways.composite_notification import CompositeNotificationGateway
from src.adapters.gateways.email_notification import EmailNotificationGateway
from src.adapters.gateways.line_notification import LineNotificationGateway
from src.adapters.gateways.slack_notification import SlackNotificationGateway
from src.domain.entities.notification import (
    ChannelType,
    NotificationChannel,
)
from src.use_cases.interfaces.notification_gateway import NotificationGateway


# ---------------------------------------------------------------------------
# ヘルパー
# ---------------------------------------------------------------------------


def _make_mock_response(status: int = 200) -> MagicMock:
    """モック HTTP レスポンスを生成する."""
    mock_response = MagicMock()
    mock_response.status = status
    mock_response.__aenter__ = AsyncMock(return_value=mock_response)
    mock_response.__aexit__ = AsyncMock(return_value=False)
    return mock_response


def _make_mock_session(response: MagicMock) -> MagicMock:
    """モック aiohttp セッションを生成する."""
    mock_session = MagicMock()
    mock_session.post = MagicMock(return_value=response)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    return mock_session


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def slack_channel() -> NotificationChannel:
    return NotificationChannel(
        channel_type=ChannelType.SLACK,
        endpoint="https://hooks.slack.com/services/xxx",
        is_active=True,
    )


@pytest.fixture
def line_channel() -> NotificationChannel:
    return NotificationChannel(
        channel_type=ChannelType.LINE,
        endpoint="https://notify-api.line.me/api/notify",
        is_active=True,
        config={"token": "test-line-token"},
    )


@pytest.fixture
def email_channel() -> NotificationChannel:
    return NotificationChannel(
        channel_type=ChannelType.EMAIL,
        endpoint="user@example.com",
        is_active=True,
        config={
            "smtp_host": "smtp.example.com",
            "smtp_port": "587",
            "smtp_username": "sender@example.com",
            "smtp_password": "secret",
        },
    )


@pytest.fixture
def full_composite() -> CompositeNotificationGateway:
    """Slack・LINE・Email を全て含む複合ゲートウェイ."""
    return CompositeNotificationGateway(
        gateways={
            ChannelType.SLACK: SlackNotificationGateway(),
            ChannelType.LINE: LineNotificationGateway(),
            ChannelType.EMAIL: EmailNotificationGateway(),
        }
    )


# ---------------------------------------------------------------------------
# LINE チャネル統合テスト
# ---------------------------------------------------------------------------


class TestCompositeWithLineGateway:
    @pytest.mark.asyncio
    async def test_send_line_via_composite(self, full_composite, line_channel):
        """複合ゲートウェイから LINE チャネルへ送信できる."""
        mock_response = _make_mock_response(200)
        mock_session = _make_mock_session(mock_response)

        with patch("aiohttp.ClientSession", return_value=mock_session):
            result = await full_composite.send(
                channel=line_channel,
                message="LINE テスト通知",
                details={"price": "5000000"},
            )
        assert result is True

    @pytest.mark.asyncio
    async def test_validate_line_channel_via_composite(self, full_composite, line_channel):
        """複合ゲートウェイから LINE チャネルの検証ができる."""
        result = await full_composite.validate_channel(line_channel)
        assert result is True

    @pytest.mark.asyncio
    async def test_send_line_failure_propagated(self, full_composite, line_channel):
        """LINE 送信失敗 (HTTP 400) が False として伝播される."""
        mock_response = _make_mock_response(400)
        mock_session = _make_mock_session(mock_response)

        with patch("aiohttp.ClientSession", return_value=mock_session):
            result = await full_composite.send(
                channel=line_channel,
                message="テスト",
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_line_network_error_propagated(self, full_composite, line_channel):
        """LINE ネットワークエラーが False として伝播される."""
        mock_session = MagicMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session.post.side_effect = Exception("Connection error")

        with patch("aiohttp.ClientSession", return_value=mock_session):
            result = await full_composite.send(
                channel=line_channel,
                message="テスト",
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_line_inactive_channel_via_composite(self, full_composite):
        """非アクティブな LINE チャネルは False を返す."""
        inactive_channel = NotificationChannel(
            channel_type=ChannelType.LINE,
            endpoint="https://notify-api.line.me/api/notify",
            is_active=False,
            config={"token": "test-token"},
        )
        result = await full_composite.validate_channel(inactive_channel)
        assert result is False


# ---------------------------------------------------------------------------
# Email チャネル統合テスト
# ---------------------------------------------------------------------------


class TestCompositeWithEmailGateway:
    @pytest.mark.asyncio
    async def test_send_email_via_composite(self, full_composite, email_channel):
        """複合ゲートウェイからメールチャネルへ送信できる."""
        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            new_callable=AsyncMock,
        ) as mock_smtp_send:
            mock_smtp_send.return_value = ({}, "250 OK")
            result = await full_composite.send(
                channel=email_channel,
                message="メールテスト通知",
                details={"order_id": "ord-001"},
            )
        assert result is True
        mock_smtp_send.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_validate_email_channel_via_composite(self, full_composite, email_channel):
        """複合ゲートウェイからメールチャネルの検証ができる."""
        result = await full_composite.validate_channel(email_channel)
        assert result is True

    @pytest.mark.asyncio
    async def test_send_email_smtp_error_propagated(self, full_composite, email_channel):
        """SMTP エラーが False として伝播される."""
        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            new_callable=AsyncMock,
        ) as mock_smtp_send:
            mock_smtp_send.side_effect = Exception("SMTP error")
            result = await full_composite.send(
                channel=email_channel,
                message="テスト",
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_email_missing_smtp_host_via_composite(self, full_composite):
        """SMTP ホスト未設定のメールチャネルは False を返す."""
        bad_channel = NotificationChannel(
            channel_type=ChannelType.EMAIL,
            endpoint="user@example.com",
            is_active=True,
            config={
                "smtp_port": "587",
                "smtp_username": "sender@example.com",
                "smtp_password": "secret",
            },
        )
        result = await full_composite.validate_channel(bad_channel)
        assert result is False


# ---------------------------------------------------------------------------
# 全チャネル統合テスト
# ---------------------------------------------------------------------------


class TestCompositeAllChannels:
    @pytest.mark.asyncio
    async def test_all_three_channels_registered(self, full_composite):
        """Slack・LINE・Email の 3 チャネルが登録されている."""
        assert ChannelType.SLACK in full_composite._gateways
        assert ChannelType.LINE in full_composite._gateways
        assert ChannelType.EMAIL in full_composite._gateways

    @pytest.mark.asyncio
    async def test_line_gateway_is_line_notification_gateway(self, full_composite):
        """LINE ゲートウェイが LineNotificationGateway のインスタンスである."""
        assert isinstance(full_composite._gateways[ChannelType.LINE], LineNotificationGateway)

    @pytest.mark.asyncio
    async def test_email_gateway_is_email_notification_gateway(self, full_composite):
        """Email ゲートウェイが EmailNotificationGateway のインスタンスである."""
        assert isinstance(
            full_composite._gateways[ChannelType.EMAIL], EmailNotificationGateway
        )

    @pytest.mark.asyncio
    async def test_slack_gateway_is_slack_notification_gateway(self, full_composite):
        """Slack ゲートウェイが SlackNotificationGateway のインスタンスである."""
        assert isinstance(
            full_composite._gateways[ChannelType.SLACK], SlackNotificationGateway
        )

    @pytest.mark.asyncio
    async def test_register_line_gateway_after_construction(self):
        """構築後に LINE ゲートウェイを動的に登録できる."""
        composite = CompositeNotificationGateway(
            gateways={ChannelType.SLACK: SlackNotificationGateway()}
        )
        assert ChannelType.LINE not in composite._gateways

        composite.register(ChannelType.LINE, LineNotificationGateway())
        assert ChannelType.LINE in composite._gateways
        assert isinstance(composite._gateways[ChannelType.LINE], LineNotificationGateway)

    @pytest.mark.asyncio
    async def test_register_email_gateway_after_construction(self):
        """構築後に Email ゲートウェイを動的に登録できる."""
        composite = CompositeNotificationGateway(gateways={})
        composite.register(ChannelType.EMAIL, EmailNotificationGateway())
        assert ChannelType.EMAIL in composite._gateways
        assert isinstance(composite._gateways[ChannelType.EMAIL], EmailNotificationGateway)

    @pytest.mark.asyncio
    async def test_replace_line_gateway_with_new_instance(self):
        """LINE ゲートウェイを別のインスタンスに置き換えられる."""
        original = LineNotificationGateway()
        replacement = LineNotificationGateway()
        composite = CompositeNotificationGateway(
            gateways={ChannelType.LINE: original}
        )
        composite.register(ChannelType.LINE, replacement)
        assert composite._gateways[ChannelType.LINE] is replacement
