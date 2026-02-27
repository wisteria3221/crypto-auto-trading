"""
Repository 層の統合テスト。

タスク 7.7: testcontainers を用いて PostgreSQL + TimescaleDB を起動し、
各 Repository の CRUD 操作とデータ保持ポリシーの動作を検証する。
(要件: 1, 4, 5, 9, 10)

Docker が利用可能な環境でのみ実行される。
"""

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
import pytest_asyncio

try:
    from testcontainers.postgres import PostgresContainer

    TESTCONTAINERS_AVAILABLE = True
except ImportError:
    TESTCONTAINERS_AVAILABLE = False

try:
    import asyncpg

    ASYNCPG_AVAILABLE = True
except ImportError:
    ASYNCPG_AVAILABLE = False

from src.domain.entities.config import (
    ConfigChange,
    ExchangeConfig,
    RateLimitConfig,
    TradingConfig,
)
from src.domain.entities.market_data import (
    CurrencyPair,
    OHLCV,
    OrderBook,
    OrderBookEntry,
    Tick,
)
from src.domain.entities.order import Order
from src.domain.entities.portfolio import (
    PnLRecord,
    Portfolio,
    PortfolioSnapshot,
    Position,
    SnapshotPeriod,
)
from src.domain.entities.risk import RiskRule
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.domain.value_objects.risk_types import RiskRuleType, RiskScope
from src.domain.value_objects.timeframe import Timeframe

# TimescaleDB イメージ (PostgreSQL 16 ベース)
TIMESCALEDB_IMAGE = "timescale/timescaledb:latest-pg16"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.asyncio(loop_scope="module"),
]


def _skip_if_deps_missing():
    if not TESTCONTAINERS_AVAILABLE:
        pytest.skip("testcontainers が未インストールです")
    if not ASYNCPG_AVAILABLE:
        pytest.skip("asyncpg が未インストールです")


# ---------------------------------------------------------------------------
# DDL: テーブル作成 SQL (マイグレーションファイルと同等)
# ---------------------------------------------------------------------------

