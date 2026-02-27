"""通知エンティティのテスト (タスク 22.1).

NotificationConfig、NotificationChannel、NotificationRule、Notification
エンティティの定義とビジネスロジックをテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal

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


# ---------------------------------------------------------------------------
# ChannelType テスト
# ---------------------------------------------------------------------------


class TestChannelType:
    def test_channel_type_slack(self):
        assert ChannelType.SLACK.value == "slack"

    def test_channel_type_line(self):
        assert ChannelType.LINE.value == "line"

    def test_channel_type_email(self):
        assert ChannelType.EMAIL.value == "email"


# ---------------------------------------------------------------------------
# NotificationEventType テスト
# ---------------------------------------------------------------------------


class TestNotificationEventType:
    def test_trade_executed(self):
        assert NotificationEventType.TRADE_EXECUTED.value == "trade_executed"

    def test_risk_halt(self):
        assert NotificationEventType.RISK_HALT.value == "risk_halt"

    def test_system_error(self):
        assert NotificationEventType.SYSTEM_ERROR.value == "system_error"

    def test_pnl_threshold(self):
        assert NotificationEventType.PNL_THRESHOLD.value == "pnl_threshold"

    def test_connection_lost(self):
        assert NotificationEventType.CONNECTION_LOST.value == "connection_lost"


# ---------------------------------------------------------------------------
# NotificationChannel テスト
# ---------------------------------------------------------------------------


class TestNotificationChannel:
    def test_create_slack_channel(self):
        channel = NotificationChannel(
            channel_type=ChannelType.SLACK,
            endpoint="https://hooks.slack.com/services/xxx/yyy/zzz",
            is_active=True,
            config={"username": "bot"},
        )
        assert channel.channel_type == ChannelType.SLACK
        assert channel.endpoint == "https://hooks.slack.com/services/xxx/yyy/zzz"
        assert channel.is_active is True
        assert channel.config["username"] == "bot"

    def test_create_inactive_channel(self):
        channel = NotificationChannel(
            channel_type=ChannelType.EMAIL,
            endpoint="user@example.com",
            is_active=False,
            config={},
        )
        assert channel.is_active is False

    def test_channel_default_config_is_empty_dict(self):
        channel = NotificationChannel(
            channel_type=ChannelType.LINE,
            endpoint="https://notify-api.line.me/api/notify",
            is_active=True,
        )
        assert channel.config == {}


# ---------------------------------------------------------------------------
# NotificationRule テスト
# ---------------------------------------------------------------------------


class TestNotificationRule:
    def test_create_rule(self):
        rule = NotificationRule(
            event_type=NotificationEventType.TRADE_EXECUTED,
            channels=[ChannelType.SLACK],
            is_active=True,
            threshold=None,
        )
        assert rule.event_type == NotificationEventType.TRADE_EXECUTED
        assert ChannelType.SLACK in rule.channels
        assert rule.is_active is True
        assert rule.threshold is None

    def test_pnl_threshold_rule(self):
        rule = NotificationRule(
            event_type=NotificationEventType.PNL_THRESHOLD,
            channels=[ChannelType.SLACK, ChannelType.LINE],
            is_active=True,
            threshold=Decimal("10000"),
        )
        assert rule.threshold == Decimal("10000")
        assert len(rule.channels) == 2

    def test_inactive_rule(self):
        rule = NotificationRule(
            event_type=NotificationEventType.RISK_HALT,
            channels=[ChannelType.SLACK],
            is_active=False,
        )
        assert rule.is_active is False


# ---------------------------------------------------------------------------
# NotificationConfig テスト
# ---------------------------------------------------------------------------


class TestNotificationConfig:
    @pytest.fixture
    def slack_channel(self) -> NotificationChannel:
        return NotificationChannel(
            channel_type=ChannelType.SLACK,
            endpoint="https://hooks.slack.com/services/xxx",
            is_active=True,
        )

    @pytest.fixture
    def inactive_channel(self) -> NotificationChannel:
        return NotificationChannel(
            channel_type=ChannelType.LINE,
            endpoint="https://notify-api.line.me",
            is_active=False,
        )

    @pytest.fixture
    def trade_rule(self) -> NotificationRule:
        return NotificationRule(
            event_type=NotificationEventType.TRADE_EXECUTED,
            channels=[ChannelType.SLACK],
            is_active=True,
        )

    @pytest.fixture
    def risk_rule(self) -> NotificationRule:
        return NotificationRule(
            event_type=NotificationEventType.RISK_HALT,
            channels=[ChannelType.SLACK, ChannelType.LINE],
            is_active=True,
        )

    @pytest.fixture
    def inactive_rule(self) -> NotificationRule:
        return NotificationRule(
            event_type=NotificationEventType.SYSTEM_ERROR,
            channels=[ChannelType.SLACK],
            is_active=False,
        )

    def test_get_channels_for_event_returns_active_channels(
        self, slack_channel, inactive_channel, trade_rule
    ):
        config = NotificationConfig(
            channels=[slack_channel, inactive_channel],
            rules=[trade_rule],
        )
        channels = config.get_channels_for_event(NotificationEventType.TRADE_EXECUTED)
        # SLACK チャネルはアクティブなので返される
        assert ChannelType.SLACK in [c.channel_type for c in channels]
        # LINE チャネルは非アクティブなので除外される
        assert ChannelType.LINE not in [c.channel_type for c in channels]

    def test_get_channels_for_event_with_no_matching_rule(
        self, slack_channel, trade_rule
    ):
        config = NotificationConfig(
            channels=[slack_channel],
            rules=[trade_rule],
        )
        # RISK_HALT ルールが存在しない場合は空リストを返す
        channels = config.get_channels_for_event(NotificationEventType.RISK_HALT)
        assert channels == []

    def test_get_channels_for_event_with_inactive_rule(
        self, slack_channel, inactive_rule
    ):
        config = NotificationConfig(
            channels=[slack_channel],
            rules=[inactive_rule],
        )
        # 非アクティブルールは適用されない
        channels = config.get_channels_for_event(NotificationEventType.SYSTEM_ERROR)
        assert channels == []

    def test_get_channels_for_event_filters_inactive_channels(
        self, slack_channel, inactive_channel, risk_rule
    ):
        config = NotificationConfig(
            channels=[slack_channel, inactive_channel],
            rules=[risk_rule],
        )
        channels = config.get_channels_for_event(NotificationEventType.RISK_HALT)
        # RISK_HALT ルールは SLACK と LINE の両方を指定しているが、
        # LINE チャネルは非アクティブなので SLACK のみ返される
        channel_types = [c.channel_type for c in channels]
        assert ChannelType.SLACK in channel_types
        assert ChannelType.LINE not in channel_types

    def test_get_channels_for_event_multiple_rules_same_event(
        self, slack_channel
    ):
        rule1 = NotificationRule(
            event_type=NotificationEventType.TRADE_EXECUTED,
            channels=[ChannelType.SLACK],
            is_active=True,
        )
        rule2 = NotificationRule(
            event_type=NotificationEventType.TRADE_EXECUTED,
            channels=[ChannelType.SLACK],
            is_active=True,
        )
        config = NotificationConfig(
            channels=[slack_channel],
            rules=[rule1, rule2],
        )
        channels = config.get_channels_for_event(NotificationEventType.TRADE_EXECUTED)
        # 重複なしで返される
        assert len(channels) == 1


# ---------------------------------------------------------------------------
# Notification テスト
# ---------------------------------------------------------------------------


class TestNotification:
    def test_create_notification(self):
        notif = Notification(
            notification_id="notif-1",
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="BTC/JPY を 5,000,000 円で購入しました",
            details={"order_id": "order-123", "price": "5000000"},
            severity=Severity.WARNING,
            sent_at=None,
            channels_sent=[],
            is_sent=False,
        )
        assert notif.notification_id == "notif-1"
        assert notif.event_type == NotificationEventType.TRADE_EXECUTED
        assert notif.is_sent is False
        assert notif.channels_sent == []

    def test_mark_as_sent(self):
        notif = Notification(
            notification_id="notif-2",
            event_type=NotificationEventType.RISK_HALT,
            message="リスク上限に達しました",
            details={},
            severity=Severity.CRITICAL,
            sent_at=None,
            channels_sent=[],
            is_sent=False,
        )
        now = datetime.now(timezone.utc)
        notif.mark_as_sent(sent_at=now, channels=[ChannelType.SLACK])
        assert notif.is_sent is True
        assert notif.sent_at == now
        assert ChannelType.SLACK in notif.channels_sent

    def test_notification_with_multiple_channels(self):
        now = datetime.now(timezone.utc)
        notif = Notification(
            notification_id="notif-3",
            event_type=NotificationEventType.SYSTEM_ERROR,
            message="システムエラーが発生しました",
            details={"error": "Connection refused"},
            severity=Severity.CRITICAL,
            sent_at=now,
            channels_sent=[ChannelType.SLACK, ChannelType.LINE],
            is_sent=True,
        )
        assert notif.is_sent is True
        assert len(notif.channels_sent) == 2
