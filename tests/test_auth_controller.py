"""
タスク 18.2: 認証APIエンドポイントのテスト。

POST /api/v1/auth/login, /api/v1/auth/logout, /api/v1/auth/rotate-key/{exchange_id}
エンドポイントの動作を検証する。
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def mock_auth_service():
    """モック認証サービス。"""
    service = AsyncMock()
    service.authenticate = AsyncMock(return_value={
        "access_token": "access-token-value",
        "refresh_token": "refresh-token-value",
    })
    service.validate_token = AsyncMock(return_value=True)
    service.revoke_token = AsyncMock()
    return service


@pytest.fixture
def mock_security_use_case():
    """モックセキュリティユースケース。"""
    uc = AsyncMock()
    uc.rotate_api_key = AsyncMock()
    return uc


@pytest.fixture
def app_with_auth(mock_auth_service, mock_security_use_case):
    """認証コントローラーを持つ FastAPI アプリケーション。"""
    from src.adapters.controllers.auth_controller import create_auth_router

    app = FastAPI()
    router = create_auth_router(
        auth_service=mock_auth_service,
        security_use_case=mock_security_use_case,
    )
    app.include_router(router, prefix="/api/v1")
    return app


@pytest.fixture
def client(app_with_auth):
    """テストクライアント。"""
    return TestClient(app_with_auth)


class TestLoginEndpoint:
    """POST /api/v1/auth/login のテスト。"""

    def test_login_success_returns_200(self, client, mock_auth_service):
        """正常なログインで 200 と JWT トークンペアを返す。"""
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "secret"},
        )
        assert response.status_code == 200

    def test_login_success_returns_tokens(self, client, mock_auth_service):
        """正常なログインでアクセストークンとリフレッシュトークンを返す。"""
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "secret"},
        )
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    def test_login_calls_auth_service(self, client, mock_auth_service):
        """ログインが AuthenticationService.authenticate を呼び出す。"""
        client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "secret"},
        )
        mock_auth_service.authenticate.assert_called_once()

    def test_login_failure_returns_401(self, client, mock_auth_service):
        """認証失敗で 401 を返す。"""
        from src.domain.exceptions.domain_exceptions import AuthenticationFailedError

        mock_auth_service.authenticate.side_effect = AuthenticationFailedError("認証失敗")
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrong"},
        )
        assert response.status_code == 401

    def test_login_missing_fields_returns_422(self, client):
        """必須フィールドが欠如した場合に 422 を返す。"""
        response = client.post("/api/v1/auth/login", json={})
        assert response.status_code == 422


class TestLogoutEndpoint:
    """POST /api/v1/auth/logout のテスト。"""

    def test_logout_with_valid_token_returns_200(self, client, mock_auth_service):
        """有効なトークンでログアウトすると 200 を返す。"""
        response = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": "Bearer valid-token"},
        )
        assert response.status_code == 200

    def test_logout_calls_revoke_token(self, client, mock_auth_service):
        """ログアウトが AuthenticationService.revoke_token を呼び出す。"""
        client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": "Bearer valid-token"},
        )
        mock_auth_service.revoke_token.assert_called_once_with("valid-token")

    def test_logout_without_token_returns_401(self, client):
        """トークンなしのログアウトで 401 を返す。"""
        response = client.post("/api/v1/auth/logout")
        assert response.status_code == 401


class TestRotateKeyEndpoint:
    """POST /api/v1/auth/rotate-key/{exchange_id} のテスト。"""

    def test_rotate_key_returns_200(self, client, mock_auth_service, mock_security_use_case):
        """正常なキーローテーションで 200 を返す。"""
        response = client.post(
            "/api/v1/auth/rotate-key/coincheck",
            json={"api_key": "new-key", "api_secret": "new-secret"},
            headers={"Authorization": "Bearer valid-token"},
        )
        assert response.status_code == 200

    def test_rotate_key_calls_security_use_case(
        self, client, mock_auth_service, mock_security_use_case
    ):
        """キーローテーションが ManageSecurityUseCase.rotate_api_key を呼び出す。"""
        client.post(
            "/api/v1/auth/rotate-key/coincheck",
            json={"api_key": "new-key", "api_secret": "new-secret"},
            headers={"Authorization": "Bearer valid-token"},
        )
        mock_security_use_case.rotate_api_key.assert_called_once_with(
            exchange_id="coincheck",
            new_key="new-key",
            new_secret="new-secret",
        )

    def test_rotate_key_without_token_returns_401(self, client):
        """トークンなしのキーローテーションで 401 を返す。"""
        response = client.post(
            "/api/v1/auth/rotate-key/coincheck",
            json={"api_key": "new-key", "api_secret": "new-secret"},
        )
        assert response.status_code == 401
