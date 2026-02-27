"""
FastAPI 認証ミドルウェアのテスト。
TDD Phase: RED -> GREEN
タスク 6.3: FastAPI 認証ミドルウェア（src/frameworks/security/middleware.py）の実装テスト。

全エンドポイント（/auth/login を除く）に JWT 検証を適用し、
不正トークンや期限切れの場合は 401 を返す。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# テスト用定数
# ---------------------------------------------------------------------------
TEST_JWT_SECRET = "test-jwt-secret-key-that-is-long-enough-for-testing"
TEST_JWT_ALGORITHM = "HS256"


# ---------------------------------------------------------------------------
# テスト用ヘルパー
# ---------------------------------------------------------------------------


def _create_test_token(
    subject: str = "admin",
    token_type: str = "access",
    expires_delta: timedelta | None = None,
    secret: str = TEST_JWT_SECRET,
    algorithm: str = TEST_JWT_ALGORITHM,
) -> str:
    """テスト用の JWT トークンを生成する。"""
    now = datetime.now(tz=timezone.utc)
    if expires_delta is None:
        expires_delta = timedelta(hours=1)
    payload = {
        "sub": subject,
        "type": token_type,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, secret, algorithm=algorithm)


def _create_expired_token(
    subject: str = "admin",
    secret: str = TEST_JWT_SECRET,
    algorithm: str = TEST_JWT_ALGORITHM,
) -> str:
    """有効期限切れの JWT トークンを生成する。"""
    return _create_test_token(
        subject=subject,
        expires_delta=timedelta(hours=-1),
        secret=secret,
        algorithm=algorithm,
    )


def _make_auth_service_mock(validate_result: bool = True) -> AsyncMock:
    """テスト用の AuthenticationService モックを作成する。"""
    auth_service = AsyncMock()
    auth_service.validate_token = AsyncMock(return_value=validate_result)
    return auth_service


def _create_test_app(auth_service: AsyncMock | None = None) -> FastAPI:
    """テスト用の FastAPI アプリケーションを作成し、認証ミドルウェアを適用する。"""
    from src.frameworks.security.middleware import JWTAuthMiddleware

    app = FastAPI()

    if auth_service is None:
        auth_service = _make_auth_service_mock(validate_result=True)

    app.add_middleware(JWTAuthMiddleware, auth_service=auth_service)

    @app.get("/api/v1/market/ticks/BTC")
    async def get_ticks():
        return {"data": "ticks"}

    @app.get("/api/v1/strategies")
    async def get_strategies():
        return {"data": "strategies"}

    @app.post("/api/v1/auth/login")
    async def login():
        return {"access_token": "test-token"}

    @app.post("/api/v1/auth/logout")
    async def logout():
        return {"status": "logged_out"}

    @app.get("/api/v1/system/health")
    async def health():
        return {"status": "ok"}

    @app.post("/api/v1/orders/{order_id}/cancel")
    async def cancel_order(order_id: str):
        return {"order_id": order_id, "status": "cancelled"}

    return app


# ---------------------------------------------------------------------------
# モジュール・クラスの存在テスト
# ---------------------------------------------------------------------------


class TestAuthMiddlewareModuleExists:
    """モジュールとクラスが存在し、インポート可能であることを確認する。"""

    def test_module_exists(self):
        """src/frameworks/security/middleware.py が存在すること。"""
        from pathlib import Path

        path = (
            Path(__file__).parent.parent
            / "src"
            / "frameworks"
            / "security"
            / "middleware.py"
        )
        assert path.is_file(), "src/frameworks/security/middleware.py が存在しません"

    def test_middleware_class_is_importable(self):
        """JWTAuthMiddleware クラスがインポート可能であること。"""
        from src.frameworks.security.middleware import JWTAuthMiddleware

        assert JWTAuthMiddleware is not None


# ---------------------------------------------------------------------------
# ミドルウェア基本動作テスト -- 認証除外パス
# ---------------------------------------------------------------------------


class TestAuthMiddlewareExcludedPaths:
    """認証が不要なパスへのアクセスを検証する。"""

    def test_login_endpoint_accessible_without_token(self):
        """/auth/login エンドポイントはトークンなしでアクセスできること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.post("/api/v1/auth/login")
        assert response.status_code == 200

    def test_login_endpoint_accessible_with_invalid_token(self):
        """/auth/login エンドポイントは不正トークンでもアクセスできること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.post(
            "/api/v1/auth/login",
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert response.status_code == 200


# ---------------------------------------------------------------------------
# ミドルウェア基本動作テスト -- 認証必須パス
# ---------------------------------------------------------------------------


class TestAuthMiddlewareProtectedPaths:
    """認証が必要なパスへのアクセスを検証する。"""

    def test_protected_endpoint_without_token_returns_401(self):
        """認証必須エンドポイントにトークンなしでアクセスすると 401 を返すこと。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.get("/api/v1/market/ticks/BTC")
        assert response.status_code == 401

    def test_protected_endpoint_with_valid_token_returns_200(self):
        """認証必須エンドポイントに有効なトークンでアクセスすると 200 を返すこと。"""
        auth_service = _make_auth_service_mock(validate_result=True)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        token = _create_test_token()
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

    def test_strategies_endpoint_requires_auth(self):
        """/api/v1/strategies エンドポイントは認証が必要であること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.get("/api/v1/strategies")
        assert response.status_code == 401

    def test_logout_endpoint_requires_auth(self):
        """/auth/logout エンドポイントは認証が必要であること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.post("/api/v1/auth/logout")
        assert response.status_code == 401

    def test_system_health_endpoint_requires_auth(self):
        """/api/v1/system/health エンドポイントは認証が必要であること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.get("/api/v1/system/health")
        assert response.status_code == 401

    def test_cancel_order_endpoint_requires_auth(self):
        """POST エンドポイントも認証が必要であること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.post("/api/v1/orders/123/cancel")
        assert response.status_code == 401