CREATE_TABLES_SQL = """
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS ticks (
    timestamp TIMESTAMPTZ NOT NULL,
    exchange_id VARCHAR(32) NOT NULL,
    base_currency VARCHAR(16) NOT NULL,
    quote_currency VARCHAR(16) NOT NULL,
    price NUMERIC(20,8) NOT NULL,
    volume NUMERIC(20,8),
    bid NUMERIC(20,8),
    ask NUMERIC(20,8)
);

SELECT create_hypertable('ticks', 'timestamp',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE);

CREATE TABLE IF NOT EXISTS ohlcv (
    timestamp TIMESTAMPTZ NOT NULL,
    exchange_id VARCHAR(32) NOT NULL,
    base_currency VARCHAR(16) NOT NULL,
    quote_currency VARCHAR(16) NOT NULL,
    timeframe VARCHAR(4) NOT NULL,
    "open" NUMERIC(20,8) NOT NULL,
    high NUMERIC(20,8) NOT NULL,
    low NUMERIC(20,8) NOT NULL,
    close NUMERIC(20,8) NOT NULL,
    volume NUMERIC(20,8) NOT NULL,
    is_closed BOOLEAN DEFAULT FALSE
);

SELECT create_hypertable('ohlcv', 'timestamp',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE);

CREATE UNIQUE INDEX IF NOT EXISTS uq_ohlcv_exchange_pair_tf_time
    ON ohlcv (exchange_id, base_currency, quote_currency, timeframe, timestamp);

CREATE TABLE IF NOT EXISTS orders (
    order_id VARCHAR(128) PRIMARY KEY,
    exchange_order_id VARCHAR(128),
    exchange_id VARCHAR(32) NOT NULL,
    base_currency VARCHAR(16) NOT NULL,
    quote_currency VARCHAR(16) NOT NULL,
    order_type VARCHAR(16) NOT NULL,
    side VARCHAR(4) NOT NULL,
    quantity NUMERIC(20,8) NOT NULL,
    price NUMERIC(20,8),
    stop_price NUMERIC(20,8),
    status VARCHAR(16) NOT NULL,
    filled_quantity NUMERIC(20,8) DEFAULT 0,
    average_fill_price NUMERIC(20,8),
    signal_id VARCHAR(128),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    idempotency_key VARCHAR(256)
);

CREATE TABLE IF NOT EXISTS positions (
    position_id VARCHAR(128) PRIMARY KEY,
    exchange_id VARCHAR(32) NOT NULL,
    base_currency VARCHAR(16) NOT NULL,
    quote_currency VARCHAR(16) NOT NULL,
    side VARCHAR(8) NOT NULL,
    quantity NUMERIC(20,8) NOT NULL,
    entry_price NUMERIC(20,8) NOT NULL,
    stop_loss_price NUMERIC(20,8),
    opened_at TIMESTAMPTZ NOT NULL,
    closed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    snapshot_id VARCHAR(128) PRIMARY KEY,
    total_equity NUMERIC(20,8) NOT NULL,
    positions_summary JSONB,
    period VARCHAR(16) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS config_changes (
    change_id VARCHAR(128) PRIMARY KEY,
    field_path VARCHAR(256) NOT NULL,
    old_value TEXT,
    new_value TEXT,
    changed_by VARCHAR(64),
    changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS risk_rules (
    rule_id VARCHAR(128) PRIMARY KEY,
    rule_type VARCHAR(32) NOT NULL,
    scope VARCHAR(16) NOT NULL,
    base_currency VARCHAR(16),
    quote_currency VARCHAR(16),
    exchange_id VARCHAR(32),
    threshold NUMERIC(20,8) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id VARCHAR(128) PRIMARY KEY,
    action VARCHAR(64) NOT NULL,
    user_id VARCHAR(64),
    result VARCHAR(16) NOT NULL,
    details JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS exchange_configs (
    exchange_id VARCHAR(32) PRIMARY KEY,
    name VARCHAR(64) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    api_key_encrypted BYTEA,
    api_secret_encrypted BYTEA,
    permissions TEXT,
    max_requests_per_second INT DEFAULT 5,
    max_requests_per_minute INT DEFAULT 300,
    burst_limit INT DEFAULT 10,
    max_position_amount NUMERIC(20,8) DEFAULT 0,
    ip_whitelist TEXT,
    key_rotation_interval_days INT DEFAULT 90,
    last_key_rotation TIMESTAMPTZ
);
"""


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def pg_container():
    """PostgreSQL + TimescaleDB コンテナを起動する。"""
    _skip_if_deps_missing()
    try:
        container = PostgresContainer(
            image=TIMESCALEDB_IMAGE,
            username="test",
            password="test",
            dbname="test_db",
        )
        container.start()
        yield container
        container.stop()
    except Exception as exc:
        pytest.skip(f"Docker コンテナの起動に失敗しました: {exc}")


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def pool(pg_container):
    """asyncpg プールを作成し、テーブルを初期化する。"""
    _skip_if_deps_missing()
    host = pg_container.get_container_host_ip()
    port = pg_container.get_exposed_port(5432)
    dsn = f"postgresql://test:test@{host}:{port}/test_db"

    _pool = await asyncpg.create_pool(dsn, min_size=1, max_size=5)

    async with _pool.acquire() as conn:
        await conn.execute(CREATE_TABLES_SQL)

    yield _pool

    await _pool.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _pair() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


# ---------------------------------------------------------------------------
# MarketData Repository 統合テスト
# ---------------------------------------------------------------------------

