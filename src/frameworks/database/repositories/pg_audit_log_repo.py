"""
PostgreSQL 監査ログ Repository 実装。

audit_logs テーブルへの書き込みと期間指定の読み取りを
asyncpg コネクションプール経由で行う。
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from src.use_cases.interfaces.repositories import AuditLogRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgAuditLogRepository(AuditLogRepository):
    """asyncpg ベースの AuditLogRepository 実装。"""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    async def save(
        self, action: str, user: str, result: str, details: dict
    ) -> None:
        """監査ログを audit_logs テーブルに INSERT する。"""
        sql = (
            "INSERT INTO audit_logs "
            "(log_id, action, user_id, result, details) "
            "VALUES ($1, $2, $3, $4, $5)"
        )
        log_id = str(uuid.uuid4())
        details_json = json.dumps(details) if details else None

        async with self._pool.acquire() as conn:
            await conn.execute(sql, log_id, action, user, result, details_json)

    # ------------------------------------------------------------------
    # get_logs
    # ------------------------------------------------------------------
    async def get_logs(
        self, start: datetime, end: datetime
    ) -> list[Any]:
        """指定期間の監査ログ一覧を取得する。"""
        sql = (
            "SELECT log_id, action, user_id, result, details, created_at "
            "FROM audit_logs "
            "WHERE created_at >= $1 AND created_at <= $2 "
            "ORDER BY created_at DESC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, start, end)

        return [dict(row) for row in rows]
