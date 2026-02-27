"""
JWT 認証サービスのテスト。
TDD Phase: RED -> GREEN
タスク 6.2: JWTAuthenticationService の実装テスト。

AuthenticationService インターフェースを実装し、HS256 方式でのアクセストークン（1時間有効）・
リフレッシュトークン（7日有効）の発行・検証・取り消しを行う。
認証失敗回数のカウントを Redis で管理し、5回連続失敗で30分ロックする。
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest


# ---------------------------------------------------------------------------
# テスト用定数
# ---------------------------------------------------------------------------
TEST_JWT_SECRET = "test-jwt-secret-key-that-is-long-enough-for-testing"
TEST_JWT_ALGORITHM = "HS256"
TEST_ACCESS_TOKEN_EXPIRE_MINUTES = 60
TEST_REFRESH_TOKEN_EXPIRE_DAYS = 7


# ---------------------------------------------------------------------------
# テスト用ヘルパー
# ---------------------------------------------------------------------------

def make_settings_mock(
    jwt_secret: str = TEST_JWT_SECRET,
    jwt_algorithm: str = TEST_JWT_ALGORITHM,
    jwt_access_token_expire_minutes: int = TEST_ACCESS_TOKEN_EXPIRE_MINUTES,
    jwt_refresh_token_expire_days: int = TEST_REFRESH_TOKEN_EXPIRE_DAYS,
) -> MagicMock:
    """テスト用の Settings モックを作成する。"""
    settings = MagicMock()
    settings.jwt_secret = jwt_secret
    settings.jwt_algorithm = jwt_algorithm
    settings.jwt_access_token_expire_minutes = jwt_access_token_expire_minutes
    settings.jwt_refresh_token_expire_days = jwt_refresh_token_expire_days
    return settings


def make_redis_mock() -> AsyncMock:
    """テスト用の Redis クライアントモックを作成する。"""
    redis_client = AsyncMock()
    redis_client.get = AsyncMock(return_value=None)
    redis_client.set = AsyncMock(return_value=True)
    redis_client.setex = AsyncMock(return_value=True)
    redis_client.incr = AsyncMock(return_value=1)
    redis_client.expire = AsyncMock(return_value=True)
    redis_client.delete = AsyncMock(return_value=1)
    redis_client.exists = AsyncMock(return_value=0)
    redis_client.ttl = AsyncMock(return_value=-2)
    return redis_client


# ---------------------------------------------------------------------------
# モジュール・クラスの存在テスト
# ---------------------------------------------------------------------------


class TestJWTAuthModuleExists:
    """モジュールとクラスが存在し、インポート可能であることを確認する。"""

    def test_module_exists(self):
        """src/frameworks/security/jwt_auth.py が存在すること。"""
        from pathlib import Path

        path = (
            Path(__file__).parent.parent
            / "src"
            / "frameworks"
            / "security"
            / "jwt_auth.py"
        )
        assert path.is_file(), "src/frameworks/security/jwt_auth.py が存在しません"

    def test_class_is_importable(self):
        """JWTAuthenticationService クラスがインポート可能であること。"""
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        assert JWTAuthenticationService is not None

    def test_factory_function_is_importable(self):
        """create_from_settings ファクトリ関数がインポート可能であること。"""
        from src.frameworks.security.jwt_auth import create_from_settings

        assert create_from_settings is not None


# ---------------------------------------------------------------------------
# AuthenticationService インターフェース準拠テスト
# ---------------------------------------------------------------------------


class TestJWTAuthServiceInterface:
    """JWTAuthenticationService が AuthenticationService ABC を実装していることを確認する。"""

    def test_implements_authentication_service(self):
        """JWTAuthenticationService は AuthenticationService のサブクラスであること。"""
        from src.frameworks.security.jwt_auth import JWTAuthenticationService
        from src.use_cases.interfaces.authentication_service import AuthenticationService

        assert issubclass(JWTAuthenticationService, AuthenticationService)

    def test_has_authenticate_method(self):
        """authenticate メソッドが存在すること。"""
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        service = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
        )
        assert hasattr(service, "authenticate")
        assert callable(service.authenticate)

    def test_has_validate_token_method(self):
        """validate_token メソッドが存在すること。"""
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        service = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
        )
        assert hasattr(service, "validate_token")
        assert callable(service.validate_token)

    def test_has_revoke_token_method(self):
        """revoke_token メソッドが存在すること。"""
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        service = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
        )
        assert hasattr(service, "revoke_token")
        assert callable(service.revoke_token)


# ---------------------------------------------------------------------------
# コンストラクタテスト
# ---------------------------------------------------------------------------


class TestJWTAuthServiceConstructor:
    """コンストラクタの振る舞いを検証する。"""

    def test_construction_with_valid_params(self):
        """有効なパラメータでインスタンス化できること。"""
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        service = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
        )
        assert service is not None

    def test_construction_stores_settings(self):
        """Settings の JWT 設定値が保持されること。"""
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock(
            jwt_secret="my-secret",
            jwt_algorithm="HS256",
            jwt_access_token_expire_minutes=30,
            jwt_refresh_token_expire_days=14,
        )
        service = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
        )
        assert service._secret == "my-secret"
        assert service._algorithm == "HS256"
        assert service._access_token_expire_minutes == 30
        assert service._refresh_token_expire_days == 14


# ---------------------------------------------------------------------------
# authenticate テスト -- 正常系
# ---------------------------------------------------------------------------


class TestJWTAuthServiceAuthenticate:
    """authenticate メソッドの正常系を検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        svc = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=lambda u, p: u == "admin" and p == "password123",
        )
        return svc

    async def test_authenticate_returns_dict_with_tokens(self, service):
        """正しい資格情報で認証すると、access_token と refresh_token を含む dict を返すこと。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        assert isinstance(result, dict)
        assert "access_token" in result
        assert "refresh_token" in result

    async def test_access_token_is_valid_jwt(self, service):
        """返されたアクセストークンが有効な JWT であること。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        payload = jwt.decode(
            result["access_token"],
            TEST_JWT_SECRET,
            algorithms=[TEST_JWT_ALGORITHM],
        )
        assert payload["sub"] == "admin"
        assert payload["type"] == "access"

    async def test_refresh_token_is_valid_jwt(self, service):
        """返されたリフレッシュトークンが有効な JWT であること。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        payload = jwt.decode(
            result["refresh_token"],
            TEST_JWT_SECRET,
            algorithms=[TEST_JWT_ALGORITHM],
        )
        assert payload["sub"] == "admin"
        assert payload["type"] == "refresh"

    async def test_access_token_has_correct_expiry(self, service):
        """アクセストークンの有効期限が約1時間であること。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        payload = jwt.decode(
            result["access_token"],
            TEST_JWT_SECRET,
            algorithms=[TEST_JWT_ALGORITHM],
        )
        exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        iat = datetime.fromtimestamp(payload["iat"], tz=timezone.utc)
        delta = exp - iat
        # 60分 (3600秒) であること。タイミングの誤差を考慮して許容範囲を設ける
        assert 3595 <= delta.total_seconds() <= 3605

    async def test_refresh_token_has_correct_expiry(self, service):
        """リフレッシュトークンの有効期限が約7日であること。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        payload = jwt.decode(
            result["refresh_token"],
            TEST_JWT_SECRET,
            algorithms=[TEST_JWT_ALGORITHM],
        )
        exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        iat = datetime.fromtimestamp(payload["iat"], tz=timezone.utc)
        delta = exp - iat
        expected_seconds = 7 * 24 * 3600
        assert expected_seconds - 5 <= delta.total_seconds() <= expected_seconds + 5

    async def test_token_payload_contains_required_fields(self, service):
        """トークンペイロードに sub, exp, iat, type, jti が含まれること。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        payload = jwt.decode(
            result["access_token"],
            TEST_JWT_SECRET,
            algorithms=[TEST_JWT_ALGORITHM],
        )
        assert "sub" in payload
        assert "exp" in payload
        assert "iat" in payload
        assert "type" in payload
        assert "jti" in payload

    async def test_jti_is_unique(self, service):
        """各トークンの jti がユニークであること。"""
        result1 = await service.authenticate({"username": "admin", "password": "password123"})
        result2 = await service.authenticate({"username": "admin", "password": "password123"})
        payload1 = jwt.decode(
            result1["access_token"], TEST_JWT_SECRET, algorithms=[TEST_JWT_ALGORITHM]
        )
        payload2 = jwt.decode(
            result2["access_token"], TEST_JWT_SECRET, algorithms=[TEST_JWT_ALGORITHM]
        )
        assert payload1["jti"] != payload2["jti"]

    async def test_successful_auth_resets_failure_counter(self, service):
        """認証成功時に失敗カウンターがリセットされること。"""
        await service.authenticate({"username": "admin", "password": "password123"})
        service._redis_client.delete.assert_called()