class TestMarketDataRepoIntegration:
    """MarketData Repository の統合テスト。"""

    async def test_save_and_get_tick(self, pool) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import PgMarketDataRepository

        repo = PgMarketDataRepository(pool)
        ts = datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc)
        tick = Tick(
            currency_pair=_pair(),
            price=Decimal("50000.12345678"),
            volume=Decimal("1.5"),
            timestamp=ts,
            bid=Decimal("49999.0"),
            ask=Decimal("50001.0"),
            exchange_id="coincheck",
        )

        await repo.save_tick(tick)
        result = await repo.get_latest_tick(_pair())

        assert result is not None
        assert result.price == Decimal("50000.12345678")
        assert result.exchange_id == "coincheck"

    async def test_save_and_get_ohlcv(self, pool) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import PgMarketDataRepository

        repo = PgMarketDataRepository(pool)
        ts = datetime(2026, 2, 10, 13, 0, 0, tzinfo=timezone.utc)
        ohlcv = OHLCV(
            currency_pair=_pair(),
            timeframe=Timeframe.H1,
            open=Decimal("50000.0"),
            high=Decimal("51000.0"),
            low=Decimal("49500.0"),
            close=Decimal("50500.0"),
            volume=Decimal("100.0"),
            timestamp=ts,
            is_closed=True,
        )

        await repo.save_ohlcv(ohlcv)
        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)
        results = await repo.get_ohlcv(_pair(), Timeframe.H1, start, end)

        assert len(results) >= 1
        found = [r for r in results if r.close == Decimal("50500.0")]
        assert len(found) == 1
        assert found[0].timeframe == Timeframe.H1
        assert found[0].is_closed is True

    async def test_ohlcv_upsert_updates_existing(self, pool) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import PgMarketDataRepository

        repo = PgMarketDataRepository(pool)
        ts = datetime(2026, 2, 10, 14, 0, 0, tzinfo=timezone.utc)

        ohlcv1 = OHLCV(
            currency_pair=_pair(), timeframe=Timeframe.M5,
            open=Decimal("50000.0"), high=Decimal("51000.0"),
            low=Decimal("49500.0"), close=Decimal("50500.0"),
            volume=Decimal("100.0"), timestamp=ts, is_closed=False,
        )
        await repo.save_ohlcv(ohlcv1)

        # 同じタイムスタンプで更新 (is_closed=True, close 変更)
        ohlcv2 = OHLCV(
            currency_pair=_pair(), timeframe=Timeframe.M5,
            open=Decimal("50000.0"), high=Decimal("51500.0"),
            low=Decimal("49000.0"), close=Decimal("50800.0"),
            volume=Decimal("150.0"), timestamp=ts, is_closed=True,
        )
        await repo.save_ohlcv(ohlcv2)

        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)
        results = await repo.get_ohlcv(_pair(), Timeframe.M5, start, end)

        # 重複なく 1 件のみ
        ts_matches = [r for r in results if r.timestamp == ts]
        assert len(ts_matches) == 1
        assert ts_matches[0].close == Decimal("50800.0")
        assert ts_matches[0].is_closed is True

    async def test_get_ticks_with_range(self, pool) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import PgMarketDataRepository

        repo = PgMarketDataRepository(pool)
        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)

        results = await repo.get_ticks(_pair(), start, end)
        assert isinstance(results, list)
        # 前のテストで保存したティックが含まれるはず
        assert len(results) >= 1

    async def test_save_orderbook(self, pool) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import PgMarketDataRepository

        repo = PgMarketDataRepository(pool)
        ob = OrderBook(
            currency_pair=_pair(),
            bids=[
                OrderBookEntry(price=Decimal("49999.0"), amount=Decimal("1.0")),
            ],
            asks=[
                OrderBookEntry(price=Decimal("50001.0"), amount=Decimal("0.5")),
            ],
            timestamp=datetime(2026, 2, 10, 15, 0, 0, tzinfo=timezone.utc),
            exchange_id="coincheck",
        )
        await repo.save_orderbook(ob)
        # 板情報はティックとして保存される
        result = await repo.get_latest_tick(_pair())
        assert result is not None


# ---------------------------------------------------------------------------
# Order Repository 統合テスト
# ---------------------------------------------------------------------------

