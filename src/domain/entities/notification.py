"""通知エンティティ: NotificationConfig、NotificationChannel、NotificationRule、Notification。

タスク 22.1 に対応する。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from src.domain.value_objects.risk_types import Severity


class ChannelType(Enum):
    """通知チャネルの種別。"""

    SLACK = "slack"
    LINE = "line"
    EMAIL = "email"


class NotificationEventType(Enum):
    """通知イベントの種別。"""

    TRADE_EXECUTED = "trade_executed"
    RISK_HALT = "risk_halt"
    SYSTEM_ERROR = "system_error"
    PNL_THRESHOLD = "pnl_threshold"
    CONNECTION_LOST = "connection_lost"


@dataclass
class NotificationChannel:
    """通知チャネル値オブジェクト。

    Attributes:
        channel_type: チャネル種別 (SLACK / LINE / EMAIL)
        endpoint: WebhookURL またはメールアドレス
        is_active: チャネルが有効かどうか
        config: チャネル固有の追加設定
    """

    channel_type: ChannelType
    endpoint: str
    is_active: bool
    config: dict[str, str] = field(default_factory=dict)


@dataclass
class NotificationRule:
    """通知ルール値オブジェクト。

    イベント種別に対応する送信チャネルを定義する。

    Attributes:
        event_type: 対象イベント種別
        channels: 送信対象チャネルの種別リスト
        is_active: ルールが有効かどうか
        threshold: PNL_THRESHOLD イベントの場合の閾値
    """

    event_type: NotificationEventType
    channels: list[ChannelType] = field(default_factory=list)
    is_active: bool = True
    threshold: Optional[Decimal] = None


@dataclass
class NotificationConfig:
    """通知設定エンティティ。

    通知チャネルとルールを管理し、イベントに対応するチャネルを返す。

    Attributes:
        channels: 設定済みのチャネル一覧
        rules: 通知ルール一覧
    """

    channels: list[NotificationChannel] = field(default_factory=list)
    rules: list[NotificationRule] = field(default_factory=list)

    def get_channels_for_event(
        self, event_type: NotificationEventType
    ) -> list[NotificationChannel]:
        """指定したイベント種別に対して通知を送るべきチャネルを返す。

        アクティブなルールのうち event_type が一致するものを検索し、
        そのチャネル種別に対応するアクティブなチャネルを返す。
        重複するチャネルは除外する。

        Args:
            event_type: 通知対象のイベント種別

        Returns:
            送信対象のアクティブなチャネルのリスト
        """
        # イベントに対応するアクティブルールを取得する
        applicable_channel_types: set[ChannelType] = set()
        for rule in self.rules:
            if rule.event_type == event_type and rule.is_active:
                applicable_channel_types.update(rule.channels)

        if not applicable_channel_types:
            return []

        # チャネル種別に対応するアクティブなチャネルを返す (重複なし)
        seen: set[ChannelType] = set()
        result: list[NotificationChannel] = []
        for channel in self.channels:
            if (
                channel.channel_type in applicable_channel_types
                and channel.is_active
                and channel.channel_type not in seen
            ):
                seen.add(channel.channel_type)
                result.append(channel)
        return result


@dataclass
class Notification:
    """通知エンティティ。

    通知の送信状態と履歴を管理する。

    Attributes:
        notification_id: 通知ID
        event_type: イベント種別
        message: 通知メッセージ
        details: 詳細情報
        severity: 重要度
        sent_at: 送信日時 (未送信の場合は None)
        channels_sent: 送信済みチャネルのリスト
        is_sent: 送信済みかどうか
    """

    notification_id: str
    event_type: NotificationEventType
    message: str
    details: dict[str, Any]
    severity: Severity
    sent_at: Optional[datetime]
    channels_sent: list[ChannelType]
    is_sent: bool

    def mark_as_sent(
        self, sent_at: datetime, channels: list[ChannelType]
    ) -> None:
        """通知を送信済みとしてマークする。

        Args:
            sent_at: 送信日時
            channels: 送信先チャネルのリスト
        """
        self.is_sent = True
        self.sent_at = sent_at
        self.channels_sent = list(channels)
