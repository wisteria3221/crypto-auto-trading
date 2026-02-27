"""
PostgreSQL 通知履歴 Repository 実装 (タスク 22.4).

notifications テーブルへの通知の保存・取得を
asyncpg コネクションプール経由で行う。
"""
from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Optional

from src.domain.entities.notification import (
    ChannelType,
    Notification,
    NotificationEventType,
)
from src.domain.value_objects.risk_types import Severity
from src.use_cases.interfaces.repositories import NotificationRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgNotificationRepository(NotificationRepository):
    """asyncpg ベースの NotificationRepository 実装。

    notifications テーブルに対して INSERT / SELECT 操作を行う。
    channels_sent と details は JSON カラムに直列化して保存する。
    """

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------

    async def save(self, notification: Notification) -> None:
        """通知を notifications テーブルに保存する。

        既存の notification_id が存在する場合は UPSERT して上書きする。

        Args:
            notification: 保存する Notification エンティティ
        """
        channels_sent_json = json.dumps(
            [ct.value for ct in notification.channels_sent]
        )
        details_json = json.dumps(notification.details, default=str)

        sql = (
            "INSERT INTO notifications "
            "(notification_id, event_type, message, details, severity, "
            "channels_sent, is_sent, sent_at) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8) "
            "ON CONFLICT (notification_id) DO UPDATE SET "
            "event_type = EXCLUDED.event_type, "
            "message = EXCLUDED.message, "
            "details = EXCLUDED.details, "
            "severity = EXCLUDED.severity, "
            "channels_sent = EXCLUDED.channels_sent, "
            "is_sent = EXCLUDED.is_sent, "
            "sent_at = EXCLUDED.sent_at"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                notification.notification_id,
                notification.event_type.value,
                notification.message,
                details_json,
                notification.severity.value,
                channels_sent_json,
                notification.is_sent,
                notification.sent_at,
            )
        logger.debug(
            f"通知を保存しました: notification_id={notification.notification_id}"
        )

    # ------------------------------------------------------------------
    # get_recent
    # ------------------------------------------------------------------

    async def get_recent(self, limit: int) -> list[Notification]:
        """最近の通知を取得する。

        sent_at の降順で最大 limit 件取得する。

        Args:
            limit: 取得件数の上限

        Returns:
            Notification エンティティのリスト
        """
        sql = (
            "SELECT notification_id, event_type, message, details, severity, "
            "channels_sent, is_sent, sent_at "
            "FROM notifications "
            "ORDER BY sent_at DESC NULLS LAST "
            "LIMIT $1"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, limit)

        return [self._row_to_notification(row) for row in rows]

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_notification(row: Any) -> Notification:
        """DB 行を Notification エンティティに変換する。"""
        channels_sent_raw: list[str] = json.loads(row["channels_sent"])
        channels_sent = [ChannelType(ct) for ct in channels_sent_raw]

        details_raw = row["details"]
        if isinstance(details_raw, str):
            details: dict[str, Any] = json.loads(details_raw)
        else:
            details = dict(details_raw) if details_raw else {}

        return Notification(
            notification_id=str(row["notification_id"]),
            event_type=NotificationEventType(row["event_type"]),
            message=row["message"],
            details=details,
            severity=Severity(row["severity"]),
            sent_at=row["sent_at"],
            channels_sent=channels_sent,
            is_sent=row["is_sent"],
        )