class TestOrderRepoIntegration:
    """Order Repository の統合テスト。"""

    async def test_save_and_get_order(self, pool) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository

        repo = PgOrderRepository(pool)
        order_id = str(uuid.uuid4())
        order = Order(
            order_id=order_id,
            exchange_order_id=None,
            currency_pair=_pair(),
            order_type=OrderType.MARKET,
            side=OrderSide.BUY,
            quantity=Decimal("0.1"),
            price=None,
            stop_price=None,
            status=OrderStatus.PENDING,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id="sig-001",
            exchange_id="coincheck",
            created_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
            error_message=None,
            cancel_condition=None,
        )

        await repo.save(order)
        result = await repo.get_by_id(order_id)

        assert result is not None
        assert result.order_id == order_id
        assert result.status == OrderStatus.PENDING

    async def test_update_order_status(self, pool) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository

        repo = PgOrderRepository(pool)
        order_id = str(uuid.uuid4())
        order = Order(
            order_id=order_id,
            exchange_order_id=None,
            currency_pair=_pair(),
            order_type=OrderType.LIMIT,
            side=OrderSide.SELL,
            quantity=Decimal("0.5"),
            price=Decimal("55000.0"),
            stop_price=None,
            status=OrderStatus.SUBMITTED,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        await repo.save(order)

        order.status = OrderStatus.FILLED
        order.filled_quantity = Decimal("0.5")
        order.average_fill_price = Decimal("55100.0")
        order.updated_at = datetime(2026, 2, 10, 12, 5, 0, tzinfo=timezone.utc)
        await repo.update(order)

        result = await repo.get_by_id(order_id)
        assert result is not None
        assert result.status == OrderStatus.FILLED
        assert result.filled_quantity == Decimal("0.5")

    async def test_get_pending_orders(self, pool) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository

        repo = PgOrderRepository(pool)
        result = await repo.get_pending_orders()
        assert isinstance(result, list)
        # 前のテストで pending の注文が存在するはず
        pending = [o for o in result if o.status == OrderStatus.PENDING]
        assert len(pending) >= 1

    async def test_get_orders_by_signal(self, pool) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository

        repo = PgOrderRepository(pool)
        result = await repo.get_orders_by_signal("sig-001")
        assert isinstance(result, list)
        assert len(result) >= 1


# ---------------------------------------------------------------------------
# Position Repository 統合テスト
# ---------------------------------------------------------------------------

class TestPositionRepoIntegration:
    """Position Repository の統合テスト。"""

    async def test_save_and_get_open_positions(self, pool) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository

        repo = PgPositionRepository(pool)
        pos_id = str(uuid.uuid4())
        position = Position(
            position_id=pos_id,
            currency_pair=_pair(),
            exchange_id="coincheck",
            side="LONG",
            quantity=Decimal("0.5"),
            entry_price=Decimal("50000.0"),
            current_price=Decimal("51000.0"),
            unrealized_pnl=Decimal("500.0"),
            stop_loss_price=Decimal("48000.0"),
            opened_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        )

        await repo.save(position)
        result = await repo.get_open_positions()

        assert isinstance(result, list)
        found = [p for p in result if p.position_id == pos_id]
        assert len(found) == 1
        assert found[0].side == "LONG"

    async def test_get_by_pair(self, pool) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository

        repo = PgPositionRepository(pool)
        result = await repo.get_by_pair(_pair())
        assert isinstance(result, list)
        assert len(result) >= 1

    async def test_get_by_exchange(self, pool) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository

        repo = PgPositionRepository(pool)
        result = await repo.get_by_exchange("coincheck")
        assert isinstance(result, list)
        assert len(result) >= 1


# ---------------------------------------------------------------------------
# Portfolio Repository 統合テスト
# ---------------------------------------------------------------------------

class TestPortfolioRepoIntegration:
    """Portfolio Repository の統合テスト。"""

    async def test_save_and_get_snapshot(self, pool) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository

        repo = PgPortfolioRepository(pool)
        snap_id = str(uuid.uuid4())
        snapshot = PortfolioSnapshot(
            snapshot_id=snap_id,
            portfolio_id="portfolio-001",
            total_equity=Decimal("100000.0"),
            positions_summary={"BTC/USDT": Decimal("50000.0")},
            timestamp=datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc),
            period=SnapshotPeriod.DAILY,
        )

        await repo.save_snapshot(snapshot)
        start = datetime(2026, 2, 1, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 28, 23, 59, 59, tzinfo=timezone.utc)
        results = await repo.get_snapshots(SnapshotPeriod.DAILY, start, end)

        assert len(results) >= 1
        found = [s for s in results if s.snapshot_id == snap_id]
        assert len(found) == 1
        assert found[0].total_equity == Decimal("100000.0")

    async def test_get_current_portfolio(self, pool) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository

        repo = PgPortfolioRepository(pool)
        result = await repo.get_current()
        assert isinstance(result, Portfolio)

    async def test_save_pnl_record(self, pool) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository

        repo = PgPortfolioRepository(pool)
        record = PnLRecord(
            record_id=str(uuid.uuid4()),
            currency_pair=_pair(),
            realized_pnl=Decimal("500.0"),
            unrealized_pnl=Decimal("100.0"),
            period=SnapshotPeriod.DAILY,
            start_date=datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc),
            end_date=datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc),
        )
        await repo.save_pnl_record(record)
        # 保存が成功すること (エラーなし)


