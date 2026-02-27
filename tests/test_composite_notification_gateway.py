"""複合通知ゲートウェイのテスト (タスク 22.3).

CompositeNotificationGateway のチャネルタイプに応じた委譲をテストする。
"""
from typing import Any, Optional
from unittest.mock import AsyncMock

import pytest

from src.adapters.gateways.composite_notification import CompositeNotificationGateway
from src.domain.entities.notification import (
    ChannelType,
    NotificationChannel,
)
from src.use_cases.interfaces.notification_gateway import NotificationGateway


# ---------------------------------------------------------------------------
# モックゲートウェイ
# ---------------------------------------------------------------------------


class MockGateway(NotificationGateway):
    """テスト用モックゲートウェイ."""

    def __init__(self, send_result: bool = True):
        self._send_result = send_result
        self.send_calls: list[tuple] = []
        self.validate_calls: list[NotificationChannel] = []

    async def send(
        self,
        channel: NotificationChannel,
        message: str,
        details: Optional[dict[str, Any]] = None,
    ) -> bool:
        self.send_calls.append((channel, message, details))
        return self._send_result

    async def validate_channel(self, channel: NotificationChannel) -> bool:
        self.validate_calls.append(channel)
        return True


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
    )


@pytest.fixture
def email_channel() -> NotificationChannel:
    return NotificationChannel(
        channel_type=ChannelType.EMAIL,
        endpoint="user@example.com",
        is_active=True,
    )


@pytest.fixture
def mock_slack_gateway() -> MockGateway:
    return MockGateway(send_result=True)


@pytest.fixture
def mock_line_gateway() -> MockGateway:
    return MockGateway(send_result=True)


@pytest.fixture
def composite(mock_slack_gateway, mock_line_gateway) -> CompositeNotificationGateway:
    return CompositeNotificationGateway(
        gateways={
            ChannelType.SLACK: mock_slack_gateway,
            ChannelType.LINE: mock_line_gateway,
        }
    )


# ---------------------------------------------------------------------------
# send テスト
# ---------------------------------------------------------------------------


class TestCompositeNotificationGatewaySend:
    @pytest.mark.asyncio
    async def test_send_slack_delegates_to_slack_gateway(
        self, composite, mock_slack_gateway, slack_channel
    ):
        """Slack チャネルへの送信は Slack ゲートウェイに委譲される."""
        result = await composite.send(
            channel=slack_channel,
            message="Slack テスト",
            details={"key": "value"},
        )
        assert result is True
        assert len(mock_slack_gateway.send_calls) == 1
        assert mock_slack_gateway.send_calls[0][0] == slack_channel

    @pytest.mark.asyncio
    async def test_send_line_delegates_to_line_gateway(
        self, composite, mock_line_gateway, line_channel
    ):
        """LINE チャネルへの送信は LINE ゲートウェイに委譲される."""
        result = await composite.send(
            channel=line_channel,
            message="LINE テスト",
        )
        assert result is True
        assert len(mock_line_gateway.send_calls) == 1

    @pytest.mark.asyncio
    async def test_send_unknown_channel_returns_false(
        self, composite, email_channel
    ):
        """登録されていないチャネルタイプは False を返す."""
        result = await composite.send(
            channel=email_channel,
            message="Email テスト",
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_failure_propagated(
        self, mock_line_gateway, slack_channel
    ):
        """下位ゲートウェイが False を返した場合 False を返す."""
        failing_gateway = MockGateway(send_result=False)
        composite = CompositeNotificationGateway(
            gateways={ChannelType.SLACK: failing_gateway}
        )
        result = await composite.send(
            channel=slack_channel,
            message="テスト",
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_exception_in_gateway_returns_false(
        self, slack_channel
    ):
        """下位ゲートウェイが例外を発生させた場合 False を返す."""

        class ExceptionGateway(NotificationGateway):
            async def send(self, channel, message, details=None):
                raise RuntimeError("送信エラー")

            async def validate_channel(self, channel):
                return True

        composite = CompositeNotificationGateway(
            gateways={ChannelType.SLACK: ExceptionGateway()}
        )
        result = await composite.send(
            channel=slack_channel,
            message="テスト",
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_send_message_passed_to_delegate(
        self, composite, mock_slack_gateway, slack_channel
    ):
        """メッセージが正しく委譲されることを確認する."""
        await composite.send(
            channel=slack_channel,
            message="重要な通知",
            details={"order_id": "ord-001"},
        )
        _, message, details = mock_slack_gateway.send_calls[0]
        assert message == "重要な通知"
        assert details == {"order_id": "ord-001"}


# ---------------------------------------------------------------------------
# validate_channel テスト
# ---------------------------------------------------------------------------


class TestCompositeNotificationGatewayValidateChannel:
    @pytest.mark.asyncio
    async def test_validate_delegates_to_appropriate_gateway(
        self, composite, mock_slack_gateway, slack_channel
    ):
        """validate_channel は適切なゲートウェイに委譲する."""
        result = await composite.validate_channel(slack_channel)
        assert result is True
        assert len(mock_slack_gateway.validate_calls) == 1

    @pytest.mark.asyncio
    async def test_validate_unknown_channel_returns_false(
        self, composite, email_channel
    ):
        """未登録チャネルは False を返す."""
        result = await composite.validate_channel(email_channel)
        assert result is False

    @pytest.mark.asyncio
    async def test_validate_line_channel(
        self, composite, mock_line_gateway, line_channel
    ):
        """LINE チャネルは LINE ゲートウェイに委譲する."""
        result = await composite.validate_channel(line_channel)
        assert result is True
        assert len(mock_line_gateway.validate_calls) == 1


# ---------------------------------------------------------------------------
# ゲートウェイ登録テスト
# ---------------------------------------------------------------------------


class TestCompositeNotificationGatewayRegistration:
    def test_register_gateway(self):
        """ゲートウェイを動的に登録できる."""
        composite = CompositeNotificationGateway(gateways={})
        new_gateway = MockGateway()
        composite.register(ChannelType.SLACK, new_gateway)
        assert ChannelType.SLACK in composite._gateways

    def test_overwrite_gateway(self):
        """既存のゲートウェイを上書き登録できる."""
        original = MockGateway()
        replacement = MockGateway()
        composite = CompositeNotificationGateway(
            gateways={ChannelType.SLACK: original}
        )
        composite.register(ChannelType.SLACK, replacement)
        assert composite._gateways[ChannelType.SLACK] is replacement

    def test_empty_composite(self):
        """ゲートウェイなしでインスタンスを生成できる."""
        composite = CompositeNotificationGateway(gateways={})
        assert composite._gateways == {}
