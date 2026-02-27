"""
PostgreSQL ポジション Repository 実装。

positions テーブルへの CRUD 操作を asyncpg コネクションプール経由で行う。
"""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.portfolio import Position
from src.use_cases.interfaces.repositories import PositionRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgPositionRepository(PositionRepository):
    """asyncpg ベースの PositionRepository 実装。"""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    async def save(self, position: Position) -> None:
        """ポジションを positions テーブルに INSERT する。"""
        sql = (
            "INSERT INTO positions "
            "(position_id, exchange_id, base_currency, quote_currency, side, "
            "quantity, entry_price, stop_loss_price, opened_at) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                position.position_id,
                position.exchange_id,
                position.currency_pair.base,
                position.currency_pair.quote,
                position.side,
                position.quantity,
                position.entry_price,
                position.stop_loss_price,
                position.opened_at,
            )

    # ------------------------------------------------------------------
    # update
    # ------------------------------------------------------------------
    async def update(self, position: Position) -> None:
        """ポジションの数量・ストップロス等を UPDATE する。"""
        sql = (
            "UPDATE positions SET "
            "quantity = $2, stop_loss_price = $3, side = $4 "
            "WHERE position_id = $1"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                position.position_id,
                position.quantity,
                position.stop_loss_price,
                position.side,
            )

    # ------------------------------------------------------------------
    # get_open_positions
    # ------------------------------------------------------------------
    async def get_open_positions(self) -> list[Position]:
        """オープンポジション (closed_at IS NULL) を取得する。"""
        sql = (
            "SELECT position_id, exchange_id, base_currency, quote_currency, "
            "side, quantity, entry_price, stop_loss_price, opened_at, closed_at "
            "FROM positions "
            "WHERE closed_at IS NULL "
            "ORDER BY opened_at ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql)

        return [self._row_to_position(row) for row in rows]

    # ------------------------------------------------------------------
    # get_by_pair
    # ------------------------------------------------------------------
    async def get_by_pair(self, pair: CurrencyPair) -> list[Position]:
        """通貨ペアに紐づくポジション一覧を取得する。"""
        sql = (
            "SELECT position_id, exchange_id, base_currency, quote_currency, "
            "side, quantity, entry_price, stop_loss_price, opened_at, closed_at "
            "FROM positions "
            "WHERE exchange_id = $1 AND base_currency = $2 AND quote_currency = $3 "
            "ORDER BY opened_at ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, pair.exchange_id, pair.base, pair.quote)

        return [self._row_to_position(row) for row in rows]

    # ------------------------------------------------------------------
    # get_by_exchange
    # ------------------------------------------------------------------
    async def get_by_exchange(self, exchange_id: str) -> list[Position]:
        """取引所 ID に紐づくポジション一覧を取得する。"""
        sql = (
            "SELECT position_id, exchange_id, base_currency, quote_currency, "
            "side, quantity, entry_price, stop_loss_price, opened_at, closed_at "
            "FROM positions "
            "WHERE exchange_id = $1 "
            "ORDER BY opened_at ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, exchange_id)

        return [self._row_to_position(row) for row in rows]

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_position(row: dict) -> Position:
        return Position(
            position_id=str(row["position_id"]),
            currency_pair=CurrencyPair(
                base=row["base_currency"],
                quote=row["quote_currency"],
                exchange_id=row["exchange_id"],
            ),
            exchange_id=row["exchange_id"],
            side=row["side"],
            quantity=row["quantity"],
            entry_price=row["entry_price"],
            current_price=row["entry_price"],  # 最新価格は外部で更新される
            unrealized_pnl=Decimal("0"),
            stop_loss_price=row["stop_loss_price"],
            opened_at=row["opened_at"],
        )
