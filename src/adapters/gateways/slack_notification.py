"""Slack通知ゲートウェイ実装 (タスク 22.2).

Slack Incoming Webhook API を使用して通知を送信する。
aiohttp で非同期 HTTP リクエストを行う。
"""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

import aiohttp

from src.domain.entities.notification import ChannelType, NotificationChannel
from src.use_cases.interfaces.notification_gateway import NotificationGateway

logger = logging.getLogger(__name__)


class SlackNotificationGateway(NotificationGateway):
    """Slack Incoming Webhook を用いた通知ゲートウェイ実装。

    NotificationGateway インターフェースを実装し、
    Slack Incoming Webhook API へ非同期で POST リクエストを送信する。
    """

    async def send(
        self,
        channel: NotificationChannel,
        message: str,
        details: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Slack Webhook URL へ通知を送信する。

        Args:
            channel: 送信先チャネル情報 (endpoint に Webhook URL を含む)
            message: 通知メッセージ本文
            details: 追加詳細情報 (任意)

        Returns:
            送信成功時 True、失敗時 False
        """
        payload: dict[str, Any] = {"text": message}

        # 詳細情報を attachments として追加する
        if details:
            detail_text = "\n".join(f"• {k}: {v}" for k, v in details.items())
            payload["attachments"] = [{"text": detail_text, "color": "#36a64f"}]

        # チャネル設定からユーザー名・アイコンを取得する
        if "username" in channel.config:
            payload["username"] = channel.config["username"]
        if "icon_emoji" in channel.config:
            payload["icon_emoji"] = channel.config["icon_emoji"]

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(channel.endpoint, json=payload) as response:
                    if response.status == 200:
                        logger.info(
                            f"Slack通知を送信しました: endpoint={channel.endpoint[:40]}..."
                        )
                        return True
                    else:
                        logger.warning(
                            f"Slack通知の送信に失敗しました: "
                            f"status={response.status}, endpoint={channel.endpoint[:40]}..."
                        )
                        return False
        except Exception as exc:
            logger.error(
                f"Slack通知の送信中にエラーが発生しました: {exc}",
                exc_info=True,
            )
            return False

    async def validate_channel(self, channel: NotificationChannel) -> bool:
        """チャネルが Slack Webhook として有効かどうかを検証する。

        Args:
            channel: 検証対象のチャネル

        Returns:
            有効な場合 True、無効な場合 False
        """
        if channel.channel_type != ChannelType.SLACK:
            return False
        if not channel.endpoint:
            return False
        if not channel.is_active:
            return False
        return True
