"""
認証・セキュリティ Use Case。

設計書セクション 4.10 に基づき、APIキーの暗号化保存・ローテーション、
認証、監査ログ記録を提供する。

依存インターフェース:
- EncryptionService: 暗号化/復号
- ExchangeConfigRepository: 取引所設定永続化
- AuthenticationService: 認証
- NotificationGateway: 通知
- AuditLogRepository: 監査ログ

要件トレーサビリティ: 9（認証・セキュリティ）
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from src.domain.entities.config import ExchangeConfig, RateLimitConfig
from src.domain.exceptions.domain_exceptions import (
    AuthenticationFailedError,
    SecurityException,
)
from src.use_cases.interfaces.authentication_service import AuthenticationService
from src.use_cases.interfaces.encryption_service import EncryptionService
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import (
    AuditLogRepository,
    ExchangeConfigRepository,
)

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------
_FORBIDDEN_PERMISSIONS = {"WITHDRAW"}
_DEFAULT_PERMISSIONS = ["READ", "TRADE"]
_SUSPICIOUS_FAILURE_THRESHOLD = 5  # 不正利用検知の閾値


class ManageSecurityUseCase:
    """
    認証・セキュリティ Use Case。

    APIキーの暗号化保存・出金権限検証、キーローテーション、
    認証、監査ログ記録を提供する。

    Args:
        encryption_service: 暗号化/復号サービス。
        exchange_config_repo: 取引所設定リポジトリ。
        auth_service: 認証サービス。
        notification_gateway: 通知ゲートウェイ。
        audit_log_repo: 監査ログリポジトリ。
    """

    def __init__(
        self,
        encryption_service: EncryptionService,
        exchange_config_repo: ExchangeConfigRepository,
        auth_service: AuthenticationService,
        notification_gateway: NotificationGateway,
        audit_log_repo: AuditLogRepository,
    ) -> None:
        self._encryption_service = encryption_service
        self._exchange_config_repo = exchange_config_repo
        self._auth_service = auth_service
        self._notification_gateway = notification_gateway
        self._audit_log_repo = audit_log_repo
        # 不正利用パターン検知用のカウンター（ユーザー別失敗回数）
        self._failure_counts: dict[str, int] = {}

    # ------------------------------------------------------------------
    # store_api_key: 暗号化保存、出金権限検証
    # ------------------------------------------------------------------

    async def store_api_key(
        self,
        exchange_id: str,
        api_key: str,
        api_secret: str,
        permissions: Optional[list[str]] = None,
    ) -> None:
        """
        APIキーを暗号化して保存する。

        処理フロー:
        1. 権限チェック（出金権限がないことを検証）
        2. EncryptionService.encrypt() でAPIキー暗号化
        3. ExchangeConfigRepository.save() で保存
        4. 監査ログに記録

        Args:
            exchange_id: 取引所ID。
            api_key: 平文のAPIキー。
            api_secret: 平文のAPIシークレット。
            permissions: APIキーの権限リスト。省略時は ["READ", "TRADE"]。

        Raises:
            SecurityException: 出金権限（WITHDRAW）が含まれている場合。
            EncryptionError: 暗号化に失敗した場合。
        """
        # 権限の設定とバリデーション
        effective_permissions = permissions if permissions is not None else list(_DEFAULT_PERMISSIONS)

        # 出金権限の検証
        forbidden_found = set(effective_permissions) & _FORBIDDEN_PERMISSIONS
        if forbidden_found:
            raise SecurityException(
                f"禁止された権限が含まれています: {forbidden_found}。"
                "APIキーには出金権限を付与しないでください。"
            )

        # APIキーとシークレットを暗号化
        encrypted_key = await self._encryption_service.encrypt(api_key)
        encrypted_secret = await self._encryption_service.encrypt(api_secret)

        # 既存の設定を取得（存在する場合は更新）
        existing_config = await self._exchange_config_repo.get_by_id(exchange_id)

        if existing_config is not None:
            # 既存設定の更新
            existing_config.api_key_encrypted = encrypted_key
            existing_config.api_secret_encrypted = encrypted_secret
            existing_config.permissions = effective_permissions
            config_to_save = existing_config
        else:
            # 新規設定の作成
            config_to_save = ExchangeConfig(
                exchange_id=exchange_id,
                name=f"{exchange_id} Exchange",
                is_active=True,
                api_key_encrypted=encrypted_key,
                api_secret_encrypted=encrypted_secret,
                permissions=effective_permissions,
                rate_limit=RateLimitConfig(
                    max_requests_per_second=10,
                    max_requests_per_minute=100,
                    burst_limit=20,
                    current_usage=0,
                ),
                max_position_amount=Decimal("1000000"),
                ip_whitelist=None,
                key_rotation_interval_days=90,
                last_key_rotation=datetime.now(timezone.utc),
            )

        # リポジトリに保存
        await self._exchange_config_repo.save(config_to_save)

        # 監査ログに記録
        await self._audit_log_repo.save(
            action="store_api_key",
            user="system",
            result="success",
            details={"exchange_id": exchange_id},
        )

    # ------------------------------------------------------------------
    # rotate_api_key: キーローテーション
    # ------------------------------------------------------------------

    async def rotate_api_key(
        self,
        exchange_id: str,
        new_key: str,
        new_secret: str,
    ) -> None:
        """
        APIキーをローテーションする。

        処理フロー:
        1. 既存設定の取得
        2. 新しいキーを暗号化・保存
        3. ローテーション日時を記録
        4. 監査ログに記録

        Args:
            exchange_id: 取引所ID。
            new_key: 新しいAPIキー（平文）。
            new_secret: 新しいAPIシークレット（平文）。

        Raises:
            SecurityException: 取引所設定が存在しない場合。
            EncryptionError: 暗号化に失敗した場合。
        """
        # 既存設定の取得
        existing_config = await self._exchange_config_repo.get_by_id(exchange_id)
        if existing_config is None:
            raise SecurityException(
                f"取引所 '{exchange_id}' の設定が見つかりません。"
                "先に store_api_key でAPIキーを保存してください。"
            )

        # 新しいキーを暗号化
        encrypted_key = await self._encryption_service.encrypt(new_key)
        encrypted_secret = await self._encryption_service.encrypt(new_secret)

        # 設定を更新
        existing_config.api_key_encrypted = encrypted_key
        existing_config.api_secret_encrypted = encrypted_secret
        existing_config.last_key_rotation = datetime.now(timezone.utc)

        # リポジトリに保存
        await self._exchange_config_repo.save(existing_config)

        # 監査ログに記録
        await self._audit_log_repo.save(
            action="rotate_api_key",
            user="system",
            result="success",
            details={"exchange_id": exchange_id},
        )

    # ------------------------------------------------------------------
    # authenticate: 認証
    # ------------------------------------------------------------------

    async def authenticate(
        self,
        credentials: dict[str, str],
    ) -> dict[str, str]:
        """
        認証を行い、トークンペアを返す。

        処理フロー:
        1. 資格情報を検証（AuthenticationService に委譲）
        2. 認証成功: トークン発行、監査ログ記録
        3. 認証失敗: 失敗記録、アラート通知、監査ログ記録

        Args:
            credentials: username と password を含む辞書。

        Returns:
            access_token と refresh_token を含む辞書。

        Raises:
            AuthenticationFailedError: 認証に失敗した場合。
        """
        username = credentials.get("username", "unknown")

        try:
            result = await self._auth_service.authenticate(credentials)

            # 認証成功: 監査ログ記録
            await self._audit_log_repo.save(
                action="authenticate",
                user=username,
                result="success",
                details={},
            )

            return result

        except AuthenticationFailedError:
            # 認証失敗: 監査ログ記録
            await self._audit_log_repo.save(
                action="authenticate",
                user=username,
                result="failure",
                details={"reason": "認証失敗"},
            )

            # 認証失敗アラート通知
            await self._notification_gateway.send(
                channel="alert",
                message=f"認証失敗: ユーザー '{username}' の認証に失敗しました。",
                details={"username": username},
            )

            raise

    # ------------------------------------------------------------------
    # audit_api_access: 監査ログ記録
    # ------------------------------------------------------------------

    async def audit_api_access(
        self,
        action: str,
        user: str,
        result: str,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        """
        APIアクセスの監査ログを記録する。

        処理フロー:
        1. 監査ログにアクセス記録を保存
        2. 不正利用パターン検知時: アラート発報

        Args:
            action: 実行されたアクション名。
            user: アクションを実行したユーザー。
            result: アクション結果（"success" または "failure"）。
            details: 追加の詳細情報（省略可）。
        """
        # 監査ログに保存
        await self._audit_log_repo.save(
            action=action,
            user=user,
            result=result,
            details=details or {},
        )

        # 不正利用パターン検知
        if result == "failure":
            self._failure_counts[user] = self._failure_counts.get(user, 0) + 1

            if self._failure_counts[user] >= _SUSPICIOUS_FAILURE_THRESHOLD:
                await self._notification_gateway.send(
                    channel="alert",
                    message=f"不正利用パターン検知: ユーザー '{user}' のAPIアクセス失敗が"
                    f"{self._failure_counts[user]}回に達しました。",
                    details={
                        "user": user,
                        "failure_count": self._failure_counts[user],
                        "action": action,
                    },
                )
                # カウンターをリセット（次の閾値到達まで）
                self._failure_counts[user] = 0
