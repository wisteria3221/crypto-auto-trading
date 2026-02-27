"""
PostgreSQL ポートフォリオ Repository 実装。

portfolio_snapshots テーブルと pnl_records (portfolio_snapshots を兼用) への
CRUD 操作を asyncpg コネクションプール経由で行う。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.portfolio import (
    Balance,
    PnLRecord,
    Portfolio,
    PortfolioSnapshot,
    SnapshotPeriod,
)
from src.use_cases.interfaces.repositories import PortfolioRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgPortfolioRepository(PortfolioRepository):
    """asyncpg ベースの PortfolioRepository 実装。"""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    async def save(self, portfolio: Portfolio) -> None:
        """ポートフォリオの現在状態をスナップショットとして保存する。"""
        positions_summary = {}
        for pos in portfolio.positions:
            key = pos.currency_pair.symbol
            positions_summary[key] = str(pos.quantity)

        sql = (
            "INSERT INTO portfolio_snapshots "
            "(snapshot_id, total_equity, positions_summary, period, timestamp) "
            "VALUES ($1, $2, $3, $4, $5)"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                portfolio.portfolio_id,
                portfolio.total_equity(),
                json.dumps(positions_summary),
                "daily",
                datetime.now(),
            )

    # ------------------------------------------------------------------
    # get_current
    # ------------------------------------------------------------------
    async def get_current(self) -> Portfolio:
        """最新のポートフォリオスナップショットからポートフォリオを復元する。"""
        sql = (
            "SELECT snapshot_id, total_equity, positions_summary, period, timestamp "
            "FROM portfolio_snapshots "
            "ORDER BY timestamp DESC LIMIT 1"
        )
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(sql)

        if row is None:
            return Portfolio(
                portfolio_id="default",
                positions=[],
                balances={},
                base_currency="USDT",
            )

        portfolio_id = str(row["snapshot_id"]) if row.get("portfolio_id") is None else str(row["portfolio_id"])
        return Portfolio(
            portfolio_id=portfolio_id,
            positions=[],
            balances={},
            base_currency="USDT",
            initial_capital=row["total_equity"],
        )

    # ------------------------------------------------------------------
    # save_snapshot
    # ------------------------------------------------------------------
    async def save_snapshot(self, snapshot: PortfolioSnapshot) -> None:
        """PortfolioSnapshot を portfolio_snapshots テーブルに INSERT する。"""
        positions_json = json.dumps(
            {k: str(v) for k, v in snapshot.positions_summary.items()}
        )
        sql = (
            "INSERT INTO portfolio_snapshots "
            "(snapshot_id, total_equity, positions_summary, period, timestamp) "
            "VALUES ($1, $2, $3, $4, $5)"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                snapshot.snapshot_id,
                snapshot.total_equity,
                positions_json,
                snapshot.period.value,
                snapshot.timestamp,
            )

    # ------------------------------------------------------------------
    # get_snapshots
    # ------------------------------------------------------------------
    async def get_snapshots(
        self,
        period: SnapshotPeriod,
        start: datetime,
        end: datetime,
    ) -> list[PortfolioSnapshot]:
        """指定期間のスナップショット一覧を取得する。"""
        sql = (
            "SELECT snapshot_id, total_equity, positions_summary, period, timestamp "
            "FROM portfolio_snapshots "
            "WHERE period = $1 AND timestamp >= $2 AND timestamp <= $3 "
            "ORDER BY timestamp ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, period.value, start, end)

        return [self._row_to_snapshot(row) for row in rows]

    # ------------------------------------------------------------------
    # save_pnl_record
    # ------------------------------------------------------------------
    async def save_pnl_record(self, record: PnLRecord) -> None:
        """PnL レコードを保存する。

        portfolio_snapshots テーブルに PnL 情報をスナップショットとして保存する。
        将来的に専用テーブルに分離する場合はこのメソッドを変更する。
        """
        positions_summary = {
            record.currency_pair.symbol: str(record.realized_pnl),
        }
        sql = (
            "INSERT INTO portfolio_snapshots "
            "(snapshot_id, total_equity, positions_summary, period, timestamp) "
            "VALUES ($1, $2, $3, $4, $5)"
        )
        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                record.record_id,
                record.realized_pnl + record.unrealized_pnl,
                json.dumps(positions_summary),
                record.period.value,
                record.start_date,
            )

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_snapshot(row: dict) -> PortfolioSnapshot:
        raw_summary = row["positions_summary"]
        if isinstance(raw_summary, str):
            raw_summary = json.loads(raw_summary)

        positions_summary = {
            k: Decimal(str(v)) for k, v in (raw_summary or {}).items()
        }

        return PortfolioSnapshot(
            snapshot_id=str(row["snapshot_id"]),
            portfolio_id=str(row.get("portfolio_id", row["snapshot_id"])),
            total_equity=row["total_equity"],
            positions_summary=positions_summary,
            timestamp=row["timestamp"],
            period=SnapshotPeriod(row["period"]),
        )
