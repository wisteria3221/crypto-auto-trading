"""Slack通知ゲートウェイのテスト (タスク 22.2).

SlackNotificationGateway の正常系・異常系をモックを使用してテストする。
"""
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.adapters.gateways.slack_notification import SlackNotificationGateway
from src.domain.entities.notification import (
    ChannelType,
    NotificationChannel,
)


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def slack_channel() -> NotificationChannel:
    """テスト用 Slack チャネル."""
    return NotificationChannel(
        channel_type=ChannelType.SLACK,
        endpoint="https://hooks.slack.com/services/T000/B000/xxxx",
        is_active=True,
        config={"username": "crypto-bot", "icon_emoji": ":robot_face:"},
    )


@pytest.fixture
def gateway() -> SlackNotificationGateway:
    """SlackNotificationGateway インスタンス."""
    return SlackNotificationGateway()


# ---------------------------------------------------------------------------
# send テスト
# ---------------------------------------------------------------------------


class TestSlackNotificationGatewaySend:
    @pytest.mark.asyncio
    async def test_send_success(self, gateway, slack_channel):
        """正常送信 - HTTP 200 で True を返す."""
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.post = MagicMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("aiohttp.ClientSession", return_value=mock_session):
            result = await gateway.send(
                channel=slack_channel,
                message="テストメッセージ",
                details={"key": "value"},
            )
        assert result is True

    @pytest.mark.asyncio
    async def test_send_failure_non_200(self, gateway, slack_channel):
        """HTTP 400 で False を返す."""
        mock_response = MagicMock()
        mock_response.status = 400
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.post = MagicMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("aiohttp.ClientSession", return_value=mock_session):
            result = await gateway.send(
                channel=slack_channel,
                message="テストメッセージ",
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_network_error_returns_false(self, gateway, slack_channel):
        """ネットワークエラー時に False を返す."""
        mock_session = MagicMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session.post.side_effect = Exception("Connection error")

        with patch("aiohttp.ClientSession", return_value=mock_session):
            result = await gateway.send(
                channel=slack_channel,
                message="テストメッセージ",
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_builds_correct_payload(self, gateway, slack_channel):
        """ペイロードが正しく構築されることを確認する."""
        captured_kwargs: dict[str, Any] = {}

        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        def capture_post(url, **kwargs):
            captured_kwargs.update(kwargs)
            return mock_response

        mock_session = MagicMock()
        mock_session.post = MagicMock(side_effect=capture_post)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("aiohttp.ClientSession", return_value=mock_session):
            await gateway.send(
                channel=slack_channel,
                message="BTC 購入",
                details={"price": "5000000"},
            )

        assert "json" in captured_kwargs
        payload = captured_kwargs["json"]
        assert "text" in payload
        assert "BTC 購入" in payload["text"]

    @pytest.mark.asyncio
    async def test_send_with_no_details(self, gateway, slack_channel):
        """details なしで送信できる."""
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.post = MagicMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("aiohttp.ClientSession", return_value=mock_session):
            result = await gateway.send(
                channel=slack_channel,
                message="シンプルメッセージ",
            )
        assert result is True


# ---------------------------------------------------------------------------
# validate_channel テスト
# ---------------------------------------------------------------------------


class TestSlackNotificationGatewayValidateChannel:
    @pytest.mark.asyncio
    async def test_validate_slack_channel_returns_true(self, gateway, slack_channel):
        """SLACK チャネルは valid として True を返す."""
        result = await gateway.validate_channel(slack_channel)
        assert result is True

    @pytest.mark.asyncio
    async def test_validate_non_slack_channel_returns_false(self, gateway):
        """SLACK 以外のチャネルは False を返す."""
        line_channel = NotificationChannel(
            channel_type=ChannelType.LINE,
            endpoint="https://notify-api.line.me",
            is_active=True,
        )
        result = await gateway.validate_channel(line_channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_empty_endpoint_returns_false(self, gateway):
        """エンドポイントが空の場合は False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.SLACK,
            endpoint="",
            is_active=True,
        )
        result = await gateway.validate_channel(channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_inactive_channel_returns_false(self, gateway):
        """非アクティブなチャネルは False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.SLACK,
            endpoint="https://hooks.slack.com/services/T000/B000/xxxx",
            is_active=False,
        )
        result = await gateway.validate_channel(channel)
        assert result is False
