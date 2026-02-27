"""LINE通知ゲートウェイのテスト (タスク 27.1).

LineNotificationGateway の正常系・異常系をモックを使用してテストする。
"""
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.adapters.gateways.line_notification import LineNotificationGateway
from src.domain.entities.notification import (
    ChannelType,
    NotificationChannel,
)


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def line_channel() -> NotificationChannel:
    """テスト用 LINE チャネル."""
    return NotificationChannel(
        channel_type=ChannelType.LINE,
        endpoint="https://notify-api.line.me/api/notify",
        is_active=True,
        config={"token": "test-line-notify-token"},
    )


@pytest.fixture
def gateway() -> LineNotificationGateway:
    """LineNotificationGateway インスタンス."""
    return LineNotificationGateway()


# ---------------------------------------------------------------------------
# send テスト
# ---------------------------------------------------------------------------


class TestLineNotificationGatewaySend:
    @pytest.mark.asyncio
    async def test_send_success(self, gateway, line_channel):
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
                channel=line_channel,
                message="テストメッセージ",
                details={"key": "value"},
            )
        assert result is True

    @pytest.mark.asyncio
    async def test_send_failure_non_200(self, gateway, line_channel):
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
                channel=line_channel,
                message="テストメッセージ",
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_network_error_returns_false(self, gateway, line_channel):
        """ネットワークエラー時に False を返す."""
        mock_session = MagicMock()
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)
        mock_session.post.side_effect = Exception("Connection error")

        with patch("aiohttp.ClientSession", return_value=mock_session):
            result = await gateway.send(
                channel=line_channel,
                message="テストメッセージ",
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_uses_bearer_token_from_config(self, gateway, line_channel):
        """LINE Notify トークンを Authorization ヘッダーとして送信する."""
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
                channel=line_channel,
                message="BTC 購入",
            )

        assert "headers" in captured_kwargs
        headers = captured_kwargs["headers"]
        assert "Authorization" in headers
        assert headers["Authorization"] == "Bearer test-line-notify-token"

    @pytest.mark.asyncio
    async def test_send_includes_message_in_form_data(self, gateway, line_channel):
        """メッセージが form data の message フィールドとして送信される."""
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
                channel=line_channel,
                message="BTC 購入",
                details={"price": "5000000"},
            )

        assert "data" in captured_kwargs
        data = captured_kwargs["data"]
        assert "message" in data
        assert "BTC 購入" in data["message"]

    @pytest.mark.asyncio
    async def test_send_appends_details_to_message(self, gateway, line_channel):
        """details が設定された場合、メッセージに付加される."""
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
                channel=line_channel,
                message="注文約定",
                details={"order_id": "ord-001", "price": "100"},
            )

        data = captured_kwargs["data"]
        message_text = data["message"]
        assert "order_id" in message_text
        assert "ord-001" in message_text

    @pytest.mark.asyncio
    async def test_send_with_no_details(self, gateway, line_channel):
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
                channel=line_channel,
                message="シンプルメッセージ",
            )
        assert result is True

    @pytest.mark.asyncio
    async def test_send_missing_token_returns_false(self, gateway):
        """トークンが設定されていない場合は False を返す."""
        channel_without_token = NotificationChannel(
            channel_type=ChannelType.LINE,
            endpoint="https://notify-api.line.me/api/notify",
            is_active=True,
            config={},  # no token
        )
        result = await gateway.send(
            channel=channel_without_token,
            message="テスト",
        )
        assert result is False


# ---------------------------------------------------------------------------
# validate_channel テスト
# ---------------------------------------------------------------------------


class TestLineNotificationGatewayValidateChannel:
    @pytest.mark.asyncio
    async def test_validate_line_channel_returns_true(self, gateway, line_channel):
        """LINE チャネルは valid として True を返す."""
        result = await gateway.validate_channel(line_channel)
        assert result is True

    @pytest.mark.asyncio
    async def test_validate_non_line_channel_returns_false(self, gateway):
        """LINE 以外のチャネルは False を返す."""
        slack_channel = NotificationChannel(
            channel_type=ChannelType.SLACK,
            endpoint="https://hooks.slack.com/services/xxx",
            is_active=True,
        )
        result = await gateway.validate_channel(slack_channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_empty_endpoint_returns_false(self, gateway):
        """エンドポイントが空の場合は False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.LINE,
            endpoint="",
            is_active=True,
            config={"token": "test-token"},
        )
        result = await gateway.validate_channel(channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_inactive_channel_returns_false(self, gateway):
        """非アクティブなチャネルは False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.LINE,
            endpoint="https://notify-api.line.me/api/notify",
            is_active=False,
            config={"token": "test-token"},
        )
        result = await gateway.validate_channel(channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_missing_token_returns_false(self, gateway):
        """トークンが未設定の場合は False を返す."""
        channel = NotificationChannel(
            channel_type=ChannelType.LINE,
            endpoint="https://notify-api.line.me/api/notify",
            is_active=True,
            config={},  # no token
        )
        result = await gateway.validate_channel(channel)
        assert result is False
