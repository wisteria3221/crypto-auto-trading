"""NotificationGateway インターフェース定義."""
from abc import ABC, abstractmethod
from typing import Any, Optional

from src.domain.entities.notification import NotificationChannel


class NotificationGateway(ABC):
    """通知ゲートウェイの抽象インターフェース。

    各通知チャネル (Slack / LINE / Email 等) への送信と
    チャネル設定の検証を提供する。

    Args (send):
        channel: 送信先チャネル情報 (NotificationChannel エンティティ)
        message: 通知メッセージ本文
        details: 追加詳細情報 (任意)

    Returns (send):
        送信成功時 True、失敗時 False
    """

    @abstractmethod
    async def send(
        self,
        channel: NotificationChannel,
        message: str,
        details: Optional[dict[str, Any]] = None,
    ) -> bool: ...

    @abstractmethod
    async def validate_channel(self, channel: NotificationChannel) -> bool: ...