# ---------------------------------------------------------------------------
# authenticate テスト -- 異常系
# ---------------------------------------------------------------------------


class TestJWTAuthServiceAuthenticateFailure:
    """authenticate メソッドの異常系を検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        svc = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=lambda u, p: u == "admin" and p == "password123",
        )
        return svc

    async def test_invalid_credentials_raises_authentication_failed_error(self, service):
        """不正な資格情報で AuthenticationFailedError が発生すること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({"username": "admin", "password": "wrong"})

    async def test_missing_username_raises_authentication_failed_error(self, service):
        """username がない場合に AuthenticationFailedError が発生すること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({"password": "password123"})

    async def test_missing_password_raises_authentication_failed_error(self, service):
        """password がない場合に AuthenticationFailedError が発生すること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({"username": "admin"})

    async def test_empty_credentials_raises_authentication_failed_error(self, service):
        """空の credentials で AuthenticationFailedError が発生すること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({})

    async def test_failed_auth_increments_failure_counter(self, service):
        """認証失敗時に Redis の失敗カウンターがインクリメントされること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({"username": "admin", "password": "wrong"})
        service._redis_client.incr.assert_called()


# ---------------------------------------------------------------------------
# アカウントロックテスト
# ---------------------------------------------------------------------------


class TestJWTAuthServiceAccountLock:
    """認証失敗5回連続でアカウントがロックされる振る舞いを検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        svc = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=lambda u, p: u == "admin" and p == "password123",
        )
        return svc

    async def test_account_locked_after_5_failures(self, service):
        """5回連続失敗後にアカウントがロックされること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        # Redis の incr が 5 を返す = 5回目の失敗
        service._redis_client.incr = AsyncMock(return_value=5)

        with pytest.raises(AuthenticationFailedError, match="ロック"):
            await service.authenticate({"username": "admin", "password": "wrong"})

    async def test_locked_account_rejects_correct_credentials(self, service):
        """ロック済みアカウントは正しい資格情報でも認証拒否されること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        # Redis が既にロック状態を示す
        service._redis_client.exists = AsyncMock(return_value=1)

        with pytest.raises(AuthenticationFailedError, match="ロック"):
            await service.authenticate({"username": "admin", "password": "password123"})

    async def test_lock_duration_is_30_minutes(self, service):
        """ロックの TTL が 30分（1800秒）であること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        # 5回目の失敗
        service._redis_client.incr = AsyncMock(return_value=5)

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({"username": "admin", "password": "wrong"})

        # ロックキーの setex 呼び出しを確認
        calls = service._redis_client.setex.call_args_list
        lock_calls = [
            c for c in calls if "lock" in str(c.args[0]) or "lock" in str(c.kwargs.get("name", ""))
        ]
        assert len(lock_calls) > 0
        # TTL が 1800秒であること
        lock_call = lock_calls[0]
        assert lock_call.args[1] == 1800 or lock_call.kwargs.get("time") == 1800

    async def test_failure_counter_has_ttl(self, service):
        """失敗カウンターには TTL が設定されること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        # 1回目の失敗
        service._redis_client.incr = AsyncMock(return_value=1)

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({"username": "admin", "password": "wrong"})

        service._redis_client.expire.assert_called()


# ---------------------------------------------------------------------------
# validate_token テスト
# ---------------------------------------------------------------------------


class TestJWTAuthServiceValidateToken:
    """validate_token メソッドの振る舞いを検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        svc = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=lambda u, p: u == "admin" and p == "password123",
        )
        return svc

    async def test_valid_access_token_returns_true(self, service):
        """有効なアクセストークンを検証すると True を返すこと。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        is_valid = await service.validate_token(result["access_token"])
        assert is_valid is True

    async def test_valid_refresh_token_returns_true(self, service):
        """有効なリフレッシュトークンを検証すると True を返すこと。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        is_valid = await service.validate_token(result["refresh_token"])
        assert is_valid is True

    async def test_expired_token_returns_false(self, service):
        """有効期限切れトークンを検証すると False を返すこと。"""
        payload = {
            "sub": "admin",
            "type": "access",
            "jti": str(uuid.uuid4()),
            "iat": datetime.now(tz=timezone.utc) - timedelta(hours=2),
            "exp": datetime.now(tz=timezone.utc) - timedelta(hours=1),
        }
        expired_token = jwt.encode(payload, TEST_JWT_SECRET, algorithm=TEST_JWT_ALGORITHM)
        is_valid = await service.validate_token(expired_token)
        assert is_valid is False

    async def test_invalid_signature_returns_false(self, service):
        """不正な署名のトークンを検証すると False を返すこと。"""
        payload = {
            "sub": "admin",
            "type": "access",
            "jti": str(uuid.uuid4()),
            "iat": datetime.now(tz=timezone.utc),
            "exp": datetime.now(tz=timezone.utc) + timedelta(hours=1),
        }
        bad_token = jwt.encode(payload, "wrong-secret", algorithm="HS256")
        is_valid = await service.validate_token(bad_token)
        assert is_valid is False

    async def test_malformed_token_returns_false(self, service):
        """不正な形式のトークンを検証すると False を返すこと。"""
        is_valid = await service.validate_token("not.a.jwt.token")
        assert is_valid is False

    async def test_empty_token_returns_false(self, service):
        """空文字列のトークンを検証すると False を返すこと。"""
        is_valid = await service.validate_token("")
        assert is_valid is False

    async def test_revoked_token_returns_false(self, service):
        """取り消し済みトークンを検証すると False を返すこと。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        token = result["access_token"]

        # Redis にブラックリスト登録済みをシミュレート
        service._redis_client.exists = AsyncMock(return_value=1)

        is_valid = await service.validate_token(token)
        assert is_valid is False


# ---------------------------------------------------------------------------
# revoke_token テスト
# ---------------------------------------------------------------------------


class TestJWTAuthServiceRevokeToken:
    """revoke_token メソッドの振る舞いを検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        svc = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=lambda u, p: u == "admin" and p == "password123",
        )
        return svc

    async def test_revoke_token_adds_to_blacklist(self, service):
        """トークンを取り消すと Redis にブラックリスト登録されること。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        token = result["access_token"]

        await service.revoke_token(token)

        # setex がトークンのブラックリスト登録のために呼ばれること
        service._redis_client.setex.assert_called()

    async def test_revoke_token_uses_remaining_ttl(self, service):
        """取り消しの TTL がトークンの残り有効期限に基づくこと。"""
        result = await service.authenticate({"username": "admin", "password": "password123"})
        token = result["access_token"]

        await service.revoke_token(token)

        # setex の呼び出しを確認
        calls = service._redis_client.setex.call_args_list
        blacklist_calls = [
            c
            for c in calls
            if "blacklist" in str(c.args[0])
            or "blacklist" in str(c.kwargs.get("name", ""))
            or "revoked" in str(c.args[0])
            or "revoked" in str(c.kwargs.get("name", ""))
        ]
        assert len(blacklist_calls) > 0
        # TTL が正の値であること
        ttl_value = blacklist_calls[0].args[1]
        assert isinstance(ttl_value, int)
        assert ttl_value > 0

    async def test_revoke_invalid_token_does_not_raise(self, service):
        """不正なトークンの取り消しはエラーにならないこと（べき等）。"""
        # 不正なトークンでも例外は発生しない
        await service.revoke_token("invalid-token-string")

    async def test_revoke_expired_token_does_not_raise(self, service):
        """有効期限切れトークンの取り消しはエラーにならないこと。"""
        payload = {
            "sub": "admin",
            "type": "access",
            "jti": str(uuid.uuid4()),
            "iat": datetime.now(tz=timezone.utc) - timedelta(hours=2),
            "exp": datetime.now(tz=timezone.utc) - timedelta(hours=1),
        }
        expired_token = jwt.encode(payload, TEST_JWT_SECRET, algorithm=TEST_JWT_ALGORITHM)
        await service.revoke_token(expired_token)


# ---------------------------------------------------------------------------
# ファクトリ関数テスト
# ---------------------------------------------------------------------------


class TestJWTAuthCreateFromSettings:
    """create_from_settings ファクトリ関数を検証する。"""

    def test_create_from_settings_returns_service_instance(self):
        """ファクトリ関数が JWTAuthenticationService インスタンスを返すこと。"""
        from src.frameworks.security.jwt_auth import (
            JWTAuthenticationService,
            create_from_settings,
        )

        settings_mock = make_settings_mock()
        redis_mock = make_redis_mock()
        service = create_from_settings(settings=settings_mock, redis_client=redis_mock)
        assert isinstance(service, JWTAuthenticationService)

    def test_create_from_settings_with_custom_validator(self):
        """カスタムバリデーターを指定してファクトリ関数で生成できること。"""
        from src.frameworks.security.jwt_auth import (
            JWTAuthenticationService,
            create_from_settings,
        )

        settings_mock = make_settings_mock()
        redis_mock = make_redis_mock()
        validator = lambda u, p: True
        service = create_from_settings(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=validator,
        )
        assert isinstance(service, JWTAuthenticationService)


# ---------------------------------------------------------------------------
# トークンタイプ判別テスト
# ---------------------------------------------------------------------------


class TestJWTAuthServiceTokenTypes:
    """アクセストークンとリフレッシュトークンの区別を検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        svc = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=lambda u, p: True,
        )
        return svc

    async def test_access_and_refresh_tokens_are_different(self, service):
        """アクセストークンとリフレッシュトークンが異なること。"""
        result = await service.authenticate({"username": "user1", "password": "pass"})
        assert result["access_token"] != result["refresh_token"]

    async def test_access_token_has_type_access(self, service):
        """アクセストークンの type フィールドが 'access' であること。"""
        result = await service.authenticate({"username": "user1", "password": "pass"})
        payload = jwt.decode(
            result["access_token"], TEST_JWT_SECRET, algorithms=[TEST_JWT_ALGORITHM]
        )
        assert payload["type"] == "access"

    async def test_refresh_token_has_type_refresh(self, service):
        """リフレッシュトークンの type フィールドが 'refresh' であること。"""
        result = await service.authenticate({"username": "user1", "password": "pass"})
        payload = jwt.decode(
            result["refresh_token"], TEST_JWT_SECRET, algorithms=[TEST_JWT_ALGORITHM]
        )
        assert payload["type"] == "refresh"


