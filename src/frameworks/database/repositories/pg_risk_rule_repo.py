"""
PostgreSQL リスクルール Repository 実装。

risk_rules テーブル (暫定: config_changes ベース) への
CRUD 操作を asyncpg コネクションプール経由で行う。
"""

from __future__ import annotations

import json
import logging
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.risk import RiskRule
from src.domain.value_objects.risk_types import RiskRuleType, RiskScope
from src.use_cases.interfaces.repositories import RiskRuleRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgRiskRuleRepository(RiskRuleRepository):
    """asyncpg ベースの RiskRuleRepository 実装。"""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # get_active_rules
    # ------------------------------------------------------------------
    async def get_active_rules(self) -> list[RiskRule]:
        """アクティブなリスクルール一覧を取得する。"""
        sql = (
            "SELECT rule_id, rule_type, scope, base_currency, quote_currency, "
            "exchange_id, threshold, is_active "
            "FROM risk_rules "
            "WHERE is_active = true "
            "ORDER BY rule_id"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql)

        return [self._row_to_rule(row) for row in rows]

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    async def save(self, rule: RiskRule) -> None:
        """リスクルールを INSERT する。"""
        sql = (
            "INSERT INTO risk_rules "
            "(rule_id, rule_type, scope, base_currency, quote_currency, "
            "exchange_id, threshold, is_active) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8)"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                rule.rule_id,
                rule.rule_type.value,
                rule.scope.value,
                rule.currency_pair.base if rule.currency_pair else None,
                rule.currency_pair.quote if rule.currency_pair else None,
                rule.exchange_id,
                rule.threshold,
                rule.is_active,
            )

    # ------------------------------------------------------------------
    # update
    # ------------------------------------------------------------------
    async def update(self, rule: RiskRule) -> None:
        """リスクルールを UPDATE する。"""
        sql = (
            "UPDATE risk_rules SET "
            "rule_type = $2, scope = $3, threshold = $4, is_active = $5 "
            "WHERE rule_id = $1"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                rule.rule_id,
                rule.rule_type.value,
                rule.scope.value,
                rule.threshold,
                rule.is_active,
            )

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_rule(row: dict) -> RiskRule:
        currency_pair = None
        if row.get("base_currency") and row.get("quote_currency"):
            currency_pair = CurrencyPair(
                base=row["base_currency"],
                quote=row["quote_currency"],
                exchange_id=row.get("exchange_id", ""),
            )

        return RiskRule(
            rule_id=str(row["rule_id"]),
            rule_type=RiskRuleType(row["rule_type"]),
            scope=RiskScope(row["scope"]),
            currency_pair=currency_pair,
            exchange_id=row.get("exchange_id"),
            threshold=row["threshold"],
            is_active=row["is_active"],
        )
