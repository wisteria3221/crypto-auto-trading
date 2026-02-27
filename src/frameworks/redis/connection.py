"""
Redis 接続管理モジュール。

redis.asyncio を用いた接続プール作成、ヘルスチェック（PING）、
グレースフルシャットダウン時のクライアントクローズを提供する。
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import redis.asyncio as redis_asyncio

if TYPE_CHECKING:
    from redis.asyncio import Redis

    from src.config.settings import Settings

logger = logging.getLogger(__name__)


class RedisConnectionManager:
    """
    redis.asyncio クライアントのライフサイクルを管理するクラス。

    接続プール付き Redis クライアントの作成、ヘルスチェック（PING コマンド）、
    グレースフルシャットダウン時のクライアントクローズを提供する。
    async context manager プロトコルにも対応する。

    Args:
        redis_url: Redis 接続 URL。
        max_connections: コネクションプールの最大接続数（デフォルト: 10）。
        socket_timeout: ソケットのタイムアウト秒数（デフォルト: 5.0）。
        socket_connect_timeout: ソケット接続のタイムアウト秒数（デフォルト: 5.0）。
    """

    def __init__(
        self,
        redis_url: str,
        *,
        max_connections: int = 10,
        socket_timeout: float = 5.0,
        socket_connect_timeout: float = 5.0,
    ) -> None:
        self._redis_url = redis_url
        self._max_connections = max_connections
        self._socket_timeout = socket_timeout
        self._socket_connect_timeout = socket_connect_timeout
        self._client: Redis | None = None

    async def connect(self) -> Redis:
        """
        Redis クライアントを作成し、接続を確立する。

        redis.asyncio.from_url を用いて接続プール付きクライアントを作成し、
        PING コマンドで接続確認を行う。
        既にクライアントが作成済みの場合は、再作成せずに既存のクライアントを返す。

        Returns:
            作成された Redis クライアントインスタンス。

        Raises:
            ConnectionError: Redis への接続に失敗した場合。
        """
        if self._client is not None:
            return self._client

        logger.info(
            "Redis クライアントを作成します (max_connections=%d)",
            self._max_connections,
        )
        client = redis_asyncio.from_url(
            self._redis_url,
            max_connections=self._max_connections,
            socket_timeout=self._socket_timeout,
            socket_connect_timeout=self._socket_connect_timeout,
            decode_responses=True,
        )
        try:
            await client.ping()
        except Exception:
            await client.aclose()
            raise
        self._client = client
        logger.info("Redis クライアントの作成が完了しました")
        return self._client

    async def close(self) -> None:
        """
        Redis クライアントをグレースフルにクローズする。

        クライアントが未作成の場合は何もしない。
        """
        if self._client is None:
            return

        logger.info("Redis クライアントをクローズします")
        await self._client.aclose()
        self._client = None
        logger.info("Redis クライアントのクローズが完了しました")

    async def health_check(self) -> bool:
        """
        Redis へのヘルスチェックを実行する。

        PING コマンドを発行し、Redis が応答可能かどうかを確認する。

        Returns:
            True: ヘルスチェック成功、False: 失敗またはクライアント未作成。
        """
        if self._client is None:
            return False

        try:
            result = await self._client.ping()
            return bool(result)
        except Exception:
            logger.exception("Redis ヘルスチェックが失敗しました")
            return False

    @property
    def client(self) -> Redis | None:
        """現在の Redis クライアントインスタンスを返す。"""
        return self._client

    @property
    def is_connected(self) -> bool:
        """Redis クライアントが作成済みかどうかを返す。"""
        return self._client is not None

    async def __aenter__(self) -> RedisConnectionManager:
        """async context manager のエントリポイント。クライアントを接続する。"""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:  # type: ignore[no-untyped-def]
        """async context manager の終了処理。クライアントをクローズする。"""
        await self.close()


def create_from_settings(settings: Settings) -> RedisConnectionManager:
    """
    Settings クラスから RedisConnectionManager を生成するファクトリ関数。

    Args:
        settings: アプリケーション設定。

    Returns:
        RedisConnectionManager インスタンス。
    """
    return RedisConnectionManager(redis_url=settings.redis_url)
