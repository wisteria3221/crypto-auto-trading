"""
FastAPI 認証ミドルウェア。

全エンドポイント（/auth/login を除く）に JWT 検証を適用し、
不正トークンや期限切れの場合は 401 Unauthorized を返す。

AuthenticationService インターフェースに委譲してトークン検証を行い、
ミドルウェア層ではトークン抽出・検証結果に応じたレスポンス生成のみを担当する。
"""
from __future__ import annotations

from typing import Sequence

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from src.use_cases.interfaces.authentication_service import AuthenticationService

# ---------------------------------------------------------------------------
# デフォルト除外パス
# ---------------------------------------------------------------------------
_DEFAULT_EXCLUDED_PATHS: list[str] = [
    "/api/v1/auth/login",
]


class JWTAuthMiddleware(BaseHTTPMiddleware):
    """
    JWT ベースの認証ミドルウェア。

    全リクエストに対して Authorization ヘッダーの Bearer トークンを検証し、
    無効な場合は 401 Unauthorized レスポンスを返す。

    除外パスに一致するリクエストは検証をスキップする。

    Args:
        app: ASGI アプリケーション。
        auth_service: AuthenticationService インスタンス（トークン検証に使用）。
        excluded_paths: 認証をスキップするパスのリスト。
                        指定しない場合は /api/v1/auth/login のみがスキップされる。
    """

    def __init__(
        self,
        app: object,
        auth_service: AuthenticationService,
        excluded_paths: Sequence[str] | None = None,
    ) -> None:
        super().__init__(app)
        self._auth_service = auth_service
        self._excluded_paths: list[str] = (
            list(excluded_paths) if excluded_paths is not None else list(_DEFAULT_EXCLUDED_PATHS)
        )

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        """
        リクエストを処理し、認証を適用する。

        Args:
            request: 受信リクエスト。
            call_next: 次のミドルウェアまたはルートハンドラ。

        Returns:
            正常時はルートハンドラの Response、認証失敗時は 401 JSONResponse。
        """
        # 除外パスチェック（完全一致）
        if request.url.path in self._excluded_paths:
            return await call_next(request)

        # Authorization ヘッダーからトークンを抽出
        token = self._extract_bearer_token(request)
        if token is None:
            return self._unauthorized_response("認証トークンが提供されていません。")

        # AuthenticationService でトークンを検証
        try:
            is_valid = await self._auth_service.validate_token(token)
        except Exception:
            return self._unauthorized_response("トークンの検証中にエラーが発生しました。")

        if not is_valid:
            return self._unauthorized_response("トークンが無効または期限切れです。")

        return await call_next(request)

    @staticmethod
    def _extract_bearer_token(request: Request) -> str | None:
        """
        Authorization ヘッダーから Bearer トークンを抽出する。

        Args:
            request: 受信リクエスト。

        Returns:
            トークン文字列。ヘッダーがない、形式が不正、
            またはトークンが空の場合は None。
        """
        auth_header = request.headers.get("authorization")
        if not auth_header:
            return None

        parts = auth_header.split(" ")
        if len(parts) != 2:
            return None

        scheme, token = parts
        if scheme.lower() != "bearer":
            return None

        if not token or not token.strip():
            return None

        return token

    @staticmethod
    def _unauthorized_response(detail: str) -> JSONResponse:
        """
        401 Unauthorized レスポンスを生成する。

        Args:
            detail: エラー詳細メッセージ。

        Returns:
            JSON 形式の 401 レスポンス。
        """
        return JSONResponse(
            status_code=401,
            content={"detail": detail},
        )