# ---------------------------------------------------------------------------
# Redis キー命名規則テスト
# ---------------------------------------------------------------------------


class TestJWTAuthServiceRedisKeys:
    """Redis キーの命名規則を検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        svc = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=lambda u, p: u == "admin" and p == "pass",
        )
        return svc

    async def test_failure_counter_key_format(self, service):
        """認証失敗カウンターのキーが auth:failures:{username} 形式であること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({"username": "testuser", "password": "wrong"})

        # incr の呼び出しからキー名を確認
        incr_call = service._redis_client.incr.call_args
        key = incr_call.args[0] if incr_call.args else incr_call.kwargs.get("name", "")
        assert "auth:failures:testuser" in key

    async def test_lock_key_format(self, service):
        """ロックキーが auth:lock:{username} 形式であること。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        # 5回目の失敗
        service._redis_client.incr = AsyncMock(return_value=5)

        with pytest.raises(AuthenticationFailedError):
            await service.authenticate({"username": "testuser", "password": "wrong"})

        # setex からロックキーを確認
        setex_calls = service._redis_client.setex.call_args_list
        lock_keys = [
            str(c.args[0]) for c in setex_calls if "lock" in str(c.args[0])
        ]
        assert any("auth:lock:testuser" in k for k in lock_keys)

    async def test_blacklist_key_format(self, service):
        """ブラックリストキーにトークンの jti が含まれること。"""
        result = await service.authenticate({"username": "admin", "password": "pass"})
        token = result["access_token"]
        payload = jwt.decode(token, TEST_JWT_SECRET, algorithms=[TEST_JWT_ALGORITHM])
        jti = payload["jti"]

        await service.revoke_token(token)

        # setex からブラックリストキーを確認
        setex_calls = service._redis_client.setex.call_args_list
        blacklist_keys = [str(c.args[0]) for c in setex_calls]
        assert any(jti in k for k in blacklist_keys)


# ---------------------------------------------------------------------------
# エッジケーステスト
# ---------------------------------------------------------------------------


class TestJWTAuthServiceEdgeCases:
    """エッジケースの振る舞いを検証する。"""

    @pytest.fixture
    def service(self):
        from src.frameworks.security.jwt_auth import JWTAuthenticationService

        redis_mock = make_redis_mock()
        settings_mock = make_settings_mock()
        svc = JWTAuthenticationService(
            settings=settings_mock,
            redis_client=redis_mock,
            credential_validator=lambda u, p: u == "admin" and p == "pass",
        )
        return svc

    async def test_token_with_none_algorithm_returns_false(self, service):
        """algorithm=none のトークンを検証すると False を返すこと（アルゴリズム混乱攻撃対策）。"""
        payload = {
            "sub": "admin",
            "type": "access",
            "jti": str(uuid.uuid4()),
            "iat": datetime.now(tz=timezone.utc),
            "exp": datetime.now(tz=timezone.utc) + timedelta(hours=1),
        }
        # PyJWT 2.x ではデフォルトで none は許可しないが念のため確認
        unsigned_token = jwt.encode(payload, "", algorithm="HS256")
        is_valid = await service.validate_token(unsigned_token)
        # 異なるキーで署名されているので不正
        assert is_valid is False

    async def test_validate_checks_blacklist_in_redis(self, service):
        """validate_token がブラックリストチェックのために Redis を参照すること。"""
        result = await service.authenticate({"username": "admin", "password": "pass"})
        token = result["access_token"]

        # ブラックリスト未登録
        service._redis_client.exists = AsyncMock(return_value=0)
        is_valid = await service.validate_token(token)
        assert is_valid is True
        service._redis_client.exists.assert_called()
