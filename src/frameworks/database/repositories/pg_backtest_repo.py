"""
PostgreSQL バックテスト結果 Repository 実装 (タスク 20.1).

backtest_results テーブルへのバックテスト結果の保存・取得を
asyncpg コネクションプール経由で行う。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

from src.domain.entities.backtest import (
    BacktestResult,
    BacktestTrade,
    EquityPoint,
)
from src.domain.value_objects.order_types import OrderSide
from src.use_cases.interfaces.repositories import BacktestResultRepository

if TYPE_CHECKING:
    import asyncpg

logger = logging.getLogger(__name__)


class PgBacktestRepository(BacktestResultRepository):
    """asyncpg ベースの BacktestResultRepository 実装.

    backtest_results テーブルに対して CRUD 操作を行う。
    trades と equity_curve は JSON カラムに直列化して保存する。
    """

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    # ------------------------------------------------------------------
    # save
    # ------------------------------------------------------------------
    async def save(self, result: BacktestResult) -> None:
        """バックテスト結果を backtest_results テーブルに保存する.

        既存の result_id が存在する場合は UPSERT して上書きする。

        Args:
            result: 保存する BacktestResult エンティティ
        """
        trades_json = json.dumps(
            [self._trade_to_dict(t) for t in result.trades],
            default=str,
        )
        equity_curve_json = json.dumps(
            [self._equity_point_to_dict(ep) for ep in result.equity_curve],
            default=str,
        )
        strategy_parameters_json = json.dumps(result.strategy_parameters, default=str)

        sql = (
            "INSERT INTO backtest_results "
            "(result_id, config_id, strategy_parameters, total_pnl, win_rate, "
            "max_drawdown, sharpe_ratio, profit_factor, total_trades, "
            "winning_trades, losing_trades, trades_json, equity_curve_json) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13) "
            "ON CONFLICT (result_id) DO UPDATE SET "
            "config_id = EXCLUDED.config_id, "
            "strategy_parameters = EXCLUDED.strategy_parameters, "
            "total_pnl = EXCLUDED.total_pnl, "
            "win_rate = EXCLUDED.win_rate, "
            "max_drawdown = EXCLUDED.max_drawdown, "
            "sharpe_ratio = EXCLUDED.sharpe_ratio, "
            "profit_factor = EXCLUDED.profit_factor, "
            "total_trades = EXCLUDED.total_trades, "
            "winning_trades = EXCLUDED.winning_trades, "
            "losing_trades = EXCLUDED.losing_trades, "
            "trades_json = EXCLUDED.trades_json, "
            "equity_curve_json = EXCLUDED.equity_curve_json"
        )

        async with self._pool.acquire() as conn:
            await conn.execute(
                sql,
                result.result_id,
                result.config_id,
                strategy_parameters_json,
                result.total_pnl,
                result.win_rate,
                result.max_drawdown,
                result.sharpe_ratio,
                result.profit_factor,
                result.total_trades,
                result.winning_trades,
                result.losing_trades,
                trades_json,
                equity_curve_json,
            )

        logger.info(
            f"バックテスト結果を保存しました: result_id={result.result_id},"
            f" config_id={result.config_id},"
            f" total_trades={result.total_trades}"
        )

    # ------------------------------------------------------------------
    # get_by_id
    # ------------------------------------------------------------------
    async def get_by_id(self, result_id: str) -> Optional[BacktestResult]:
        """result_id でバックテスト結果を取得する.

        Args:
            result_id: 取得する結果の ID

        Returns:
            見つかった場合は BacktestResult、存在しない場合は None
        """
        sql = (
            "SELECT result_id, config_id, strategy_parameters, total_pnl, win_rate, "
            "max_drawdown, sharpe_ratio, profit_factor, total_trades, "
            "winning_trades, losing_trades, trades_json, equity_curve_json "
            "FROM backtest_results "
            "WHERE result_id = $1"
        )
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(sql, result_id)

        if row is None:
            return None

        return self._row_to_result(row)

    # ------------------------------------------------------------------
    # get_by_strategy
    # ------------------------------------------------------------------
    async def get_by_strategy(self, strategy_id: str) -> list[BacktestResult]:
        """strategy_id でバックテスト結果の一覧を取得する.

        strategy_parameters の JSON カラムに strategy_id が含まれる行を取得する。

        Args:
            strategy_id: 取得する戦略の ID

        Returns:
            対応する BacktestResult のリスト (昇順)
        """
        sql = (
            "SELECT result_id, config_id, strategy_parameters, total_pnl, win_rate, "
            "max_drawdown, sharpe_ratio, profit_factor, total_trades, "
            "winning_trades, losing_trades, trades_json, equity_curve_json "
            "FROM backtest_results "
            "WHERE strategy_parameters::jsonb ->> 'strategy_id' = $1 "
            "ORDER BY result_id ASC"
        )
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, strategy_id)

        return [self._row_to_result(row) for row in rows]

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _trade_to_dict(trade: BacktestTrade) -> dict[str, Any]:
        """BacktestTrade を JSON 直列化可能な辞書に変換する."""
        return {
            "entry_time": trade.entry_time.isoformat(),
            "exit_time": trade.exit_time.isoformat(),
            "side": trade.side.value,
            "entry_price": str(trade.entry_price),
            "exit_price": str(trade.exit_price),
            "quantity": str(trade.quantity),
            "pnl": str(trade.pnl),
            "fee": str(trade.fee),
            "slippage": str(trade.slippage),
        }

    @staticmethod
    def _dict_to_trade(d: dict[str, Any]) -> BacktestTrade:
        """辞書から BacktestTrade を復元する."""
        return BacktestTrade(
            entry_time=datetime.fromisoformat(d["entry_time"]),
            exit_time=datetime.fromisoformat(d["exit_time"]),
            side=OrderSide(d["side"]),
            entry_price=Decimal(d["entry_price"]),
            exit_price=Decimal(d["exit_price"]),
            quantity=Decimal(d["quantity"]),
            pnl=Decimal(d["pnl"]),
            fee=Decimal(d["fee"]),
            slippage=Decimal(d["slippage"]),
        )

    @staticmethod
    def _equity_point_to_dict(ep: EquityPoint) -> dict[str, Any]:
        """EquityPoint を JSON 直列化可能な辞書に変換する."""
        return {
            "timestamp": ep.timestamp.isoformat(),
            "equity": str(ep.equity),
        }

    @staticmethod
    def _dict_to_equity_point(d: dict[str, Any]) -> EquityPoint:
        """辞書から EquityPoint を復元する."""
        return EquityPoint(
            timestamp=datetime.fromisoformat(d["timestamp"]),
            equity=Decimal(d["equity"]),
        )

    @classmethod
    def _row_to_result(cls, row: dict) -> BacktestResult:
        """DB 行から BacktestResult を復元する."""
        # strategy_parameters の JSON を辞書に変換する
        raw_params = row["strategy_parameters"]
        if isinstance(raw_params, str):
            strategy_parameters = json.loads(raw_params)
        else:
            strategy_parameters = dict(raw_params) if raw_params else {}

        # trades の JSON を復元する
        raw_trades = row.get("trades_json", "[]")
        if isinstance(raw_trades, str):
            trades_list = json.loads(raw_trades)
        else:
            trades_list = raw_trades or []
        trades = [cls._dict_to_trade(t) for t in trades_list]

        # equity_curve の JSON を復元する
        raw_equity = row.get("equity_curve_json", "[]")
        if isinstance(raw_equity, str):
            equity_list = json.loads(raw_equity)
        else:
            equity_list = raw_equity or []
        equity_curve = [cls._dict_to_equity_point(ep) for ep in equity_list]

        return BacktestResult(
            result_id=str(row["result_id"]),
            config_id=str(row["config_id"]),
            strategy_parameters=strategy_parameters,
            total_pnl=Decimal(str(row["total_pnl"])),
            win_rate=float(row["win_rate"]),
            max_drawdown=Decimal(str(row["max_drawdown"])),
            sharpe_ratio=float(row["sharpe_ratio"]),
            profit_factor=float(row["profit_factor"]),
            total_trades=int(row["total_trades"]),
            winning_trades=int(row["winning_trades"]),
            losing_trades=int(row["losing_trades"]),
            trades=trades,
            equity_curve=equity_curve,
        )
