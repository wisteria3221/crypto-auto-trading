"""
認証 API コントローラー (タスク 18.2)。

FastAPI ルーターとして認証エンドポイントを実装する。

エンドポイント:
- POST /auth/login         -> AuthTokenResponse
- POST /auth/logout        -> None (204)
- POST /auth/rotate-key/{exchange_id} -> None (200)
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel

from src.adapters.controllers.response_models import AuthTokenResponse
from src.domain.exceptions.domain_exceptions import AuthenticationFailedError


# ---------------------------------------------------------------------------
# リクエストモデル
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    """ログインリクエストモデル。"""

    username: str
    password: str


class RotateKeyRequest(BaseModel):
    """APIキーローテーションリクエストモデル。"""

    api_key: str
    api_secret: str


# ---------------------------------------------------------------------------
# ルーターファクトリ
# ---------------------------------------------------------------------------


def _extract_bearer_token(authorization: str | None) -> str:
    """Authorization ヘッダーから Bearer トークンを抽出する。"""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="認証トークンが提供されていません。",
        )
    parts = authorization.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="不正な Authorization ヘッダー形式です。",
        )
    return parts[1]


def create_auth_router(
    auth_service: Any,
    security_use_case: Any,
) -> APIRouter:
    """
    認証ルーターを生成する。

    Args:
        auth_service: AuthenticationService インスタンス。
        security_use_case: ManageSecurityUseCase インスタンス。

    Returns:
        認証エンドポイントを持つ APIRouter。
    """
    router = APIRouter(prefix="/auth", tags=["認証"])

    @router.post("/login", response_model=AuthTokenResponse)
    async def login(request: LoginRequest) -> AuthTokenResponse:
        """
        ユーザー認証を行い、JWT トークンペアを発行する。

        Args:
            request: ユーザー名とパスワードを含むログインリクエスト。

        Returns:
            アクセストークンとリフレッシュトークンを含むレスポンス。

        Raises:
            HTTPException 401: 認証失敗の場合。
        """
        try:
            tokens = await auth_service.authenticate({
                "username": request.username,
                "password": request.password,
            })
        except AuthenticationFailedError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(e),
            ) from e

        return AuthTokenResponse(
            access_token=tokens["access_token"],
            refresh_token=tokens["refresh_token"],
            token_type="bearer",
        )

    @router.post("/logout", status_code=status.HTTP_200_OK)
    async def logout(
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> dict:
        """
        JWT トークンを無効化する（ログアウト）。

        Args:
            authorization: Authorization ヘッダー (Bearer トークン)。

        Returns:
            成功メッセージを含む辞書。

        Raises:
            HTTPException 401: トークンが提供されていない場合。
        """
        token = _extract_bearer_token(authorization)
        await auth_service.revoke_token(token)
        return {"message": "ログアウトしました。"}

    @router.post("/rotate-key/{exchange_id}", status_code=status.HTTP_200_OK)
    async def rotate_key(
        exchange_id: str,
        request: RotateKeyRequest,
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> dict:
        """
        取引所 API キーをローテーションする。

        Args:
            exchange_id: 取引所識別子。
            request: 新しい API キーと秘密鍵を含むリクエスト。
            authorization: Authorization ヘッダー (Bearer トークン)。

        Returns:
            成功メッセージを含む辞書。

        Raises:
            HTTPException 401: トークンが提供されていない場合。
        """
        _extract_bearer_token(authorization)
        await security_use_case.rotate_api_key(
            exchange_id=exchange_id,
            new_key=request.api_key,
            new_secret=request.api_secret,
        )
        return {"message": f"取引所 '{exchange_id}' の API キーをローテーションしました。"}

    return router
