"""
Portfolio Repository の単体テスト。

タスク 7.4: ポートフォリオ Repository (pg_portfolio_repo.py) を実装する。
save, get_current, save_snapshot, get_snapshots, save_pnl_record を asyncpg で実装する。
(要件: 5)
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.portfolio import (
    Balance,
    PnLRecord,
    Portfolio,
    PortfolioSnapshot,
    Position,
    SnapshotPeriod,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_snapshot() -> PortfolioSnapshot:
    return PortfolioSnapshot(
        snapshot_id="snap-001",
        portfolio_id="portfolio-001",
        total_equity=Decimal("100000.0"),
        positions_summary={"BTC/USDT": Decimal("50000.0")},
        timestamp=datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc),
        period=SnapshotPeriod.DAILY,
    )


def _make_pnl_record() -> PnLRecord:
    return PnLRecord(
        record_id="pnl-001",
        currency_pair=CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck"),
        realized_pnl=Decimal("500.0"),
        unrealized_pnl=Decimal("100.0"),
        period=SnapshotPeriod.DAILY,
        start_date=datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc),
        end_date=datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc),
    )


def _make_portfolio() -> Portfolio:
    return Portfolio(
        portfolio_id="portfolio-001",
        positions=[],
        balances={
            "coincheck": Balance(
                exchange_id="coincheck",
                currency="USDT",
                free=Decimal("50000.0"),
                used=Decimal("10000.0"),
                total=Decimal("60000.0"),
                updated_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
            ),
        },
        base_currency="USDT",
        initial_capital=Decimal("50000.0"),
    )


def _mock_pool() -> tuple[MagicMock, AsyncMock]:
    pool = MagicMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


def _snapshot_row() -> dict:
    return {
        "snapshot_id": "snap-001",
        "portfolio_id": "portfolio-001",
        "total_equity": Decimal("100000.0"),
        "positions_summary": {"BTC/USDT": "50000.0"},
        "timestamp": datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc),
        "period": "daily",
    }


# ---------------------------------------------------------------------------
# Module / class existence
# ---------------------------------------------------------------------------

class TestPortfolioRepoModuleExists:
    def test_module_file_exists(self) -> None:
        path = (
            PROJECT_ROOT / "src" / "frameworks" / "database"
            / "repositories" / "pg_portfolio_repo.py"
        )
        assert path.is_file(), "pg_portfolio_repo.py が存在しません"

    def test_module_is_importable(self) -> None:
        from src.frameworks.database.repositories import pg_portfolio_repo  # noqa: F401
        assert pg_portfolio_repo is not None


class TestPgPortfolioRepoClass:
    def test_class_exists(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        assert PgPortfolioRepository is not None

    def test_implements_portfolio_repository(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        from src.use_cases.interfaces.repositories import PortfolioRepository
        assert issubclass(PgPortfolioRepository, PortfolioRepository)

    def test_constructor_accepts_pool(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        pool = MagicMock()
        repo = PgPortfolioRepository(pool)
        assert repo is not None


# ---------------------------------------------------------------------------
# save / get_current
# ---------------------------------------------------------------------------

class TestSavePortfolio:
    async def test_save_executes_statements(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        pool, conn = _mock_pool()
        repo = PgPortfolioRepository(pool)

        await repo.save(_make_portfolio())

        # save はスナップショットとして保存する
        assert conn.execute.called


class TestGetCurrentPortfolio:
    async def test_get_current_returns_portfolio(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        pool, conn = _mock_pool()
        conn.fetchrow.return_value = _snapshot_row()
        repo = PgPortfolioRepository(pool)

        result = await repo.get_current()

        assert isinstance(result, Portfolio)


# ---------------------------------------------------------------------------
# save_snapshot
# ---------------------------------------------------------------------------

class TestSaveSnapshot:
    async def test_save_snapshot_executes_insert(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        pool, conn = _mock_pool()
        repo = PgPortfolioRepository(pool)

        await repo.save_snapshot(_make_snapshot())

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "INSERT INTO portfolio_snapshots" in sql


# ---------------------------------------------------------------------------
# get_snapshots
# ---------------------------------------------------------------------------

class TestGetSnapshots:
    async def test_get_snapshots_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [_snapshot_row()]
        repo = PgPortfolioRepository(pool)

        start = datetime(2026, 2, 1, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 28, 23, 59, 59, tzinfo=timezone.utc)
        result = await repo.get_snapshots(SnapshotPeriod.DAILY, start, end)

        assert isinstance(result, list)
        assert len(result) == 1
        assert isinstance(result[0], PortfolioSnapshot)

    async def test_get_snapshots_returns_empty_list(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgPortfolioRepository(pool)

        start = datetime(2026, 2, 1, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 28, 23, 59, 59, tzinfo=timezone.utc)
        result = await repo.get_snapshots(SnapshotPeriod.DAILY, start, end)

        assert result == []


# ---------------------------------------------------------------------------
# save_pnl_record
# ---------------------------------------------------------------------------

class TestSavePnlRecord:
    async def test_save_pnl_record_executes_insert(self) -> None:
        from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
        pool, conn = _mock_pool()
        repo = PgPortfolioRepository(pool)

        await repo.save_pnl_record(_make_pnl_record())

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "INSERT" in sql
