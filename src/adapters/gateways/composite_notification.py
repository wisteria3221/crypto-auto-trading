"""複合通知ゲートウェイ実装 (タスク 22.3).

チャネルタイプに応じて適切なゲートウェイに委譲するファサード実装。
"""
from __future__ import annotations

import logging
from typing import Any, Optional

from src.domain.entities.notification import ChannelType, NotificationChannel
from src.use_cases.interfaces.notification_gateway import NotificationGateway

logger = logging.getLogger(__name__)


class CompositeNotificationGateway(NotificationGateway):
    """複数チャネルへの通知をファサードで統合する複合ゲートウェイ。

    チャネルタイプ (SLACK / LINE / EMAIL) に応じて、
    登録された適切なゲートウェイに処理を委譲する。

    Attributes:
        _gateways: チャネルタイプ -> NotificationGateway のマッピング
    """

    def __init__(
        self, gateways: dict[ChannelType, NotificationGateway]
    ) -> None:
        """複合ゲートウェイを初期化する。

        Args:
            gateways: チャネルタイプごとのゲートウェイマッピング
        """
        self._gateways: dict[ChannelType, NotificationGateway] = dict(gateways)

    def register(
        self, channel_type: ChannelType, gateway: NotificationGateway
    ) -> None:
        """ゲートウェイを登録（または上書き）する。

        Args:
            channel_type: 登録するチャネルタイプ
            gateway: 対応するゲートウェイ実装
        """
        self._gateways[channel_type] = gateway

    async def send(
        self,
        channel: NotificationChannel,
        message: str,
        details: Optional[dict[str, Any]] = None,
    ) -> bool:
        """チャネルタイプに応じた適切なゲートウェイへ委譲して通知を送信する。

        Args:
            channel: 送信先チャネル情報
            message: 通知メッセージ本文
            details: 追加詳細情報 (任意)

        Returns:
            送信成功時 True、登録なし・失敗・例外時 False
        """
        gateway = self._gateways.get(channel.channel_type)
        if gateway is None:
            logger.warning(
                f"チャネルタイプ '{channel.channel_type.value}' に対応する"
                "ゲートウェイが登録されていません。"
            )
            return False

        try:
            return await gateway.send(channel=channel, message=message, details=details)
        except Exception as exc:
            logger.error(
                f"通知送信中にエラーが発生しました:"
                f" channel_type={channel.channel_type.value}, error={exc}",
                exc_info=True,
            )
            return False

    async def validate_channel(self, channel: NotificationChannel) -> bool:
        """チャネルタイプに応じた適切なゲートウェイへ委譲してチャネルを検証する。

        Args:
            channel: 検証対象のチャネル

        Returns:
            有効な場合 True、登録なし・無効の場合 False
        """
        gateway = self._gateways.get(channel.channel_type)
        if gateway is None:
            logger.warning(
                f"チャネルタイプ '{channel.channel_type.value}' に対応する"
                "ゲートウェイが登録されていません。"
            )
            return False

        return await gateway.validate_channel(channel)
