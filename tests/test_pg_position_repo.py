"""
Position Repository の単体テスト。

タスク 7.3: ポジション Repository (pg_position_repo.py) を実装する。
save, update, get_open_positions, get_by_pair, get_by_exchange を asyncpg で実装する。
(要件: 5)
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.portfolio import Position

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pair() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


def _make_position(
    position_id: str = "pos-001",
    side: str = "LONG",
    closed_at: datetime | None = None,
) -> Position:
    return Position(
        position_id=position_id,
        currency_pair=_make_pair(),
        exchange_id="coincheck",
        side=side,
        quantity=Decimal("0.5"),
        entry_price=Decimal("50000.0"),
        current_price=Decimal("51000.0"),
        unrealized_pnl=Decimal("500.0"),
        stop_loss_price=Decimal("48000.0"),
        opened_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
    )


def _mock_pool() -> tuple[MagicMock, AsyncMock]:
    pool = MagicMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


def _position_row(
    position_id: str = "pos-001",
    side: str = "LONG",
    closed_at: datetime | None = None,
) -> dict:
    return {
        "position_id": position_id,
        "exchange_id": "coincheck",
        "base_currency": "BTC",
        "quote_currency": "USDT",
        "side": side,
        "quantity": Decimal("0.5"),
        "entry_price": Decimal("50000.0"),
        "stop_loss_price": Decimal("48000.0"),
        "opened_at": datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        "closed_at": closed_at,
    }


# ---------------------------------------------------------------------------
# Module / class existence
# ---------------------------------------------------------------------------

class TestPositionRepoModuleExists:
    def test_module_file_exists(self) -> None:
        path = (
            PROJECT_ROOT / "src" / "frameworks" / "database"
            / "repositories" / "pg_position_repo.py"
        )
        assert path.is_file(), "pg_position_repo.py が存在しません"

    def test_module_is_importable(self) -> None:
        from src.frameworks.database.repositories import pg_position_repo  # noqa: F401
        assert pg_position_repo is not None


class TestPgPositionRepoClass:
    def test_class_exists(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        assert PgPositionRepository is not None

    def test_implements_position_repository(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        from src.use_cases.interfaces.repositories import PositionRepository
        assert issubclass(PgPositionRepository, PositionRepository)

    def test_constructor_accepts_pool(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool = MagicMock()
        repo = PgPositionRepository(pool)
        assert repo is not None


# ---------------------------------------------------------------------------
# save
# ---------------------------------------------------------------------------

class TestSavePosition:
    async def test_save_executes_insert(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool, conn = _mock_pool()
        repo = PgPositionRepository(pool)

        await repo.save(_make_position())

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "INSERT INTO positions" in sql


# ---------------------------------------------------------------------------
# update
# ---------------------------------------------------------------------------

class TestUpdatePosition:
    async def test_update_executes_update(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool, conn = _mock_pool()
        repo = PgPositionRepository(pool)

        await repo.update(_make_position())

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "UPDATE positions" in sql


# ---------------------------------------------------------------------------
# get_open_positions
# ---------------------------------------------------------------------------

class TestGetOpenPositions:
    async def test_get_open_positions_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [_position_row()]
        repo = PgPositionRepository(pool)

        result = await repo.get_open_positions()

        assert isinstance(result, list)
        assert len(result) == 1
        assert isinstance(result[0], Position)

    async def test_get_open_positions_filters_by_closed_at_null(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgPositionRepository(pool)

        await repo.get_open_positions()

        sql = conn.fetch.call_args[0][0]
        assert "closed_at IS NULL" in sql


# ---------------------------------------------------------------------------
# get_by_pair
# ---------------------------------------------------------------------------

class TestGetByPair:
    async def test_get_by_pair_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [_position_row()]
        repo = PgPositionRepository(pool)

        result = await repo.get_by_pair(_make_pair())

        assert isinstance(result, list)
        assert len(result) == 1

    async def test_get_by_pair_queries_correct_columns(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgPositionRepository(pool)

        await repo.get_by_pair(_make_pair())

        sql = conn.fetch.call_args[0][0]
        assert "base_currency" in sql
        assert "quote_currency" in sql


# ---------------------------------------------------------------------------
# get_by_exchange
# ---------------------------------------------------------------------------

class TestGetByExchange:
    async def test_get_by_exchange_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [_position_row()]
        repo = PgPositionRepository(pool)

        result = await repo.get_by_exchange("coincheck")

        assert isinstance(result, list)
        assert len(result) == 1

    async def test_get_by_exchange_queries_exchange_id(self) -> None:
        from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgPositionRepository(pool)

        await repo.get_by_exchange("coincheck")

        sql = conn.fetch.call_args[0][0]
        assert "exchange_id" in sql
