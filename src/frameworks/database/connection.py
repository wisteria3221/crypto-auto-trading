"""
DB 接続管理モジュール。

asyncpg コネクションプールの作成、ヘルスチェック、
グレースフルシャットダウン時のプールクローズを提供する。
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import asyncpg

if TYPE_CHECKING:
    from src.config.settings import Settings

logger = logging.getLogger(__name__)


class DatabaseConnectionManager:
    """
    asyncpg コネクションプールのライフサイクルを管理するクラス。

    コネクションプールの作成、ヘルスチェック（SELECT 1）、
    グレースフルシャットダウン時のプールクローズを提供する。
    async context manager プロトコルにも対応する。

    Args:
        database_url: PostgreSQL 接続 URL。
        min_size: プールの最小コネクション数（デフォルト: 2）。
        max_size: プールの最大コネクション数（デフォルト: 10）。
        command_timeout: コマンドのタイムアウト秒数（デフォルト: 60.0）。
    """

    def __init__(
        self,
        database_url: str,
        *,
        min_size: int = 2,
        max_size: int = 10,
        command_timeout: float = 60.0,
    ) -> None:
        self._database_url = database_url
        self._min_size = min_size
        self._max_size = max_size
        self._command_timeout = command_timeout
        self._pool: asyncpg.Pool | None = None

    async def create_pool(self) -> asyncpg.Pool:
        """
        asyncpg コネクションプールを作成する。

        既にプールが作成済みの場合は、再作成せずに既存のプールを返す。

        Returns:
            作成された asyncpg.Pool インスタンス。

        Raises:
            OSError: データベースへの接続に失敗した場合。
        """
        if self._pool is not None:
            return self._pool

        logger.info(
            "DB コネクションプールを作成します (min_size=%d, max_size=%d)",
            self._min_size,
            self._max_size,
        )
        self._pool = await asyncpg.create_pool(
            self._database_url,
            min_size=self._min_size,
            max_size=self._max_size,
            command_timeout=self._command_timeout,
        )
        logger.info("DB コネクションプールの作成が完了しました")
        return self._pool

    async def close_pool(self) -> None:
        """
        コネクションプールをグレースフルにクローズする。

        プールが未作成の場合は何もしない。
        """
        if self._pool is None:
            return

        logger.info("DB コネクションプールをクローズします")
        await self._pool.close()
        self._pool = None
        logger.info("DB コネクションプールのクローズが完了しました")

    async def health_check(self) -> bool:
        """
        データベースへのヘルスチェックを実行する。

        SELECT 1 クエリを発行し、データベースが応答可能かどうかを確認する。

        Returns:
            True: ヘルスチェック成功、False: 失敗またはプール未作成。
        """
        if self._pool is None:
            return False

        try:
            async with self._pool.acquire() as conn:
                result = await conn.fetchval("SELECT 1")
                return result == 1
        except Exception:
            logger.exception("DB ヘルスチェックが失敗しました")
            return False

    @property
    def pool(self) -> asyncpg.Pool | None:
        """現在のコネクションプールインスタンスを返す。"""
        return self._pool

    @property
    def is_connected(self) -> bool:
        """コネクションプールが作成済みかどうかを返す。"""
        return self._pool is not None

    async def __aenter__(self) -> DatabaseConnectionManager:
        """async context manager のエントリポイント。プールを作成する。"""
        await self.create_pool()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:  # type: ignore[no-untyped-def]
        """async context manager の終了処理。プールをクローズする。"""
        await self.close_pool()


def create_from_settings(settings: Settings) -> DatabaseConnectionManager:
    """
    Settings クラスから DatabaseConnectionManager を生成するファクトリ関数。

    Args:
        settings: アプリケーション設定。

    Returns:
        DatabaseConnectionManager インスタンス。
    """
    return DatabaseConnectionManager(database_url=settings.database_url)