# ---------------------------------------------------------------------------
# 不正トークンテスト
# ---------------------------------------------------------------------------


class TestAuthMiddlewareInvalidTokens:
    """不正なトークンが拒否されることを検証する。"""

    def test_expired_token_returns_401(self):
        """有効期限切れトークンで 401 を返すこと。"""
        auth_service = _make_auth_service_mock(validate_result=False)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        token = _create_expired_token()
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_invalid_signature_token_returns_401(self):
        """不正な署名のトークンで 401 を返すこと。"""
        auth_service = _make_auth_service_mock(validate_result=False)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        token = _create_test_token(secret="wrong-secret-key-for-testing-purpose")
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_malformed_token_returns_401(self):
        """不正形式のトークンで 401 を返すこと。"""
        auth_service = _make_auth_service_mock(validate_result=False)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        )
        assert response.status_code == 401

    def test_empty_bearer_token_returns_401(self):
        """空の Bearer トークンで 401 を返すこと。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": "Bearer "},
        )
        assert response.status_code == 401

    def test_missing_bearer_prefix_returns_401(self):
        """Bearer プレフィックスなしのトークンで 401 を返すこと。"""
        app = _create_test_app()
        client = TestClient(app)
        token = _create_test_token()
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": token},
        )
        assert response.status_code == 401

    def test_wrong_auth_scheme_returns_401(self):
        """Bearer 以外の認証スキームで 401 を返すこと。"""
        app = _create_test_app()
        client = TestClient(app)
        token = _create_test_token()
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Basic {token}"},
        )
        assert response.status_code == 401


# ---------------------------------------------------------------------------
# 401 レスポンス形式テスト
# ---------------------------------------------------------------------------


class TestAuthMiddleware401ResponseFormat:
    """401 レスポンスの形式を検証する。"""

    def test_401_response_is_json(self):
        """401 レスポンスが JSON 形式であること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.get("/api/v1/market/ticks/BTC")
        assert response.headers.get("content-type", "").startswith("application/json")

    def test_401_response_contains_detail(self):
        """401 レスポンスに detail フィールドが含まれること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.get("/api/v1/market/ticks/BTC")
        body = response.json()
        assert "detail" in body

    def test_401_response_detail_is_string(self):
        """401 レスポンスの detail が文字列であること。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.get("/api/v1/market/ticks/BTC")
        body = response.json()
        assert isinstance(body["detail"], str)


# ---------------------------------------------------------------------------
# AuthenticationService 連携テスト
# ---------------------------------------------------------------------------


