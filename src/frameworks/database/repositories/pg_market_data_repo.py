"""
PostgreSQL マーケットデータ Repository 実装。

TimescaleDB ハイパーテーブル (ticks, ohlcv) への効率的な読み書きを
asyncpg コネクションプール経由で行う。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from src.domain.entities.market_data import (
    CurrencyPair,
    OHLCV,
    OrderBook,
    OrderBookEntry,
    Tick,
)
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.interfaces.repositories import MarketDataRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgMarketDataRepository(MarketDataRepository):
    """asyncpg ベースの MarketDataRepository 実装。"""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # save_tick
    # ------------------------------------------------------------------
    async def save_tick(self, tick: Tick) -> None:
        """ティックデータを ticks ハイパーテーブルに保存する。"""
        sql = (
            "INSERT INTO ticks "
            "(timestamp, exchange_id, base_currency, quote_currency, price, volume, bid, ask) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8)"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                tick.timestamp,
                tick.exchange_id,
                tick.currency_pair.base,
                tick.currency_pair.quote,
                tick.price,
                tick.volume,
                tick.bid,
                tick.ask,
            )

    # ------------------------------------------------------------------
    # save_ohlcv
    # ------------------------------------------------------------------
    async def save_ohlcv(self, ohlcv: OHLCV) -> None:
        """OHLCV データを ohlcv ハイパーテーブルに UPSERT する。

        ユニーク制約 (exchange_id, base_currency, quote_currency, timeframe, timestamp) に
        衝突した場合は UPDATE する。
        """
        sql = (
            "INSERT INTO ohlcv "
            "(timestamp, exchange_id, base_currency, quote_currency, timeframe, "
            '"open", high, low, close, volume, is_closed) '
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11) "
            "ON CONFLICT (exchange_id, base_currency, quote_currency, timeframe, timestamp) "
            "DO UPDATE SET "
            '"open" = EXCLUDED."open", high = EXCLUDED.high, low = EXCLUDED.low, '
            "close = EXCLUDED.close, volume = EXCLUDED.volume, is_closed = EXCLUDED.is_closed"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                ohlcv.timestamp,
                ohlcv.currency_pair.exchange_id,
                ohlcv.currency_pair.base,
                ohlcv.currency_pair.quote,
                ohlcv.timeframe.value,
                ohlcv.open,
                ohlcv.high,
                ohlcv.low,
                ohlcv.close,
                ohlcv.volume,
                ohlcv.is_closed,
            )

    # ------------------------------------------------------------------
    # save_orderbook
    # ------------------------------------------------------------------
    async def save_orderbook(self, orderbook: OrderBook) -> None:
        """板情報のスナップショットをティックとして保存する。

        ベストビッド/アスクを tick レコードとして保存し、
        板全体は JSON として別途保存する実装も将来的に検討可能。
        """
        if not orderbook.bids or not orderbook.asks:
            return

        best_bid = orderbook.bids[0].price
        best_ask = orderbook.asks[0].price
        mid_price = (best_bid + best_ask) / 2
        total_volume = sum(e.amount for e in orderbook.bids) + sum(
            e.amount for e in orderbook.asks
        )

        sql = (
            "INSERT INTO ticks "
            "(timestamp, exchange_id, base_currency, quote_currency, price, volume, bid, ask) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8)"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                orderbook.timestamp,
                orderbook.exchange_id,
                orderbook.currency_pair.base,
                orderbook.currency_pair.quote,
                mid_price,
                total_volume,
                best_bid,
                best_ask,
            )

    # ------------------------------------------------------------------
    # get_ohlcv
    # ------------------------------------------------------------------
    async def get_ohlcv(
        self,
        pair: CurrencyPair,
        timeframe: Timeframe,
        start: datetime,
        end: datetime,
    ) -> list[OHLCV]:
        """指定期間の OHLCV データを取得する。"""
        sql = (
            "SELECT timestamp, exchange_id, base_currency, quote_currency, "
            'timeframe, "open", high, low, close, volume, is_closed '
            "FROM ohlcv "
            "WHERE exchange_id = $1 AND base_currency = $2 AND quote_currency = $3 "
            "AND timeframe = $4 AND timestamp >= $5 AND timestamp <= $6 "
            "ORDER BY timestamp ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                sql,
                pair.exchange_id,
                pair.base,
                pair.quote,
                timeframe.value,
                start,
                end,
            )

        return [self._row_to_ohlcv(row) for row in rows]

    # ------------------------------------------------------------------
    # get_latest_tick
    # ------------------------------------------------------------------
    async def get_latest_tick(self, pair: CurrencyPair) -> Optional[Tick]:
        """指定通貨ペアの最新ティックを取得する。"""
        sql = (
            "SELECT timestamp, exchange_id, base_currency, quote_currency, "
            "price, volume, bid, ask "
            "FROM ticks "
            "WHERE exchange_id = $1 AND base_currency = $2 AND quote_currency = $3 "
            "ORDER BY timestamp DESC "
            "LIMIT 1"
        )
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(sql, pair.exchange_id, pair.base, pair.quote)

        if row is None:
            return None
        return self._row_to_tick(row)

    # ------------------------------------------------------------------
    # get_ticks
    # ------------------------------------------------------------------
    async def get_ticks(
        self, pair: CurrencyPair, start: datetime, end: datetime
    ) -> list[Tick]:
        """指定期間のティックデータを取得する。"""
        sql = (
            "SELECT timestamp, exchange_id, base_currency, quote_currency, "
            "price, volume, bid, ask "
            "FROM ticks "
            "WHERE exchange_id = $1 AND base_currency = $2 AND quote_currency = $3 "
            "AND timestamp >= $4 AND timestamp <= $5 "
            "ORDER BY timestamp ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                sql,
                pair.exchange_id,
                pair.base,
                pair.quote,
                start,
                end,
            )

        return [self._row_to_tick(row) for row in rows]

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_tick(row: dict) -> Tick:
        return Tick(
            currency_pair=CurrencyPair(
                base=row["base_currency"],
                quote=row["quote_currency"],
                exchange_id=row["exchange_id"],
            ),
            price=row["price"],
            volume=row["volume"],
            timestamp=row["timestamp"],
            bid=row["bid"],
            ask=row["ask"],
            exchange_id=row["exchange_id"],
        )

    @staticmethod
    def _row_to_ohlcv(row: dict) -> OHLCV:
        return OHLCV(
            currency_pair=CurrencyPair(
                base=row["base_currency"],
                quote=row["quote_currency"],
                exchange_id=row["exchange_id"],
            ),
            timeframe=Timeframe(row["timeframe"]),
            open=row["open"],
            high=row["high"],
            low=row["low"],
            close=row["close"],
            volume=row["volume"],
            timestamp=row["timestamp"],
            is_closed=row["is_closed"],
        )
