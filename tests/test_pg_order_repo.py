"""
Order Repository の単体テスト。

タスク 7.2: 注文 Repository (pg_order_repo.py) を実装する。
save, update, get_by_id, get_pending_orders, get_orders_by_signal を
asyncpg で実装する。べき等キー (idempotency_key) カラムを含める。
(要件: 4)
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.order import CancelCondition, Order
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pair() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


def _make_order(
    order_id: str = "order-001",
    status: OrderStatus = OrderStatus.PENDING,
    signal_id: str | None = "signal-001",
    idempotency_key: str | None = None,
) -> Order:
    return Order(
        order_id=order_id,
        exchange_order_id=None,
        currency_pair=_make_pair(),
        order_type=OrderType.MARKET,
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        price=None,
        stop_price=None,
        status=status,
        filled_quantity=Decimal("0"),
        average_fill_price=None,
        signal_id=signal_id,
        exchange_id="coincheck",
        created_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        updated_at=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        error_message=None,
        cancel_condition=None,
    )


def _mock_pool() -> tuple[MagicMock, AsyncMock]:
    pool = MagicMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


def _order_row(
    order_id: str = "order-001",
    status: str = "pending",
    signal_id: str | None = "signal-001",
    idempotency_key: str | None = None,
) -> dict:
    return {
        "order_id": order_id,
        "exchange_order_id": None,
        "exchange_id": "coincheck",
        "base_currency": "BTC",
        "quote_currency": "USDT",
        "order_type": "market",
        "side": "buy",
        "quantity": Decimal("0.1"),
        "price": None,
        "stop_price": None,
        "status": status,
        "filled_quantity": Decimal("0"),
        "average_fill_price": None,
        "signal_id": signal_id,
        "error_message": None,
        "created_at": datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        "idempotency_key": idempotency_key,
    }


# ---------------------------------------------------------------------------
# Module / class existence
# ---------------------------------------------------------------------------

class TestOrderRepoModuleExists:
    def test_module_file_exists(self) -> None:
        path = (
            PROJECT_ROOT
            / "src"
            / "frameworks"
            / "database"
            / "repositories"
            / "pg_order_repo.py"
        )
        assert path.is_file(), "pg_order_repo.py が存在しません"

    def test_module_is_importable(self) -> None:
        from src.frameworks.database.repositories import pg_order_repo  # noqa: F401
        assert pg_order_repo is not None


class TestPgOrderRepoClass:
    def test_class_exists(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        assert PgOrderRepository is not None

    def test_implements_order_repository(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        from src.use_cases.interfaces.repositories import OrderRepository
        assert issubclass(PgOrderRepository, OrderRepository)

    def test_constructor_accepts_pool(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool = MagicMock()
        repo = PgOrderRepository(pool)
        assert repo is not None


# ---------------------------------------------------------------------------
# save
# ---------------------------------------------------------------------------

class TestSaveOrder:
    async def test_save_executes_insert(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        repo = PgOrderRepository(pool)
        order = _make_order()

        await repo.save(order)

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "INSERT INTO orders" in sql

    async def test_save_includes_idempotency_key_column(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        repo = PgOrderRepository(pool)
        order = _make_order()

        await repo.save(order)

        sql = conn.execute.call_args[0][0]
        assert "idempotency_key" in sql


# ---------------------------------------------------------------------------
# update
# ---------------------------------------------------------------------------

class TestUpdateOrder:
    async def test_update_executes_update(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        repo = PgOrderRepository(pool)
        order = _make_order(status=OrderStatus.FILLED)

        await repo.update(order)

        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "UPDATE orders" in sql

    async def test_update_sets_status_and_filled_quantity(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        repo = PgOrderRepository(pool)
        order = _make_order(status=OrderStatus.FILLED)

        await repo.update(order)

        sql = conn.execute.call_args[0][0]
        assert "status" in sql
        assert "filled_quantity" in sql


# ---------------------------------------------------------------------------
# get_by_id
# ---------------------------------------------------------------------------

class TestGetById:
    async def test_get_by_id_returns_order(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        conn.fetchrow.return_value = _order_row()
        repo = PgOrderRepository(pool)

        result = await repo.get_by_id("order-001")

        assert isinstance(result, Order)
        assert result.order_id == "order-001"

    async def test_get_by_id_returns_none_when_not_found(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        conn.fetchrow.return_value = None
        repo = PgOrderRepository(pool)

        result = await repo.get_by_id("nonexistent")
        assert result is None


# ---------------------------------------------------------------------------
# get_pending_orders
# ---------------------------------------------------------------------------

class TestGetPendingOrders:
    async def test_get_pending_orders_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [
            _order_row("o1", "pending"),
            _order_row("o2", "submitted"),
        ]
        repo = PgOrderRepository(pool)

        result = await repo.get_pending_orders()

        assert isinstance(result, list)
        assert len(result) == 2
        assert all(isinstance(o, Order) for o in result)

    async def test_get_pending_orders_filters_by_non_terminal_status(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgOrderRepository(pool)

        await repo.get_pending_orders()

        sql = conn.fetch.call_args[0][0]
        assert "status" in sql


# ---------------------------------------------------------------------------
# get_orders_by_signal
# ---------------------------------------------------------------------------

class TestGetOrdersBySignal:
    async def test_get_orders_by_signal_returns_list(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = [_order_row()]
        repo = PgOrderRepository(pool)

        result = await repo.get_orders_by_signal("signal-001")

        assert isinstance(result, list)
        assert len(result) == 1

    async def test_get_orders_by_signal_queries_signal_id(self) -> None:
        from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
        pool, conn = _mock_pool()
        conn.fetch.return_value = []
        repo = PgOrderRepository(pool)

        await repo.get_orders_by_signal("signal-001")

        sql = conn.fetch.call_args[0][0]
        assert "signal_id" in sql
