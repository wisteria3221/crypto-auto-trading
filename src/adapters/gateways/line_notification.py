"""LINE通知ゲートウェイ実装 (タスク 27.1).

LINE Notify API を使用して通知を送信する。
aiohttp で非同期 HTTP リクエストを行う。
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import aiohttp

from src.domain.entities.notification import ChannelType, NotificationChannel
from src.use_cases.interfaces.notification_gateway import NotificationGateway

logger = logging.getLogger(__name__)

# LINE Notify API endpoint
LINE_NOTIFY_API_URL = "https://notify-api.line.me/api/notify"


class LineNotificationGateway(NotificationGateway):
    """LINE Notify API を用いた通知ゲートウェイ実装。

    NotificationGateway インターフェースを実装し、
    LINE Notify API へ非同期で POST リクエストを送信する。
    チャネルの config['token'] に LINE Notify アクセストークンが必要。
    """

    async def send(
        self,
        channel: NotificationChannel,
        message: str,
        details: Optional[dict[str, Any]] = None,
    ) -> bool:
        """LINE Notify API へ通知を送信する。

        Args:
            channel: 送信先チャネル情報 (config['token'] に LINE Notify トークンを含む)
            message: 通知メッセージ本文
            details: 追加詳細情報 (任意)

        Returns:
            送信成功時 True、失敗時 False
        """
        token = channel.config.get("token")
        if not token:
            logger.warning(
                "LINE Notify トークンが設定されていません。"
                "channel.config['token'] を設定してください。"
            )
            return False

        # メッセージを構築する
        full_message = message
        if details:
            detail_lines = "\n".join(f"• {k}: {v}" for k, v in details.items())
            full_message = f"{message}\n{detail_lines}"

        headers = {
            "Authorization": f"Bearer {token}",
        }
        data = {"message": full_message}

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    channel.endpoint,
                    headers=headers,
                    data=data,
                ) as response:
                    if response.status == 200:
                        logger.info(
                            f"LINE通知を送信しました: endpoint={channel.endpoint}"
                        )
                        return True
                    else:
                        logger.warning(
                            f"LINE通知の送信に失敗しました: "
                            f"status={response.status}, endpoint={channel.endpoint}"
                        )
                        return False
        except Exception as exc:
            logger.error(
                f"LINE通知の送信中にエラーが発生しました: {exc}",
                exc_info=True,
            )
            return False

    async def validate_channel(self, channel: NotificationChannel) -> bool:
        """チャネルが LINE Notify として有効かどうかを検証する。

        Args:
            channel: 検証対象のチャネル

        Returns:
            有効な場合 True、無効な場合 False
        """
        if channel.channel_type != ChannelType.LINE:
            return False
        if not channel.endpoint:
            return False
        if not channel.is_active:
            return False
        if not channel.config.get("token"):
            return False
        return True
