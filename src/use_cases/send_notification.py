"""SendNotificationUseCase - 通知送信ユースケース (タスク 22.5).

このユースケースは以下の責務を持つ:
- 通知設定に従って適切なチャネルへ通知を送信する (notify)
- 接続断検知時に CONNECTION_LOST 通知を送信する (notify_connection_lost)

設計書 4.7 SendNotificationUseCase に準拠する。

処理フロー (notify):
1. ConfigRepository から通知設定を取得する
2. event_type に対応するチャネルを特定する
3. 有効なチャネルごとに NotificationGateway.send() で送信する
4. 送信結果を NotificationRepository に記録する
5. 送信失敗時: ログ記録
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.domain.entities.notification import (
    ChannelType,
    Notification,
    NotificationChannel,
    NotificationEventType,
)
from src.domain.value_objects.risk_types import Severity
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import ConfigRepository, NotificationRepository

logger = logging.getLogger(__name__)


class SendNotificationUseCase:
    """通知送信ユースケース。

    通知設定 (NotificationConfig) に従って、イベント種別に対応する
    チャネルへ通知を送信し、履歴をリポジトリに記録する。
    """

    def __init__(
        self,
        notification_gateway: NotificationGateway,
        notification_repository: NotificationRepository,
        config_repository: ConfigRepository,
    ) -> None:
        """ユースケースを初期化する。

        Args:
            notification_gateway: 通知送信ゲートウェイ
            notification_repository: 通知履歴永続化リポジトリ
            config_repository: 通知設定参照リポジトリ
        """
        self._gateway = notification_gateway
        self._notification_repo = notification_repository
        self._config_repo = config_repository

    # ------------------------------------------------------------------
    # notify
    # ------------------------------------------------------------------

    async def notify(
        self,
        event_type: NotificationEventType,
        message: str,
        details: Optional[dict[str, Any]] = None,
        severity: Severity = Severity.WARNING,
    ) -> None:
        """イベントに対応するチャネルへ通知を送信する。

        処理フロー:
        1. ConfigRepository から通知設定を取得する
        2. event_type に対応するアクティブチャネルを特定する
        3. 各チャネルへ NotificationGateway.send() で送信する
        4. 送信結果を NotificationRepository に記録する

        Args:
            event_type: 通知対象のイベント種別
            message: 通知メッセージ本文
            details: 追加詳細情報 (任意)
            severity: 重要度 (デフォルト: WARNING)
        """
        # 通知エンティティを生成する
        notification = Notification(
            notification_id=str(uuid.uuid4()),
            event_type=event_type,
            message=message,
            details=details or {},
            severity=severity,
            sent_at=None,
            channels_sent=[],
            is_sent=False,
        )

        # 通知設定を取得する
        channels_to_send: list[NotificationChannel] = []
        try:
            trading_config = await self._config_repo.get_trading_config()
            notification_config = trading_config.notification_settings
            if notification_config is not None:
                channels_to_send = notification_config.get_channels_for_event(event_type)
        except Exception as exc:
            logger.error(
                f"通知設定の取得に失敗しました: {exc}",
                exc_info=True,
            )
            # 設定取得失敗時は送信をスキップするが履歴は保存しない
            return

        # 各チャネルへ送信する
        successful_channels: list[ChannelType] = []
        for channel in channels_to_send:
            try:
                success = await self._gateway.send(
                    channel=channel,
                    message=message,
                    details=details,
                )
                if success:
                    successful_channels.append(channel.channel_type)
                    logger.info(
                        f"通知を送信しました: event_type={event_type.value},"
                        f" channel={channel.channel_type.value}"
                    )
                else:
                    logger.warning(
                        f"通知の送信に失敗しました: event_type={event_type.value},"
                        f" channel={channel.channel_type.value}"
                    )
            except Exception as exc:
                logger.error(
                    f"通知送信中にエラーが発生しました:"
                    f" channel={channel.channel_type.value}, error={exc}",
                    exc_info=True,
                )

        # 送信結果を記録する
        sent_at = datetime.now(timezone.utc)
        notification.mark_as_sent(
            sent_at=sent_at,
            channels=successful_channels,
        )
        # 送信できたチャネルがない場合も履歴は保存する
        if not successful_channels:
            notification.is_sent = False
            notification.sent_at = sent_at

        await self._notification_repo.save(notification)

    # ------------------------------------------------------------------
    # notify_connection_lost
    # ------------------------------------------------------------------

    async def notify_connection_lost(self, exchange_id: str) -> None:
        """取引所との接続断を通知する。

        CONNECTION_LOST イベントとして 60 秒以内に通知を送信する。

        Args:
            exchange_id: 接続が切れた取引所のID
        """
        message = (
            f"[接続断] 取引所 '{exchange_id}' との接続が失われました。"
            "自動再接続を試みています。"
        )
        await self.notify(
            event_type=NotificationEventType.CONNECTION_LOST,
            message=message,
            details={"exchange_id": exchange_id},
            severity=Severity.CRITICAL,
        )
