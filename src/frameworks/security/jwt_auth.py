"""
JWT 認証サービス実装。

AuthenticationService インターフェースを実装し、PyJWT ライブラリを使用した
HS256 方式での JWT トークン発行・検証・取り消しを提供する。

アクセストークン（1時間有効）とリフレッシュトークン（7日有効）を発行し、
Redis を用いたトークンブラックリスト管理と認証失敗回数の追跡を行う。
5回連続認証失敗でアカウントを30分間ロックする。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import jwt

from src.domain.exceptions.domain_exceptions import AuthenticationFailedError
from src.use_cases.interfaces.authentication_service import AuthenticationService

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------
_MAX_FAILED_ATTEMPTS = 5
_LOCK_DURATION_SECONDS = 1800  # 30分
_FAILURE_COUNTER_TTL_SECONDS = 1800  # 30分


class JWTAuthenticationService(AuthenticationService):
    """
    JWT ベースの認証サービス実装。

    HS256 署名アルゴリズムを使用し、アクセストークン（短期）と
    リフレッシュトークン（長期）のペアを発行する。

    認証失敗の追跡は Redis で管理し、閾値（5回）超過時に
    アカウントを30分間ロックする。

    トークンの取り消しは Redis ブラックリストで管理し、
    残り有効期限を TTL として設定する。

    Args:
        settings: JWT 設定値を持つオブジェクト（jwt_secret, jwt_algorithm,
                  jwt_access_token_expire_minutes, jwt_refresh_token_expire_days）。
        redis_client: Redis クライアントインスタンス（ブラックリスト・失敗カウンター管理用）。
        credential_validator: ユーザー名とパスワードを受け取り、認証成否を返すコールバック。
                              指定しない場合はすべての認証を拒否する。
    """

    def __init__(
        self,
        settings: Any,
        redis_client: Any,
        credential_validator: Callable[[str, str], bool] | None = None,
    ) -> None:
        self._secret: str = settings.jwt_secret
        self._algorithm: str = getattr(settings, "jwt_algorithm", "HS256")
        self._access_token_expire_minutes: int = getattr(
            settings, "jwt_access_token_expire_minutes", 60
        )
        self._refresh_token_expire_days: int = getattr(
            settings, "jwt_refresh_token_expire_days", 7
        )
        self._redis_client = redis_client
        self._credential_validator = credential_validator or (lambda u, p: False)

    # ------------------------------------------------------------------
    # AuthenticationService インターフェース実装
    # ------------------------------------------------------------------

    async def authenticate(self, credentials: dict[str, str]) -> dict[str, str]:
        """
        資格情報を検証し、JWT トークンペアを発行する。

        Args:
            credentials: username と password を含む辞書。

        Returns:
            access_token と refresh_token を含む辞書。

        Raises:
            AuthenticationFailedError: 資格情報が不正、またはアカウントがロック中の場合。
        """
        username = credentials.get("username", "")
        password = credentials.get("password", "")

        if not username or not password:
            raise AuthenticationFailedError("ユーザー名とパスワードは必須です。")

        # アカウントロック状態を確認
        lock_key = f"auth:lock:{username}"
        is_locked = await self._redis_client.exists(lock_key)
        if is_locked:
            raise AuthenticationFailedError(
                f"アカウント '{username}' はロック中です。しばらく経ってから再試行してください。"
            )

        # 資格情報の検証
        if not self._credential_validator(username, password):
            await self._record_failure(username)
            raise AuthenticationFailedError("ユーザー名またはパスワードが正しくありません。")

        # 認証成功: 失敗カウンターをリセット
        failure_key = f"auth:failures:{username}"
        await self._redis_client.delete(failure_key)

        # トークンペア発行
        now = datetime.now(tz=timezone.utc)
        access_token = self._create_token(
            subject=username,
            token_type="access",
            issued_at=now,
            expires_delta=timedelta(minutes=self._access_token_expire_minutes),
        )
        refresh_token = self._create_token(
            subject=username,
            token_type="refresh",
            issued_at=now,
            expires_delta=timedelta(days=self._refresh_token_expire_days),
        )

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
        }

    async def validate_token(self, token: str) -> bool:
        """
        JWT トークンの有効性を検証する。

        署名・有効期限・ブラックリストを確認する。

        Args:
            token: 検証対象の JWT トークン文字列。

        Returns:
            True: トークンが有効、False: トークンが無効。
        """
        if not token:
            return False

        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
            )
        except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
            return False

        # ブラックリストチェック
        jti = payload.get("jti", "")
        if jti:
            blacklist_key = f"auth:blacklist:{jti}"
            is_revoked = await self._redis_client.exists(blacklist_key)
            if is_revoked:
                return False

        return True

    async def revoke_token(self, token: str) -> None:
        """
        JWT トークンを取り消す（ブラックリストに登録）。

        トークンの残り有効期限を TTL として Redis に登録する。
        無効なトークンや有効期限切れトークンの取り消しはエラーにならない（べき等）。

        Args:
            token: 取り消し対象の JWT トークン文字列。
        """
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                options={"verify_exp": False},
            )
        except jwt.InvalidTokenError:
            # 不正なトークンは無視（べき等）
            return

        jti = payload.get("jti", "")
        if not jti:
            return

        # 残り有効期限を計算
        exp = payload.get("exp", 0)
        now = datetime.now(tz=timezone.utc)
        remaining = int(exp - now.timestamp())

        if remaining <= 0:
            # 既に有効期限切れのトークンはブラックリスト登録不要
            return

        blacklist_key = f"auth:blacklist:{jti}"
        await self._redis_client.setex(blacklist_key, remaining, "revoked")

    # ------------------------------------------------------------------
    # 内部メソッド
    # ------------------------------------------------------------------

    def _create_token(
        self,
        subject: str,
        token_type: str,
        issued_at: datetime,
        expires_delta: timedelta,
    ) -> str:
        """
        JWT トークンを生成する。

        Args:
            subject: トークンの subject（ユーザー名）。
            token_type: トークンタイプ（"access" または "refresh"）。
            issued_at: トークン発行日時。
            expires_delta: 有効期限までの期間。

        Returns:
            エンコードされた JWT トークン文字列。
        """
        payload = {
            "sub": subject,
            "type": token_type,
            "jti": str(uuid.uuid4()),
            "iat": issued_at,
            "exp": issued_at + expires_delta,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    async def _record_failure(self, username: str) -> None:
        """
        認証失敗をカウントし、閾値超過時にアカウントをロックする。

        Args:
            username: 認証に失敗したユーザー名。

        Raises:
            AuthenticationFailedError: 5回連続失敗でアカウントがロックされた場合。
        """
        failure_key = f"auth:failures:{username}"
        count = await self._redis_client.incr(failure_key)

        # 初回失敗時に TTL を設定
        if count == 1:
            await self._redis_client.expire(failure_key, _FAILURE_COUNTER_TTL_SECONDS)

        if count >= _MAX_FAILED_ATTEMPTS:
            # アカウントロック
            lock_key = f"auth:lock:{username}"
            await self._redis_client.setex(lock_key, _LOCK_DURATION_SECONDS, "locked")
            raise AuthenticationFailedError(
                f"アカウント '{username}' は認証失敗が{_MAX_FAILED_ATTEMPTS}回に達したためロックされました。"
                f"{_LOCK_DURATION_SECONDS // 60}分後に再試行してください。"
            )


def create_from_settings(
    settings: Any,
    redis_client: Any,
    credential_validator: Callable[[str, str], bool] | None = None,
) -> JWTAuthenticationService:
    """
    Settings と Redis クライアントから JWTAuthenticationService を生成するファクトリ関数。

    Args:
        settings: JWT 設定値を持つオブジェクト。
        redis_client: Redis クライアントインスタンス。
        credential_validator: 資格情報検証コールバック（省略可）。

    Returns:
        JWTAuthenticationService インスタンス。
    """
    return JWTAuthenticationService(
        settings=settings,
        redis_client=redis_client,
        credential_validator=credential_validator,
    )
