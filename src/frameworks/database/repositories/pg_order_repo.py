"""
PostgreSQL 注文 Repository 実装。

orders テーブルへの CRUD 操作を asyncpg コネクションプール経由で行う。
べき等キー (idempotency_key) を含む。
"""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.order import Order
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.use_cases.interfaces.repositories import OrderRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgOrderRepository(OrderRepository):
    """asyncpg ベースの OrderRepository 実装。"""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    async def save(self, order: Order) -> None:
        """注文を orders テーブルに INSERT する。"""
        sql = (
            "INSERT INTO orders "
            "(order_id, exchange_order_id, exchange_id, base_currency, quote_currency, "
            "order_type, side, quantity, price, stop_price, status, filled_quantity, "
            "average_fill_price, signal_id, error_message, created_at, updated_at, "
            "idempotency_key) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, "
            "$15, $16, $17, $18)"
        )
        idempotency_key = getattr(order, "idempotency_key", None)
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                order.order_id,
                order.exchange_order_id,
                order.exchange_id,
                order.currency_pair.base,
                order.currency_pair.quote,
                order.order_type.value,
                order.side.value,
                order.quantity,
                order.price,
                order.stop_price,
                order.status.value,
                order.filled_quantity,
                order.average_fill_price,
                order.signal_id,
                order.error_message,
                order.created_at,
                order.updated_at,
                idempotency_key,
            )

    # ------------------------------------------------------------------
    # update
    # ------------------------------------------------------------------
    async def update(self, order: Order) -> None:
        """注文のステータス・約定情報を UPDATE する。"""
        sql = (
            "UPDATE orders SET "
            "exchange_order_id = $2, status = $3, filled_quantity = $4, "
            "average_fill_price = $5, error_message = $6, updated_at = $7 "
            "WHERE order_id = $1"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                order.order_id,
                order.exchange_order_id,
                order.status.value,
                order.filled_quantity,
                order.average_fill_price,
                order.error_message,
                order.updated_at,
            )

    # ------------------------------------------------------------------
    # get_by_id
    # ------------------------------------------------------------------
    async def get_by_id(self, order_id: str) -> Optional[Order]:
        """注文 ID で注文を取得する。"""
        sql = (
            "SELECT order_id, exchange_order_id, exchange_id, base_currency, "
            "quote_currency, order_type, side, quantity, price, stop_price, "
            "status, filled_quantity, average_fill_price, signal_id, "
            "error_message, created_at, updated_at, idempotency_key "
            "FROM orders WHERE order_id = $1"
        )
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(sql, order_id)

        if row is None:
            return None
        return self._row_to_order(row)

    # ------------------------------------------------------------------
    # get_pending_orders
    # ------------------------------------------------------------------
    async def get_pending_orders(self) -> list[Order]:
        """未完了 (pending, submitted, partial) の注文一覧を取得する。"""
        sql = (
            "SELECT order_id, exchange_order_id, exchange_id, base_currency, "
            "quote_currency, order_type, side, quantity, price, stop_price, "
            "status, filled_quantity, average_fill_price, signal_id, "
            "error_message, created_at, updated_at, idempotency_key "
            "FROM orders "
            "WHERE status IN ($1, $2, $3) "
            "ORDER BY created_at ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                sql,
                OrderStatus.PENDING.value,
                OrderStatus.SUBMITTED.value,
                OrderStatus.PARTIAL.value,
            )

        return [self._row_to_order(row) for row in rows]

    # ------------------------------------------------------------------
    # get_orders_by_signal
    # ------------------------------------------------------------------
    async def get_orders_by_signal(self, signal_id: str) -> list[Order]:
        """シグナル ID に紐づく注文一覧を取得する。"""
        sql = (
            "SELECT order_id, exchange_order_id, exchange_id, base_currency, "
            "quote_currency, order_type, side, quantity, price, stop_price, "
            "status, filled_quantity, average_fill_price, signal_id, "
            "error_message, created_at, updated_at, idempotency_key "
            "FROM orders "
            "WHERE signal_id = $1 "
            "ORDER BY created_at ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, signal_id)

        return [self._row_to_order(row) for row in rows]

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_order(row: dict) -> Order:
        return Order(
            order_id=str(row["order_id"]),
            exchange_order_id=row["exchange_order_id"],
            currency_pair=CurrencyPair(
                base=row["base_currency"],
                quote=row["quote_currency"],
                exchange_id=row["exchange_id"],
            ),
            order_type=OrderType(row["order_type"]),
            side=OrderSide(row["side"]),
            quantity=row["quantity"],
            price=row["price"],
            stop_price=row["stop_price"],
            status=OrderStatus(row["status"]),
            filled_quantity=row["filled_quantity"],
            average_fill_price=row["average_fill_price"],
            signal_id=str(row["signal_id"]) if row["signal_id"] else None,
            exchange_id=row["exchange_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            error_message=row["error_message"],
            cancel_condition=None,
        )
