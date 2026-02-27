"""
RiskRule Repository の単体テスト。

タスク 7.6: リスクルール Repository (pg_risk_rule_repo.py) を asyncpg で実装する。
(要件: 5)
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.risk import RiskRule
from src.domain.value_objects.risk_types import RiskRuleType, RiskScope

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_rule(rule_id: str = "rule-001") -> RiskRule:
    return RiskRule(
        rule_id=rule_id,
        rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
        scope=RiskScope.GLOBAL,
        currency_pair=None,
        exchange_id=None,
        threshold=Decimal("5000.0"),
        is_active=True,
    )


def _mock_pool() -> tuple[MagicMock, AsyncMock]:
    pool = MagicMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


def _rule_row(rule_id: str = "rule-001", is_active: bool = True) -> dict:
    return {
        "rule_id": rule_id,
        "rule_type": "daily_loss_limit",
        "scope": "global",
        "base_currency": None,
        "quote_currency": None,
        "exchange_id": None,
        "threshold": Decimal("5000.0"),
        "is_active": is_active,
    }


# ---------------------------------------------------------------------------
# Module / class existence
# ---------------------------------------------------------------------------

class TestRiskRuleRepoModuleExists:
    def test_module_file_exists(self) -> None:
        path = (
            PROJECT_ROOT / "src" / "frameworks" / "database"
            / "repositories" / "pg_risk_rule_repo.py"
        )
        assert path.is_file(), "pg_risk_rule_repo.py が存在しません"

    def test_module_is_importable(self) -> None:
        from src.frameworks.database.repositories import pg_risk_rule_repo  # noqa: F401
        assert pg_risk_rule_repo is not None


class TestPgRiskRuleRepoClass:
    def test_class_exists(self) -> None:
        from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository
        assert PgRiskRuleRepository is not None

    def test_implements_risk_rule_repository(self) -> None:
        from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository
        from src.use_cases.interfaces.repositories import RiskRuleRepository
        assert issubclass(PgRiskRuleRepository, RiskRuleRepository)


# ---------------------------------------------------------------------------
# get_active_rules
# ---------------------------------------------------------------------------

class TestGetActiveRules:
    async def test_get_active_rules_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [_rule_row()]
        repo = PgRiskRuleRepository(pool)

        result = await repo.get_active_rules()

        assert isinstance(result, list)
        assert len(result) == 1
        assert isinstance(result[0], RiskRule)
        assert result[0].is_active is True

    async def test_get_active_rules_filters_by_active(self) -> None:
        from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgRiskRuleRepository(pool)

        await repo.get_active_rules()

        sql = conn.fetch.call_args[0][0]
        assert "is_active" in sql


# ---------------------------------------------------------------------------
# save
# ---------------------------------------------------------------------------

class TestSaveRiskRule:
    async def test_save_executes_insert(self) -> None:
        from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository
        pool, conn = _mock_pool()
        repo = PgRiskRuleRepository(pool)

        await repo.save(_make_rule())

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "INSERT" in sql


# ---------------------------------------------------------------------------
# update
# ---------------------------------------------------------------------------

class TestUpdateRiskRule:
    async def test_update_executes_update(self) -> None:
        from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository
        pool, conn = _mock_pool()
        repo = PgRiskRuleRepository(pool)

        await repo.update(_make_rule())

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "UPDATE" in sql
