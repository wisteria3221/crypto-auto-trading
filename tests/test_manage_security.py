"""
認証・セキュリティ Use Case のテスト。
TDD Phase: RED -> GREEN
タスク 6.4: ManageSecurityUseCase の実装テスト。

設計書セクション 4.10 に基づき、以下のメソッドを検証する:
- store_api_key: 暗号化保存、出金権限検証
- rotate_api_key: キーローテーション
- authenticate: 認証
- audit_api_access: 監査ログ記録
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.entities.config import ExchangeConfig, RateLimitConfig
from src.domain.exceptions.domain_exceptions import (
    AuthenticationFailedError,
    EncryptionError,
    SecurityException,
)


# ---------------------------------------------------------------------------
# テスト用モック・ヘルパー
# ---------------------------------------------------------------------------


def _make_rate_limit_config() -> RateLimitConfig:
    """テスト用のレートリミット設定を作成する。"""
    return RateLimitConfig(
        max_requests_per_second=10,
        max_requests_per_minute=100,
        burst_limit=20,
        current_usage=0,
    )


def _make_exchange_config(
    exchange_id: str = "coincheck",
    permissions: list[str] | None = None,
    api_key_encrypted: bytes = b"encrypted_key",
    api_secret_encrypted: bytes = b"encrypted_secret",
    last_key_rotation: datetime | None = None,
    key_rotation_interval_days: int = 90,
) -> ExchangeConfig:
    """テスト用の ExchangeConfig を作成する。"""
    return ExchangeConfig(
        exchange_id=exchange_id,
        name=f"{exchange_id} Exchange",
        is_active=True,
        api_key_encrypted=api_key_encrypted,
        api_secret_encrypted=api_secret_encrypted,
        permissions=permissions or ["READ", "TRADE"],
        rate_limit=_make_rate_limit_config(),
        max_position_amount=Decimal("1000000"),
        ip_whitelist=None,
        key_rotation_interval_days=key_rotation_interval_days,
        last_key_rotation=last_key_rotation,
    )


def _make_mock_encryption_service() -> AsyncMock:
    """モック EncryptionService を作成する。"""
    mock = AsyncMock()
    mock.encrypt = AsyncMock(return_value=b"encrypted_data")
    mock.decrypt = AsyncMock(return_value="decrypted_data")
    mock.rotate_key = AsyncMock()
    return mock


def _make_mock_exchange_config_repo() -> AsyncMock:
    """モック ExchangeConfigRepository を作成する。"""
    mock = AsyncMock()
    mock.get_by_id = AsyncMock(return_value=None)
    mock.save = AsyncMock()
    mock.get_all = AsyncMock(return_value=[])
    return mock


def _make_mock_auth_service() -> AsyncMock:
    """モック AuthenticationService を作成する。"""
    mock = AsyncMock()
    mock.authenticate = AsyncMock(
        return_value={"access_token": "test_access", "refresh_token": "test_refresh"}
    )
    mock.validate_token = AsyncMock(return_value=True)
    mock.revoke_token = AsyncMock()
    return mock


def _make_mock_notification_gateway() -> AsyncMock:
    """モック NotificationGateway を作成する。"""
    mock = AsyncMock()
    mock.send = AsyncMock(return_value=True)
    mock.validate_channel = AsyncMock(return_value=True)
    return mock


def _make_mock_audit_log_repo() -> AsyncMock:
    """モック AuditLogRepository を作成する。"""
    mock = AsyncMock()
    mock.save = AsyncMock()
    mock.get_logs = AsyncMock(return_value=[])
    return mock


# ---------------------------------------------------------------------------
# モジュール・クラス存在テスト
# ---------------------------------------------------------------------------


class TestManageSecurityModuleExists:
    """モジュールとクラスが存在し、インポート可能であることを確認する。"""

    def test_module_exists(self):
        """src/use_cases/manage_security.py が存在すること。"""
        from pathlib import Path

        path = (
            Path(__file__).parent.parent / "src" / "use_cases" / "manage_security.py"
        )
        assert path.is_file(), "src/use_cases/manage_security.py が存在しません"

    def test_class_is_importable(self):
        """ManageSecurityUseCase クラスがインポート可能であること。"""
        from src.use_cases.manage_security import ManageSecurityUseCase

        assert ManageSecurityUseCase is not None

    def test_class_has_store_api_key_method(self):
        """ManageSecurityUseCase に store_api_key メソッドが存在すること。"""
        from src.use_cases.manage_security import ManageSecurityUseCase

        assert hasattr(ManageSecurityUseCase, "store_api_key")

    def test_class_has_rotate_api_key_method(self):
        """ManageSecurityUseCase に rotate_api_key メソッドが存在すること。"""
        from src.use_cases.manage_security import ManageSecurityUseCase

        assert hasattr(ManageSecurityUseCase, "rotate_api_key")

    def test_class_has_authenticate_method(self):
        """ManageSecurityUseCase に authenticate メソッドが存在すること。"""
        from src.use_cases.manage_security import ManageSecurityUseCase

        assert hasattr(ManageSecurityUseCase, "authenticate")

    def test_class_has_audit_api_access_method(self):
        """ManageSecurityUseCase に audit_api_access メソッドが存在すること。"""
        from src.use_cases.manage_security import ManageSecurityUseCase

        assert hasattr(ManageSecurityUseCase, "audit_api_access")


# ---------------------------------------------------------------------------
# コンストラクタテスト
# ---------------------------------------------------------------------------


class TestManageSecurityConstructor:
    """ManageSecurityUseCase のコンストラクタを検証する。"""

    def test_constructor_with_all_dependencies(self):
        """全依存関係を渡してインスタンス化できること。"""
        from src.use_cases.manage_security import ManageSecurityUseCase

        use_case = ManageSecurityUseCase(
            encryption_service=_make_mock_encryption_service(),
            exchange_config_repo=_make_mock_exchange_config_repo(),
            auth_service=_make_mock_auth_service(),
            notification_gateway=_make_mock_notification_gateway(),
            audit_log_repo=_make_mock_audit_log_repo(),
        )
        assert use_case is not None

    def test_constructor_stores_dependencies(self):
        """コンストラクタが依存関係を保持すること。"""
        from src.use_cases.manage_security import ManageSecurityUseCase

        encryption = _make_mock_encryption_service()
        repo = _make_mock_exchange_config_repo()
        auth = _make_mock_auth_service()
        notification = _make_mock_notification_gateway()
        audit = _make_mock_audit_log_repo()

        use_case = ManageSecurityUseCase(
            encryption_service=encryption,
            exchange_config_repo=repo,
            auth_service=auth,
            notification_gateway=notification,
            audit_log_repo=audit,
        )
        assert use_case._encryption_service is encryption
        assert use_case._exchange_config_repo is repo
        assert use_case._auth_service is auth
        assert use_case._notification_gateway is notification
        assert use_case._audit_log_repo is audit


# ---------------------------------------------------------------------------
# store_api_key テスト
# ---------------------------------------------------------------------------


class TestStoreApiKey:
    """store_api_key メソッドのテスト。暗号化保存と出金権限検証を検証する。"""

    @pytest.fixture
    def use_case(self):
        from src.use_cases.manage_security import ManageSecurityUseCase

        self.encryption = _make_mock_encryption_service()
        self.repo = _make_mock_exchange_config_repo()
        self.auth = _make_mock_auth_service()
        self.notification = _make_mock_notification_gateway()
        self.audit = _make_mock_audit_log_repo()

        return ManageSecurityUseCase(
            encryption_service=self.encryption,
            exchange_config_repo=self.repo,
            auth_service=self.auth,
            notification_gateway=self.notification,
            audit_log_repo=self.audit,
        )

    async def test_store_api_key_encrypts_key_and_secret(self, use_case):
        """APIキーとシークレットが暗号化されること。"""
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"encrypted_api_key", b"encrypted_api_secret"]
        )

        await use_case.store_api_key(
            exchange_id="coincheck",
            api_key="plain_api_key",
            api_secret="plain_api_secret",
        )

        # encrypt が2回呼ばれること（APIキーとシークレット）
        assert self.encryption.encrypt.call_count == 2
        self.encryption.encrypt.assert_any_call("plain_api_key")
        self.encryption.encrypt.assert_any_call("plain_api_secret")

    async def test_store_api_key_saves_to_repository(self, use_case):
        """暗号化されたキーがリポジトリに保存されること。"""
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key", b"enc_secret"]
        )

        await use_case.store_api_key(
            exchange_id="coincheck",
            api_key="my_key",
            api_secret="my_secret",
        )

        # save が呼ばれること
        self.repo.save.assert_called_once()
        saved_config = self.repo.save.call_args[0][0]
        assert isinstance(saved_config, ExchangeConfig)
        assert saved_config.exchange_id == "coincheck"
        assert saved_config.api_key_encrypted == b"enc_key"
        assert saved_config.api_secret_encrypted == b"enc_secret"

    async def test_store_api_key_rejects_withdraw_permission(self, use_case):
        """出金権限（WITHDRAW）が含まれている場合、SecurityException を発生させること。"""
        with pytest.raises(SecurityException):
            await use_case.store_api_key(
                exchange_id="coincheck",
                api_key="key",
                api_secret="secret",
                permissions=["READ", "TRADE", "WITHDRAW"],
            )

    async def test_store_api_key_default_permissions_read_and_trade(self, use_case):
        """権限を指定しない場合、デフォルトで READ と TRADE が設定されること。"""
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key", b"enc_secret"]
        )

        await use_case.store_api_key(
            exchange_id="coincheck",
            api_key="key",
            api_secret="secret",
        )

        saved_config = self.repo.save.call_args[0][0]
        assert "READ" in saved_config.permissions
        assert "TRADE" in saved_config.permissions
        assert "WITHDRAW" not in saved_config.permissions

    async def test_store_api_key_records_audit_log(self, use_case):
        """APIキー保存操作が監査ログに記録されること。"""
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key", b"enc_secret"]
        )

        await use_case.store_api_key(
            exchange_id="coincheck",
            api_key="key",
            api_secret="secret",
        )

        # audit_log_repo.save が呼ばれること
        self.audit.save.assert_called_once()

    async def test_store_api_key_updates_existing_config(self, use_case):
        """既存の設定がある場合、更新されること。"""
        existing_config = _make_exchange_config(exchange_id="coincheck")
        self.repo.get_by_id = AsyncMock(return_value=existing_config)
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"new_enc_key", b"new_enc_secret"]
        )

        await use_case.store_api_key(
            exchange_id="coincheck",
            api_key="new_key",
            api_secret="new_secret",
        )

        self.repo.save.assert_called_once()
        saved_config = self.repo.save.call_args[0][0]
        assert saved_config.api_key_encrypted == b"new_enc_key"
        assert saved_config.api_secret_encrypted == b"new_enc_secret"

    async def test_store_api_key_encryption_failure_raises_error(self, use_case):
        """暗号化に失敗した場合、EncryptionError が発生すること。"""
        self.encryption.encrypt = AsyncMock(
            side_effect=EncryptionError("暗号化失敗")
        )

        with pytest.raises(EncryptionError):
            await use_case.store_api_key(
                exchange_id="coincheck",
                api_key="key",
                api_secret="secret",
            )

    async def test_store_api_key_with_custom_permissions(self, use_case):
        """カスタム権限（READ のみ）で保存できること。"""
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key", b"enc_secret"]
        )

        await use_case.store_api_key(
            exchange_id="coincheck",
            api_key="key",
            api_secret="secret",
            permissions=["READ"],
        )

        saved_config = self.repo.save.call_args[0][0]
        assert saved_config.permissions == ["READ"]


# ---------------------------------------------------------------------------
# rotate_api_key テスト
# ---------------------------------------------------------------------------


class TestRotateApiKey:
    """rotate_api_key メソッドのテスト。キーローテーションを検証する。"""

    @pytest.fixture
    def use_case(self):
        from src.use_cases.manage_security import ManageSecurityUseCase

        self.encryption = _make_mock_encryption_service()
        self.repo = _make_mock_exchange_config_repo()
        self.auth = _make_mock_auth_service()
        self.notification = _make_mock_notification_gateway()
        self.audit = _make_mock_audit_log_repo()

        return ManageSecurityUseCase(
            encryption_service=self.encryption,
            exchange_config_repo=self.repo,
            auth_service=self.auth,
            notification_gateway=self.notification,
            audit_log_repo=self.audit,
        )

    async def test_rotate_api_key_encrypts_new_keys(self, use_case):
        """新しいキーが暗号化されること。"""
        existing_config = _make_exchange_config(exchange_id="coincheck")
        self.repo.get_by_id = AsyncMock(return_value=existing_config)
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"new_enc_key", b"new_enc_secret"]
        )

        await use_case.rotate_api_key(
            exchange_id="coincheck",
            new_key="new_plain_key",
            new_secret="new_plain_secret",
        )

        assert self.encryption.encrypt.call_count == 2
        self.encryption.encrypt.assert_any_call("new_plain_key")
        self.encryption.encrypt.assert_any_call("new_plain_secret")

    async def test_rotate_api_key_saves_updated_config(self, use_case):
        """ローテーション後の設定がリポジトリに保存されること。"""
        existing_config = _make_exchange_config(exchange_id="coincheck")
        self.repo.get_by_id = AsyncMock(return_value=existing_config)
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"rotated_key", b"rotated_secret"]
        )

        await use_case.rotate_api_key(
            exchange_id="coincheck",
            new_key="new_key",
            new_secret="new_secret",
        )

        self.repo.save.assert_called_once()
        saved_config = self.repo.save.call_args[0][0]
        assert saved_config.api_key_encrypted == b"rotated_key"
        assert saved_config.api_secret_encrypted == b"rotated_secret"

    async def test_rotate_api_key_updates_rotation_timestamp(self, use_case):
        """ローテーション日時が更新されること。"""
        old_rotation = datetime(2025, 1, 1, tzinfo=timezone.utc)
        existing_config = _make_exchange_config(
            exchange_id="coincheck",
            last_key_rotation=old_rotation,
        )
        self.repo.get_by_id = AsyncMock(return_value=existing_config)
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key", b"enc_secret"]
        )

        await use_case.rotate_api_key(
            exchange_id="coincheck",
            new_key="key",
            new_secret="secret",
        )

        saved_config = self.repo.save.call_args[0][0]
        assert saved_config.last_key_rotation is not None
        assert saved_config.last_key_rotation > old_rotation

    async def test_rotate_api_key_nonexistent_exchange_raises_error(self, use_case):
        """存在しない取引所IDの場合、SecurityException が発生すること。"""
        self.repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(SecurityException):
            await use_case.rotate_api_key(
                exchange_id="nonexistent",
                new_key="key",
                new_secret="secret",
            )

    async def test_rotate_api_key_records_audit_log(self, use_case):
        """キーローテーション操作が監査ログに記録されること。"""
        existing_config = _make_exchange_config(exchange_id="coincheck")
        self.repo.get_by_id = AsyncMock(return_value=existing_config)
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key", b"enc_secret"]
        )

        await use_case.rotate_api_key(
            exchange_id="coincheck",
            new_key="key",
            new_secret="secret",
        )

        self.audit.save.assert_called_once()

    async def test_rotate_api_key_preserves_other_config_fields(self, use_case):
        """ローテーション後も他の設定フィールドが保持されること。"""
        existing_config = _make_exchange_config(
            exchange_id="coincheck",
            permissions=["READ", "TRADE"],
        )
        self.repo.get_by_id = AsyncMock(return_value=existing_config)
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key", b"enc_secret"]
        )

        await use_case.rotate_api_key(
            exchange_id="coincheck",
            new_key="key",
            new_secret="secret",
        )

        saved_config = self.repo.save.call_args[0][0]
        assert saved_config.exchange_id == "coincheck"
        assert saved_config.permissions == ["READ", "TRADE"]
        assert saved_config.is_active is True


# ---------------------------------------------------------------------------
# authenticate テスト
# ---------------------------------------------------------------------------


class TestAuthenticate:
    """authenticate メソッドのテスト。認証フローを検証する。"""

    @pytest.fixture
    def use_case(self):
        from src.use_cases.manage_security import ManageSecurityUseCase

        self.encryption = _make_mock_encryption_service()
        self.repo = _make_mock_exchange_config_repo()
        self.auth = _make_mock_auth_service()
        self.notification = _make_mock_notification_gateway()
        self.audit = _make_mock_audit_log_repo()

        return ManageSecurityUseCase(
            encryption_service=self.encryption,
            exchange_config_repo=self.repo,
            auth_service=self.auth,
            notification_gateway=self.notification,
            audit_log_repo=self.audit,
        )

    async def test_authenticate_success_returns_tokens(self, use_case):
        """認証成功時にトークンペアが返されること。"""
        self.auth.authenticate = AsyncMock(
            return_value={
                "access_token": "access_123",
                "refresh_token": "refresh_456",
            }
        )

        result = await use_case.authenticate(
            credentials={"username": "admin", "password": "secret123"}
        )

        assert "access_token" in result
        assert "refresh_token" in result
        assert result["access_token"] == "access_123"
        assert result["refresh_token"] == "refresh_456"

    async def test_authenticate_delegates_to_auth_service(self, use_case):
        """認証処理が AuthenticationService に委譲されること。"""
        credentials = {"username": "admin", "password": "pass"}

        await use_case.authenticate(credentials=credentials)

        self.auth.authenticate.assert_called_once_with(credentials)

    async def test_authenticate_failure_raises_error(self, use_case):
        """認証失敗時に AuthenticationFailedError が発生すること。"""
        self.auth.authenticate = AsyncMock(
            side_effect=AuthenticationFailedError("認証失敗")
        )

        with pytest.raises(AuthenticationFailedError):
            await use_case.authenticate(
                credentials={"username": "admin", "password": "wrong"}
            )

    async def test_authenticate_success_records_audit_log(self, use_case):
        """認証成功時に監査ログが記録されること。"""
        self.auth.authenticate = AsyncMock(
            return_value={"access_token": "at", "refresh_token": "rt"}
        )

        await use_case.authenticate(
            credentials={"username": "admin", "password": "pass"}
        )

        self.audit.save.assert_called_once()
        # 監査ログの内容を検証
        call_kwargs = self.audit.save.call_args
        # save(action, user, result, details) の形式
        args = call_kwargs[1] if call_kwargs[1] else {}
        positional = call_kwargs[0] if call_kwargs[0] else ()
        # action に "authenticate" が含まれること
        if positional:
            assert "authenticate" in positional[0].lower() or "auth" in positional[0].lower()

    async def test_authenticate_failure_records_audit_log(self, use_case):
        """認証失敗時にも監査ログが記録されること。"""
        self.auth.authenticate = AsyncMock(
            side_effect=AuthenticationFailedError("失敗")
        )

        with pytest.raises(AuthenticationFailedError):
            await use_case.authenticate(
                credentials={"username": "admin", "password": "wrong"}
            )

        # 失敗時も監査ログが記録されること
        self.audit.save.assert_called_once()

    async def test_authenticate_failure_sends_alert_notification(self, use_case):
        """認証失敗時にアラート通知が送信されること。"""
        self.auth.authenticate = AsyncMock(
            side_effect=AuthenticationFailedError("認証失敗: ロック")
        )

        with pytest.raises(AuthenticationFailedError):
            await use_case.authenticate(
                credentials={"username": "admin", "password": "wrong"}
            )

        # 認証失敗時に通知が送信されること
        self.notification.send.assert_called_once()


# ---------------------------------------------------------------------------
# audit_api_access テスト
# ---------------------------------------------------------------------------


class TestAuditApiAccess:
    """audit_api_access メソッドのテスト。監査ログ記録を検証する。"""

    @pytest.fixture
    def use_case(self):
        from src.use_cases.manage_security import ManageSecurityUseCase

        self.encryption = _make_mock_encryption_service()
        self.repo = _make_mock_exchange_config_repo()
        self.auth = _make_mock_auth_service()
        self.notification = _make_mock_notification_gateway()
        self.audit = _make_mock_audit_log_repo()

        return ManageSecurityUseCase(
            encryption_service=self.encryption,
            exchange_config_repo=self.repo,
            auth_service=self.auth,
            notification_gateway=self.notification,
            audit_log_repo=self.audit,
        )

    async def test_audit_api_access_saves_log(self, use_case):
        """監査ログが保存されること。"""
        await use_case.audit_api_access(
            action="place_order",
            user="admin",
            result="success",
        )

        self.audit.save.assert_called_once()

    async def test_audit_api_access_passes_correct_parameters(self, use_case):
        """正しいパラメータが監査ログに渡されること。"""
        await use_case.audit_api_access(
            action="cancel_order",
            user="trader",
            result="failure",
        )

        call_args = self.audit.save.call_args
        positional = call_args[0] if call_args[0] else ()
        kwargs = call_args[1] if call_args[1] else {}

        # action, user, result がいずれかの形式で渡されていること
        all_args = list(positional) + list(kwargs.values())
        all_args_str = " ".join(str(a) for a in all_args)
        assert "cancel_order" in all_args_str
        assert "trader" in all_args_str
        assert "failure" in all_args_str

    async def test_audit_api_access_with_details(self, use_case):
        """追加詳細情報を含む監査ログが保存されること。"""
        details = {"order_id": "ord-123", "reason": "ユーザー操作"}

        await use_case.audit_api_access(
            action="cancel_order",
            user="admin",
            result="success",
            details=details,
        )

        self.audit.save.assert_called_once()

    async def test_audit_api_access_detects_suspicious_pattern(self, use_case):
        """不正利用パターン検知時にアラートが発報されること。"""
        # 短時間に大量のアクセスを模擬
        # result="failure" を連続で呼ぶことで不正利用パターンを検知
        for _ in range(10):
            await use_case.audit_api_access(
                action="api_access",
                user="suspicious_user",
                result="failure",
            )

        # 大量の失敗アクセス後にアラートが送信されていること
        # （実装の仕方により通知のタイミングは異なるが、少なくとも1回は呼ばれること）
        assert self.notification.send.call_count >= 1

    async def test_audit_api_access_success_does_not_alert(self, use_case):
        """正常なアクセスではアラートが発報されないこと。"""
        await use_case.audit_api_access(
            action="get_portfolio",
            user="admin",
            result="success",
        )

        # 正常アクセスでは通知なし
        self.notification.send.assert_not_called()


# ---------------------------------------------------------------------------
# 統合的なフローテスト
# ---------------------------------------------------------------------------


class TestManageSecurityIntegration:
    """複数メソッドの組み合わせテスト。"""

    @pytest.fixture
    def use_case(self):
        from src.use_cases.manage_security import ManageSecurityUseCase

        self.encryption = _make_mock_encryption_service()
        self.repo = _make_mock_exchange_config_repo()
        self.auth = _make_mock_auth_service()
        self.notification = _make_mock_notification_gateway()
        self.audit = _make_mock_audit_log_repo()

        return ManageSecurityUseCase(
            encryption_service=self.encryption,
            exchange_config_repo=self.repo,
            auth_service=self.auth,
            notification_gateway=self.notification,
            audit_log_repo=self.audit,
        )

    async def test_store_then_rotate_flow(self, use_case):
        """APIキー保存後にローテーションできること。"""
        # store_api_key
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key1", b"enc_secret1"]
        )
        await use_case.store_api_key(
            exchange_id="coincheck",
            api_key="key1",
            api_secret="secret1",
        )

        # rotate_api_key - 既存設定を返すように変更
        saved_config = self.repo.save.call_args[0][0]
        self.repo.get_by_id = AsyncMock(return_value=saved_config)
        self.encryption.encrypt = AsyncMock(
            side_effect=[b"enc_key2", b"enc_secret2"]
        )

        await use_case.rotate_api_key(
            exchange_id="coincheck",
            new_key="key2",
            new_secret="secret2",
        )

        # 2回 save が呼ばれること（store + rotate）
        assert self.repo.save.call_count == 2

    async def test_authenticate_then_audit_flow(self, use_case):
        """認証後に監査ログが記録されるフロー。"""
        self.auth.authenticate = AsyncMock(
            return_value={"access_token": "at", "refresh_token": "rt"}
        )

        # 認証
        result = await use_case.authenticate(
            credentials={"username": "admin", "password": "pass"}
        )
        assert "access_token" in result

        # 追加の監査ログ記録
        await use_case.audit_api_access(
            action="view_dashboard",
            user="admin",
            result="success",
        )

        # 認証時 + 明示的監査の2回
        assert self.audit.save.call_count == 2