class TestAuthMiddlewareServiceIntegration:
    """ミドルウェアが AuthenticationService を正しく使用することを検証する。"""

    def test_middleware_calls_validate_token(self):
        """ミドルウェアが AuthenticationService.validate_token を呼び出すこと。"""
        auth_service = _make_auth_service_mock(validate_result=True)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        token = _create_test_token()
        client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Bearer {token}"},
        )
        auth_service.validate_token.assert_called_once_with(token)

    def test_middleware_passes_token_to_validate(self):
        """ミドルウェアがトークン文字列を validate_token に渡すこと。"""
        auth_service = _make_auth_service_mock(validate_result=True)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        token = _create_test_token()
        client.get(
            "/api/v1/strategies",
            headers={"Authorization": f"Bearer {token}"},
        )
        call_args = auth_service.validate_token.call_args
        assert call_args.args[0] == token or call_args.kwargs.get("token") == token

    def test_middleware_rejects_when_service_returns_false(self):
        """AuthenticationService が False を返した場合に 401 を返すこと。"""
        auth_service = _make_auth_service_mock(validate_result=False)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        token = _create_test_token()
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_middleware_allows_when_service_returns_true(self):
        """AuthenticationService が True を返した場合にリクエストが通ること。"""
        auth_service = _make_auth_service_mock(validate_result=True)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        token = _create_test_token()
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

    def test_middleware_does_not_call_service_for_excluded_paths(self):
        """除外パスではサービスの validate_token が呼ばれないこと。"""
        auth_service = _make_auth_service_mock(validate_result=True)
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        client.post("/api/v1/auth/login")
        auth_service.validate_token.assert_not_called()


# ---------------------------------------------------------------------------
# カスタム除外パス設定テスト
# ---------------------------------------------------------------------------


class TestAuthMiddlewareCustomExcludedPaths:
    """カスタム除外パスの設定を検証する。"""

    def test_custom_excluded_paths(self):
        """カスタム除外パスが正しく適用されること。"""
        from src.frameworks.security.middleware import JWTAuthMiddleware

        auth_service = _make_auth_service_mock(validate_result=True)

        app = FastAPI()
        app.add_middleware(
            JWTAuthMiddleware,
            auth_service=auth_service,
            excluded_paths=["/api/v1/auth/login", "/api/v1/custom/public"],
        )

        @app.get("/api/v1/custom/public")
        async def public_endpoint():
            return {"data": "public"}

        @app.get("/api/v1/custom/private")
        async def private_endpoint():
            return {"data": "private"}

        client = TestClient(app)

        # 除外パスはトークンなしでアクセスできる
        response = client.get("/api/v1/custom/public")
        assert response.status_code == 200

        # 除外対象外のパスはトークンなしでアクセスできない
        response = client.get("/api/v1/custom/private")
        assert response.status_code == 401


# ---------------------------------------------------------------------------
# エッジケーステスト
# ---------------------------------------------------------------------------


class TestAuthMiddlewareEdgeCases:
    """エッジケースの振る舞いを検証する。"""

    def test_no_authorization_header_returns_401(self):
        """Authorization ヘッダーがない場合に 401 を返すこと。"""
        app = _create_test_app()
        client = TestClient(app)
        response = client.get("/api/v1/market/ticks/BTC")
        assert response.status_code == 401

    def test_service_exception_returns_401(self):
        """AuthenticationService が例外を送出した場合に 401 を返すこと。"""
        auth_service = AsyncMock()
        auth_service.validate_token = AsyncMock(side_effect=Exception("unexpected error"))
        app = _create_test_app(auth_service=auth_service)
        client = TestClient(app)
        token = _create_test_token()
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

    def test_multiple_spaces_in_authorization_header_returns_401(self):
        """Authorization ヘッダーに余分なスペースがある場合に 401 を返すこと。"""
        app = _create_test_app()
        client = TestClient(app)
        token = _create_test_token()
        response = client.get(
            "/api/v1/market/ticks/BTC",
            headers={"Authorization": f"Bearer  {token}"},
        )
        assert response.status_code == 401

    def test_login_path_matching_is_not_prefix_based(self):
        """除外パスがプレフィックスマッチではなく完全マッチであること。"""
        app = _create_test_app()
        client = TestClient(app)

        # /auth/login/extra のようなパスは除外対象ではない
        # (存在しないエンドポイントなので 404 だが、認証チェックは通る前に 401 になるべき)
        # ただし、ミドルウェアは /auth/login を含むパスを除外するかの確認
        from src.frameworks.security.middleware import JWTAuthMiddleware

        auth_service = _make_auth_service_mock(validate_result=True)

        test_app = FastAPI()
        test_app.add_middleware(
            JWTAuthMiddleware,
            auth_service=auth_service,
            excluded_paths=["/api/v1/auth/login"],
        )

        @test_app.get("/api/v1/auth/login/extra")
        async def login_extra():
            return {"data": "should require auth"}

        test_client = TestClient(test_app)
        response = test_client.get("/api/v1/auth/login/extra")
        # /auth/login/extra は /auth/login とは異なるので認証が必要
        assert response.status_code == 401