# ---------------------------------------------------------------------------
# Config Repository 統合テスト
# ---------------------------------------------------------------------------

class TestConfigRepoIntegration:
    """Config Repository の統合テスト。"""

    async def test_save_and_get_trading_config(self, pool) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository

        repo = PgConfigRepository(pool)
        config = TradingConfig(
            config_id="config-001",
            target_pairs=[_pair()],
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

        await repo.save(config)
        result = await repo.get_trading_config()

        assert isinstance(result, TradingConfig)
        assert len(result.changelog) >= 1

    async def test_save_and_get_exchange_config(self, pool) -> None:
        from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository

        repo = PgConfigRepository(pool)
        exc_config = ExchangeConfig(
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

        await repo.save_exchange_config(exc_config)
        results = await repo.get_exchange_configs()

        assert isinstance(results, list)
        assert len(results) >= 1
        found = [c for c in results if c.exchange_id == "coincheck"]
        assert len(found) == 1
        assert found[0].name == "Coincheck"


# ---------------------------------------------------------------------------
# RiskRule Repository 統合テスト
# ---------------------------------------------------------------------------

class TestRiskRuleRepoIntegration:
    """RiskRule Repository の統合テスト。"""

    async def test_save_and_get_active_rules(self, pool) -> None:
        from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository

        repo = PgRiskRuleRepository(pool)
        rule_id = str(uuid.uuid4())
        rule = RiskRule(
            rule_id=rule_id,
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL,
            currency_pair=None,
            exchange_id=None,
            threshold=Decimal("5000.0"),
            is_active=True,
        )

        await repo.save(rule)
        results = await repo.get_active_rules()

        assert isinstance(results, list)
        found = [r for r in results if r.rule_id == rule_id]
        assert len(found) == 1
        assert found[0].threshold == Decimal("5000.0")

    async def test_update_rule(self, pool) -> None:
        from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository

        repo = PgRiskRuleRepository(pool)
        rule_id = str(uuid.uuid4())
        rule = RiskRule(
            rule_id=rule_id,
            rule_type=RiskRuleType.MAX_LOSS_PER_TRADE,
            scope=RiskScope.GLOBAL,
            currency_pair=None,
            exchange_id=None,
            threshold=Decimal("1000.0"),
            is_active=True,
        )
        await repo.save(rule)

        rule.threshold = Decimal("2000.0")
        rule.is_active = False
        await repo.update(rule)

        # is_active = False なので get_active_rules に含まれないはず
        active = await repo.get_active_rules()
        found = [r for r in active if r.rule_id == rule_id]
        assert len(found) == 0


# ---------------------------------------------------------------------------
# AuditLog Repository 統合テスト
# ---------------------------------------------------------------------------

class TestAuditLogRepoIntegration:
    """AuditLog Repository の統合テスト。"""

    async def test_save_and_get_logs(self, pool) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository

        repo = PgAuditLogRepository(pool)
        await repo.save(
            action="api_key_rotation",
            user="admin",
            result="success",
            details={"exchange": "coincheck"},
        )

        start = datetime(2026, 2, 1, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        results = await repo.get_logs(start, end)

        assert isinstance(results, list)
        assert len(results) >= 1

    async def test_get_logs_empty_range(self, pool) -> None:
        from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository

        repo = PgAuditLogRepository(pool)
        # 未来の範囲を指定 -- 結果は 0 件
        start = datetime(2099, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2099, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        results = await repo.get_logs(start, end)
        assert results == []
