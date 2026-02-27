"""メール通知ゲートウェイのテスト (タスク 27.2).

EmailNotificationGateway の正常系・異常系をモックを使用してテストする。
SMTP通信は aiosmtplib をモックして単体テストする。
"""
from email.message import EmailMessage
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.adapters.gateways.email_notification import EmailNotificationGateway
from src.domain.entities.notification import (
    ChannelType,
    NotificationChannel,
)


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def email_channel() -> NotificationChannel:
    """テスト用メールチャネル."""
    return NotificationChannel(
        channel_type=ChannelType.EMAIL,
        endpoint="user@example.com",
        is_active=True,
        config={
            "smtp_host": "smtp.example.com",
            "smtp_port": "587",
            "smtp_username": "sender@example.com",
            "smtp_password": "secret",
            "from_address": "crypto-bot@example.com",
        },
    )


@pytest.fixture
def gateway() -> EmailNotificationGateway:
    """EmailNotificationGateway インスタンス."""
    return EmailNotificationGateway()


# ---------------------------------------------------------------------------
# send テスト
# ---------------------------------------------------------------------------


class TestEmailNotificationGatewaySend:
    @pytest.mark.asyncio
    async def test_send_success(self, gateway, email_channel):
        """正常送信で True を返す."""
        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            new_callable=AsyncMock,
        ) as mock_send:
            mock_send.return_value = ({}, "250 OK")
            result = await gateway.send(
                channel=email_channel,
                message="テストメッセージ",
                details={"key": "value"},
            )
        assert result is True
        mock_send.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_send_network_error_returns_false(self, gateway, email_channel):
        """SMTP エラー時に False を返す."""
        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            new_callable=AsyncMock,
        ) as mock_send:
            mock_send.side_effect = Exception("SMTP connection refused")
            result = await gateway.send(
                channel=email_channel,
                message="テストメッセージ",
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_builds_correct_recipient(self, gateway, email_channel):
        """送信先が channel.endpoint (メールアドレス) になる."""
        captured_messages: list[EmailMessage] = []

        async def capture_send(message, **kwargs):
            captured_messages.append(message)
            return ({}, "250 OK")

        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            side_effect=capture_send,
        ):
            await gateway.send(
                channel=email_channel,
                message="BTC 購入",
            )

        assert len(captured_messages) == 1
        msg = captured_messages[0]
        assert email_channel.endpoint in msg["To"]

    @pytest.mark.asyncio
    async def test_send_uses_smtp_config(self, gateway, email_channel):
        """SMTP 接続設定が channel.config から読み取られる."""
        captured_kwargs: dict[str, Any] = {}

        async def capture_send(message, **kwargs):
            captured_kwargs.update(kwargs)
            return ({}, "250 OK")

        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            side_effect=capture_send,
        ):
            await gateway.send(
                channel=email_channel,
                message="テスト",
            )

        assert captured_kwargs.get("hostname") == "smtp.example.com"
        assert captured_kwargs.get("port") == 587
        assert captured_kwargs.get("username") == "sender@example.com"
        assert captured_kwargs.get("password") == "secret"

    @pytest.mark.asyncio
    async def test_send_includes_message_in_body(self, gateway, email_channel):
        """メッセージ本文が送信される."""
        captured_messages: list[EmailMessage] = []

        async def capture_send(message, **kwargs):
            captured_messages.append(message)
            return ({}, "250 OK")

        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            side_effect=capture_send,
        ):
            await gateway.send(
                channel=email_channel,
                message="BTC 購入完了",
                details={"price": "5000000", "quantity": "0.01"},
            )

        msg = captured_messages[0]
        body = msg.get_body()
        content = body.get_content() if body else ""
        assert "BTC 購入完了" in content

    @pytest.mark.asyncio
    async def test_send_appends_details_to_body(self, gateway, email_channel):
        """details がメール本文に追加される."""
        captured_messages: list[EmailMessage] = []

        async def capture_send(message, **kwargs):
            captured_messages.append(message)
            return ({}, "250 OK")

        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            side_effect=capture_send,
        ):
            await gateway.send(
                channel=email_channel,
                message="注文約定",
                details={"order_id": "ord-001", "price": "100"},
            )

        msg = captured_messages[0]
        body = msg.get_body()
        content = body.get_content() if body else ""
        assert "order_id" in content
        assert "ord-001" in content

    @pytest.mark.asyncio
    async def test_send_with_no_details(self, gateway, email_channel):
        """details なしで送信できる."""
        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            new_callable=AsyncMock,
        ) as mock_send:
            mock_send.return_value = ({}, "250 OK")
            result = await gateway.send(
                channel=email_channel,
                message="シンプルメッセージ",
            )
        assert result is True

    @pytest.mark.asyncio
    async def test_send_missing_smtp_host_returns_false(self, gateway):
        """SMTP ホストが設定されていない場合は False を返す."""
        channel_without_host = NotificationChannel(
            channel_type=ChannelType.EMAIL,
            endpoint="user@example.com",
            is_active=True,
            config={
                # smtp_host is missing
                "smtp_port": "587",
                "smtp_username": "sender@example.com",
                "smtp_password": "secret",
            },
        )
        result = await gateway.send(
            channel=channel_without_host,
            message="テスト",
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_uses_start_tls(self, gateway, email_channel):
        """START_TLS フラグが設定される (ポート587はSTARTTLS)."""
        captured_kwargs: dict[str, Any] = {}

        async def capture_send(message, **kwargs):
            captured_kwargs.update(kwargs)
            return ({}, "250 OK")

        with patch(
            "src.adapters.gateways.email_notification.aiosmtplib.send",
            side_effect=capture_send,
        ):
            await gateway.send(
                channel=email_channel,
                message="テスト",
            )

        # start_tls=True か use_tls=True のどちらかが設定されることを確認
        assert captured_kwargs.get("start_tls") is True or captured_kwargs.get("use_tls") is True


# ---------------------------------------------------------------------------
# validate_channel テスト
# ---------------------------------------------------------------------------


class TestEmailNotificationGatewayValidateChannel:
    @pytest.mark.asyncio
    async def test_validate_email_channel_returns_true(self, gateway, email_channel):
        """EMAIL チャネルは valid として True を返す."""
        result = await gateway.validate_channel(email_channel)
        assert result is True

    @pytest.mark.asyncio
    async def test_validate_non_email_channel_returns_false(self, gateway):
        """EMAIL 以外のチャネルは False を返す."""
        slack_channel = NotificationChannel(
            channel_type=ChannelType.SLACK,
            endpoint="https://hooks.slack.com/services/xxx",
            is_active=True,
        )
        result = await gateway.validate_channel(slack_channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_empty_endpoint_returns_false(self, gateway):
        """エンドポイント (送信先メールアドレス) が空の場合は False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.EMAIL,
            endpoint="",
            is_active=True,
            config={
                "smtp_host": "smtp.example.com",
                "smtp_port": "587",
                "smtp_username": "sender@example.com",
                "smtp_password": "secret",
            },
        )
        result = await gateway.validate_channel(channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_inactive_channel_returns_false(self, gateway):
        """非アクティブなチャネルは False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.EMAIL,
            endpoint="user@example.com",
            is_active=False,
            config={
                "smtp_host": "smtp.example.com",
                "smtp_port": "587",
                "smtp_username": "sender@example.com",
                "smtp_password": "secret",
            },
        )
        result = await gateway.validate_channel(channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_missing_smtp_host_returns_false(self, gateway):
        """SMTP ホストが未設定の場合は False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.EMAIL,
            endpoint="user@example.com",
            is_active=True,
            config={
                "smtp_port": "587",
                "smtp_username": "sender@example.com",
                "smtp_password": "secret",
            },
        )
        result = await gateway.validate_channel(channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_missing_smtp_username_returns_false(self, gateway):
        """SMTP ユーザー名が未設定の場合は False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.EMAIL,
            endpoint="user@example.com",
            is_active=True,
            config={
                "smtp_host": "smtp.example.com",
                "smtp_port": "587",
                "smtp_password": "secret",
            },
        )
        result = await gateway.validate_channel(channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_missing_smtp_password_returns_false(self, gateway):
        """SMTP パスワードが未設定の場合は False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.EMAIL,
            endpoint="user@example.com",
            is_active=True,
            config={
                "smtp_host": "smtp.example.com",
                "smtp_port": "587",
                "smtp_username": "sender@example.com",
            },
        )
        result = await gateway.validate_channel(channel)
        assert result is False
