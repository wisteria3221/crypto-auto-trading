"""メール通知ゲートウェイ実装 (タスク 27.2).

SMTP プロトコルを使用して非同期でメール通知を送信する。
aiosmtplib で非同期 SMTP 通信を行う。
"""
from __future__ import annotations

import logging
from email.message import EmailMessage
from typing import Any, Optional

import aiosmtplib

from src.domain.entities.notification import ChannelType, NotificationChannel
from src.use_cases.interfaces.notification_gateway import NotificationGateway

logger = logging.getLogger(__name__)

# Default SMTP settings
DEFAULT_SMTP_PORT = 587
DEFAULT_FROM_ADDRESS = "crypto-auto-trading@localhost"
EMAIL_SUBJECT_PREFIX = "[crypto-auto-trading]"


class EmailNotificationGateway(NotificationGateway):
    """SMTP を用いた非同期メール通知ゲートウェイ実装。

    NotificationGateway インターフェースを実装し、
    aiosmtplib で非同期 SMTP 通信を行い、メール通知を送信する。

    チャネルの config に以下のキーが必要:
        - smtp_host: SMTP サーバーホスト名
        - smtp_port: SMTP ポート番号 (デフォルト: 587)
        - smtp_username: SMTP 認証ユーザー名
        - smtp_password: SMTP 認証パスワード
        - from_address: 送信元メールアドレス (省略可)
    """

    async def send(
        self,
        channel: NotificationChannel,
        message: str,
        details: Optional[dict[str, Any]] = None,
    ) -> bool:
        """SMTP 経由でメール通知を送信する。

        Args:
            channel: 送信先チャネル情報 (endpoint に送信先メールアドレス、
                     config に SMTP 設定を含む)
            message: 通知メッセージ本文
            details: 追加詳細情報 (任意)

        Returns:
            送信成功時 True、失敗時 False
        """
        smtp_host = channel.config.get("smtp_host")
        if not smtp_host:
            logger.warning(
                "SMTP ホストが設定されていません。"
                "channel.config['smtp_host'] を設定してください。"
            )
            return False

        smtp_port = int(channel.config.get("smtp_port", DEFAULT_SMTP_PORT))
        smtp_username = channel.config.get("smtp_username", "")
        smtp_password = channel.config.get("smtp_password", "")
        from_address = channel.config.get("from_address", DEFAULT_FROM_ADDRESS)

        # メール本文を構築する
        body_lines = [message]
        if details:
            body_lines.append("")
            body_lines.extend(f"• {k}: {v}" for k, v in details.items())
        body = "\n".join(body_lines)

        # EmailMessage を構築する
        email_msg = EmailMessage()
        email_msg["From"] = from_address
        email_msg["To"] = channel.endpoint
        email_msg["Subject"] = f"{EMAIL_SUBJECT_PREFIX} {message[:50]}"
        email_msg.set_content(body)

        try:
            await aiosmtplib.send(
                email_msg,
                hostname=smtp_host,
                port=smtp_port,
                username=smtp_username,
                password=smtp_password,
                start_tls=True,
            )
            logger.info(
                f"メール通知を送信しました: to={channel.endpoint}, subject={email_msg['Subject']}"
            )
            return True
        except Exception as exc:
            logger.error(
                f"メール通知の送信中にエラーが発生しました: {exc}",
                exc_info=True,
            )
            return False

    async def validate_channel(self, channel: NotificationChannel) -> bool:
        """チャネルがメール通知として有効かどうかを検証する。

        Args:
            channel: 検証対象のチャネル

        Returns:
            有効な場合 True、無効な場合 False
        """
        if channel.channel_type != ChannelType.EMAIL:
            return False
        if not channel.endpoint:
            return False
        if not channel.is_active:
            return False
        if not channel.config.get("smtp_host"):
            return False
        if not channel.config.get("smtp_username"):
            return False
        if not channel.config.get("smtp_password"):
            return False
        return True
