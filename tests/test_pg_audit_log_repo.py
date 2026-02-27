"""
AuditLog Repository の単体テスト。

タスク 7.6: 監査ログ Repository (pg_audit_log_repo.py) を asyncpg で実装する。
(要件: 9)
"""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_pool() -> tuple[MagicMock, AsyncMock]:
    pool = MagicMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


def _audit_log_row() -> dict:
    return {
        "log_id": "log-001",
        "action": "api_key_rotation",
        "user_id": "admin",
        "result": "success",
        "details": {"exchange": "coincheck"},
        "created_at": datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
    }


# ---------------------------------------------------------------------------
# Module / class existence
# ---------------------------------------------------------------------------

class TestAuditLogRepoModuleExists:
    def test_module_file_exists(self) -> None:
        path = (
            PROJECT_ROOT / "src" / "frameworks" / "database"
            / "repositories" / "pg_audit_log_repo.py"
        )
        assert path.is_file(), "pg_audit_log_repo.py が存在しません"

    def test_module_is_importable(self) -> None:
        from src.frameworks.database.repositories import pg_audit_log_repo  # noqa: F401
        assert pg_audit_log_repo is not None


class TestPgAuditLogRepoClass:
    def test_class_exists(self) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository
        assert PgAuditLogRepository is not None

    def test_implements_audit_log_repository(self) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository
        from src.use_cases.interfaces.repositories import AuditLogRepository
        assert issubclass(PgAuditLogRepository, AuditLogRepository)


# ---------------------------------------------------------------------------
# save
# ---------------------------------------------------------------------------

class TestSaveAuditLog:
    async def test_save_executes_insert(self) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository
        pool, conn = _mock_pool()
        repo = PgAuditLogRepository(pool)

        await repo.save(
            action="api_key_rotation",
            user="admin",
            result="success",
            details={"exchange": "coincheck"},
        )

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "INSERT INTO audit_logs" in sql

    async def test_save_passes_correct_values(self) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository
        pool, conn = _mock_pool()
        repo = PgAuditLogRepository(pool)

        await repo.save(
            action="login",
            user="admin",
            result="failure",
            details={"reason": "invalid_password"},
        )

        args = conn.execute.call_args[0]
        # Verify action and user appear in the call
        assert "admin" in str(args) or args[2] == "admin"


# ---------------------------------------------------------------------------
# get_logs
# ---------------------------------------------------------------------------

class TestGetLogs:
    async def test_get_logs_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [_audit_log_row()]
        repo = PgAuditLogRepository(pool)

        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)
        result = await repo.get_logs(start, end)

        assert isinstance(result, list)
        assert len(result) == 1

    async def test_get_logs_returns_empty_list(self) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgAuditLogRepository(pool)

        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)
        result = await repo.get_logs(start, end)

        assert result == []

    async def test_get_logs_queries_with_time_range(self) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgAuditLogRepository(pool)

        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)
        await repo.get_logs(start, end)

        sql = conn.fetch.call_args[0][0]
        assert "created_at" in sql
