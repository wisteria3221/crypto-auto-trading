"""
PostgreSQL 設定 Repository 実装。

TradingConfig は config_changes テーブルの変更履歴から再構築する。
ExchangeConfig は別途永続化テーブル (将来追加、暫定的にメモリ + config_changes)。
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

from src.domain.entities.config import (
    ConfigChange,
    ExchangeConfig,
    RateLimitConfig,
    TradingConfig,
)
from src.domain.entities.market_data import CurrencyPair
from src.use_cases.interfaces.repositories import ConfigRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgConfigRepository(ConfigRepository):
    """asyncpg ベースの ConfigRepository 実装。"""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # get_trading_config
    # ------------------------------------------------------------------
    async def get_trading_config(self) -> TradingConfig:
        """config_changes テーブルの履歴から TradingConfig を復元する。"""
        sql = (
            "SELECT change_id, field_path, old_value, new_value, changed_by, changed_at "
            "FROM config_changes "
            "ORDER BY changed_at ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql)

        changelog = [
            ConfigChange(
                changed_at=row["changed_at"],
                field_path=row["field_path"],
                old_value=row["old_value"] or "",
                new_value=row["new_value"] or "",
                changed_by=row["changed_by"] or "system",
            )
            for row in rows
        ]

        # 最新値を changelog から復元
        config_values: dict[str, str] = {}
        for change in changelog:
            config_values[change.field_path] = change.new_value

        target_pairs_raw = config_values.get("target_pairs", "[]")
        active_strategies_raw = config_values.get("active_strategies", "[]")

        try:
            target_pairs_data = json.loads(target_pairs_raw) if target_pairs_raw else []
        except (json.JSONDecodeError, TypeError):
            target_pairs_data = []

        try:
            active_strategies = json.loads(active_strategies_raw) if active_strategies_raw else []
        except (json.JSONDecodeError, TypeError):
            active_strategies = []

        target_pairs = []
        for tp in target_pairs_data:
            if isinstance(tp, dict):
                target_pairs.append(
                    CurrencyPair(
                        base=tp.get("base", ""),
                        quote=tp.get("quote", ""),
                        exchange_id=tp.get("exchange_id", ""),
                    )
                )

        version = int(config_values.get("version", "1"))
        updated_by = config_values.get("updated_by", "system")
        updated_at_str = config_values.get("updated_at")
        if updated_at_str:
            try:
                updated_at = datetime.fromisoformat(updated_at_str)
            except (ValueError, TypeError):
                updated_at = datetime.now(timezone.utc)
        elif changelog:
            updated_at = changelog[-1].changed_at
        else:
            updated_at = datetime.now(timezone.utc)

        return TradingConfig(
            config_id=config_values.get("config_id", "default"),
            target_pairs=target_pairs,
            active_strategies=active_strategies,
            risk_rules=[],
            notification_settings=None,
            version=version,
            updated_at=updated_at,
            updated_by=updated_by,
            changelog=changelog,
        )

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    async def save(self, config: TradingConfig) -> None:
        """TradingConfig を保存し、changelog を config_changes テーブルに記録する。"""
        sql = (
            "INSERT INTO config_changes "
            "(change_id, field_path, old_value, new_value, changed_by, changed_at) "
            "VALUES ($1, $2, $3, $4, $5, $6)"
        )
        async with self._pool.acquire() as conn:
            for change in config.changelog:
                change_id = str(uuid.uuid4())
                await conn.execute(
                    sql,
                    change_id,
                    change.field_path,
                    change.old_value,
                    change.new_value,
                    change.changed_by,
                    change.changed_at,
                )

    # ------------------------------------------------------------------
    # get_exchange_configs
    # ------------------------------------------------------------------
    async def get_exchange_configs(self) -> list[ExchangeConfig]:
        """config_changes から取引所設定を復元する。

        NOTE: 将来的には専用テーブルを用意することが望ましい。
        暫定的に config_changes の exchange_config.* エントリを使う実装と、
        直接 SELECT するテーブルベースの実装の 2 パターンを検討。
        ここでは汎用テーブルから SELECT する方式を採用。
        """
        sql = (
            "SELECT exchange_id, name, is_active, api_key_encrypted, "
            "api_secret_encrypted, permissions, max_requests_per_second, "
            "max_requests_per_minute, burst_limit, max_position_amount, "
            "ip_whitelist, key_rotation_interval_days, last_key_rotation "
            "FROM exchange_configs "
            "ORDER BY exchange_id"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql)

        return [self._row_to_exchange_config(row) for row in rows]

    # ------------------------------------------------------------------
    # save_exchange_config
    # ------------------------------------------------------------------
    async def save_exchange_config(self, config: ExchangeConfig) -> None:
        """取引所設定を保存する (UPSERT)。"""
        sql = (
            "INSERT INTO exchange_configs "
            "(exchange_id, name, is_active, api_key_encrypted, api_secret_encrypted, "
            "permissions, max_requests_per_second, max_requests_per_minute, burst_limit, "
            "max_position_amount, ip_whitelist, key_rotation_interval_days, last_key_rotation) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13) "
            "ON CONFLICT (exchange_id) DO UPDATE SET "
            "name = EXCLUDED.name, is_active = EXCLUDED.is_active, "
            "api_key_encrypted = EXCLUDED.api_key_encrypted, "
            "api_secret_encrypted = EXCLUDED.api_secret_encrypted, "
            "permissions = EXCLUDED.permissions, "
            "max_requests_per_second = EXCLUDED.max_requests_per_second, "
            "max_requests_per_minute = EXCLUDED.max_requests_per_minute, "
            "burst_limit = EXCLUDED.burst_limit, "
            "max_position_amount = EXCLUDED.max_position_amount, "
            "ip_whitelist = EXCLUDED.ip_whitelist, "
            "key_rotation_interval_days = EXCLUDED.key_rotation_interval_days, "
            "last_key_rotation = EXCLUDED.last_key_rotation"
        )
        permissions_json = json.dumps(config.permissions)
        ip_whitelist_json = json.dumps(config.ip_whitelist) if config.ip_whitelist else None

        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                config.exchange_id,
                config.name,
                config.is_active,
                config.api_key_encrypted,
                config.api_secret_encrypted,
                permissions_json,
                config.rate_limit.max_requests_per_second,
                config.rate_limit.max_requests_per_minute,
                config.rate_limit.burst_limit,
                config.max_position_amount,
                ip_whitelist_json,
                config.key_rotation_interval_days,
                config.last_key_rotation,
            )

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_exchange_config(row: dict) -> ExchangeConfig:
        permissions_raw = row["permissions"]
        if isinstance(permissions_raw, str):
            permissions = json.loads(permissions_raw)
        elif isinstance(permissions_raw, list):
            permissions = permissions_raw
        else:
            permissions = []

        return ExchangeConfig(
            exchange_id=row["exchange_id"],
            name=row["name"],
            is_active=row["is_active"],
            api_key_encrypted=row["api_key_encrypted"],
            api_secret_encrypted=row["api_secret_encrypted"],
            permissions=permissions,
            rate_limit=RateLimitConfig(
                max_requests_per_second=row["max_requests_per_second"],
                max_requests_per_minute=row["max_requests_per_minute"],
                burst_limit=row["burst_limit"],
                current_usage=0,
            ),
            max_position_amount=row["max_position_amount"],
            ip_whitelist=json.loads(row["ip_whitelist"]) if row["ip_whitelist"] else None,
            key_rotation_interval_days=row["key_rotation_interval_days"],
            last_key_rotation=row["last_key_rotation"],
        )
