"""
Config Repository の単体テスト。

タスク 7.5: 設定 Repository (pg_config_repo.py) を実装する。
get_trading_config, save, get_exchange_configs, save_exchange_config を
asyncpg で実装する。設定変更時に config_changes テーブルへ履歴を記録する。
(要件: 10)
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.config import (
    ConfigChange,
    ExchangeConfig,
    RateLimitConfig,
    TradingConfig,
)
from src.domain.entities.market_data import CurrencyPair

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_trading_config() -> TradingConfig:
    return TradingConfig(
        config_id="config-001",
        target_pairs=[
            CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck"),
        ],
        active_strategies=["sma_crossover"],
        risk_rules=[],
        notification_settings=None,
        version=1,
        updated_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        updated_by="admin",
        changelog=[
            ConfigChange(
                changed_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
                field_path="active_strategies",
                old_value="[]",
                new_value='["sma_crossover"]',
                changed_by="admin",
            ),
        ],
    )


def _make_exchange_config() -> ExchangeConfig:
    return ExchangeConfig(
        exchange_id="coincheck",
        name="Coincheck",
        is_active=True,
        api_key_encrypted=b"encrypted_key",
        api_secret_encrypted=b"encrypted_secret",
        permissions=["READ", "TRADE"],
        rate_limit=RateLimitConfig(
            max_requests_per_second=5,
            max_requests_per_minute=300,
            burst_limit=10,
            current_usage=0,
        ),
        max_position_amount=Decimal("1000000.0"),
        ip_whitelist=None,
        key_rotation_interval_days=90,
        last_key_rotation=datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
    )


def _mock_pool() -> tuple[MagicMock, AsyncMock]:
    pool = MagicMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


# ---------------------------------------------------------------------------
# Module / class existence
# ---------------------------------------------------------------------------

class TestConfigRepoModuleExists:
    def test_module_file_exists(self) -> None:
        path = (
            PROJECT_ROOT / "src" / "frameworks" / "database"
            / "repositories" / "pg_config_repo.py"
        )
        assert path.is_file(), "pg_config_repo.py が存在しません"

    def test_module_is_importable(self) -> None:
        from src.frameworks.database.repositories import pg_config_repo  # noqa: F401
        assert pg_config_repo is not None


class TestPgConfigRepoClass:
    def test_class_exists(self) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
        assert PgConfigRepository is not None

    def test_implements_config_repository(self) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
        from src.use_cases.interfaces.repositories import ConfigRepository
        assert issubclass(PgConfigRepository, ConfigRepository)

    def test_constructor_accepts_pool(self) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
        pool = MagicMock()
        repo = PgConfigRepository(pool)
        assert repo is not None


# ---------------------------------------------------------------------------
# save (with config_changes history)
# ---------------------------------------------------------------------------

class TestSaveTradingConfig:
    async def test_save_records_changelog_to_config_changes(self) -> None:
        """save 時に changelog の各エントリを config_changes テーブルに記録する。"""
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
        pool, conn = _mock_pool()
        repo = PgConfigRepository(pool)
        config = _make_trading_config()

        await repo.save(config)

        # config_changes テーブルへの INSERT が呼ばれていること
        calls = conn.execute.call_args_list
        config_change_calls = [
            c for c in calls if "config_changes" in c[0][0]
        ]
        assert len(config_change_calls) >= 1

    async def test_save_writes_config_data(self) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
        pool, conn = _mock_pool()
        repo = PgConfigRepository(pool)
        config = _make_trading_config()

        await repo.save(config)

        assert conn.execute.called


# ---------------------------------------------------------------------------
# get_trading_config
# ---------------------------------------------------------------------------

class TestGetTradingConfig:
    async def test_get_trading_config_returns_config(self) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
        pool, conn = _mock_pool()
        # config_changes テーブルから changelog を読む
        conn.fetch.return_value = [
            {
                "change_id": "ch-001",
                "field_path": "active_strategies",
                "old_value": "[]",
                "new_value": '["sma_crossover"]',
                "changed_by": "admin",
                "changed_at": datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
            },
        ]
        repo = PgConfigRepository(pool)

        result = await repo.get_trading_config()

        assert isinstance(result, TradingConfig)


# ---------------------------------------------------------------------------
# save_exchange_config
# ---------------------------------------------------------------------------

class TestSaveExchangeConfig:
    async def test_save_exchange_config_executes_upsert(self) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
        pool, conn = _mock_pool()
        repo = PgConfigRepository(pool)

        await repo.save_exchange_config(_make_exchange_config())

        conn.execute.assert_called()
        sql = conn.execute.call_args[0][0]
        assert "INSERT" in sql or "UPDATE" in sql


# ---------------------------------------------------------------------------
# get_exchange_configs
# ---------------------------------------------------------------------------

class TestGetExchangeConfigs:
    async def test_get_exchange_configs_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [
            {
                "exchange_id": "coincheck",
                "name": "Coincheck",
                "is_active": True,
                "api_key_encrypted": b"encrypted_key",
                "api_secret_encrypted": b"encrypted_secret",
                "permissions": '["READ", "TRADE"]',
                "max_requests_per_second": 5,
                "max_requests_per_minute": 300,
                "burst_limit": 10,
                "max_position_amount": Decimal("1000000.0"),
                "ip_whitelist": None,
                "key_rotation_interval_days": 90,
                "last_key_rotation": datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            },
        ]
        repo = PgConfigRepository(pool)

        result = await repo.get_exchange_configs()

        assert isinstance(result, list)
        assert len(result) == 1
        assert isinstance(result[0], ExchangeConfig)
        assert result[0].exchange_id == "coincheck"
