"""バックテスト結果リポジトリのテスト (タスク 20.1).

PgBacktestRepository の save / get_by_id / get_by_strategy メソッドを
asyncpg モック経由でテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.entities.backtest import (
    BacktestResult,
    BacktestTrade,
    EquityPoint,
)
from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.strategy import StrategyParameter, TradingStrategy
from src.domain.value_objects.order_types import OrderSide
from src.domain.value_objects.timeframe import Timeframe
from src.frameworks.database.repositories.pg_backtest_repo import (
    PgBacktestRepository,
)


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_pool() -> MagicMock:
    """asyncpg プールのモック."""
    pool = MagicMock()
    conn = AsyncMock()
    # コンテキストマネージャ対応
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=None)
    return pool


@pytest.fixture
def mock_conn(mock_pool: MagicMock) -> AsyncMock:
    """プールから取得したコネクションのモック."""
    return mock_pool.acquire.return_value.__aenter__.return_value


@pytest.fixture
def repo(mock_pool: MagicMock) -> PgBacktestRepository:
    """テスト用リポジトリインスタンス."""
    return PgBacktestRepository(mock_pool)


@pytest.fixture
def sample_trade() -> BacktestTrade:
    return BacktestTrade(
        entry_time=datetime(2024, 1, 10, tzinfo=timezone.utc),
        exit_time=datetime(2024, 1, 15, tzinfo=timezone.utc),
        side=OrderSide.BUY,
        entry_price=Decimal("5000000"),
        exit_price=Decimal("5200000"),
        quantity=Decimal("0.1"),
        pnl=Decimal("18000"),
        fee=Decimal("1000"),
        slippage=Decimal("1000"),
    )


@pytest.fixture
def sample_equity_point() -> EquityPoint:
    return EquityPoint(
        timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
        equity=Decimal("1000000"),
    )


@pytest.fixture
def sample_result(
    sample_trade: BacktestTrade,
    sample_equity_point: EquityPoint,
) -> BacktestResult:
    return BacktestResult(
        result_id="result-001",
        config_id="config-001",
        strategy_parameters={"short_period": 5, "long_period": 20, "strategy_id": "strategy-001"},
        total_pnl=Decimal("18000"),
        win_rate=1.0,
        max_drawdown=Decimal("0"),
        sharpe_ratio=2.5,
        profit_factor=18.0,
        total_trades=1,
        winning_trades=1,
        losing_trades=0,
        trades=[sample_trade],
        equity_curve=[sample_equity_point],
    )


# ---------------------------------------------------------------------------
# save テスト
# ---------------------------------------------------------------------------


class TestPgBacktestRepositorySave:
    """save メソッドのテスト."""

    async def test_バックテスト結果を保存できる(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
        sample_result: BacktestResult,
    ) -> None:
        """save() を呼び出すと execute が実行される."""
        mock_conn.execute = AsyncMock()

        await repo.save(sample_result)

        mock_conn.execute.assert_called_once()

    async def test_save時にresult_idがSQLに含まれる(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
        sample_result: BacktestResult,
    ) -> None:
        """save() の SQL に result_id が含まれる."""
        mock_conn.execute = AsyncMock()

        await repo.save(sample_result)

        call_args = mock_conn.execute.call_args
        # result_id が引数として渡される
        assert sample_result.result_id in str(call_args)

    async def test_save時にconfig_idがSQLに含まれる(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
        sample_result: BacktestResult,
    ) -> None:
        """save() の SQL に config_id が含まれる."""
        mock_conn.execute = AsyncMock()

        await repo.save(sample_result)

        call_args = mock_conn.execute.call_args
        assert sample_result.config_id in str(call_args)


# ---------------------------------------------------------------------------
# get_by_id テスト
# ---------------------------------------------------------------------------


class TestPgBacktestRepositoryGetById:
    """get_by_id メソッドのテスト."""

    async def test_存在するIDで結果を取得できる(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
        sample_result: BacktestResult,
    ) -> None:
        """get_by_id() が正しい BacktestResult を返す."""
        import json

        mock_conn.fetchrow = AsyncMock(
            return_value={
                "result_id": sample_result.result_id,
                "config_id": sample_result.config_id,
                "strategy_parameters": json.dumps(sample_result.strategy_parameters),
                "total_pnl": str(sample_result.total_pnl),
                "win_rate": sample_result.win_rate,
                "max_drawdown": str(sample_result.max_drawdown),
                "sharpe_ratio": sample_result.sharpe_ratio,
                "profit_factor": sample_result.profit_factor,
                "total_trades": sample_result.total_trades,
                "winning_trades": sample_result.winning_trades,
                "losing_trades": sample_result.losing_trades,
                "trades_json": json.dumps([]),
                "equity_curve_json": json.dumps([]),
            }
        )

        result = await repo.get_by_id(sample_result.result_id)

        assert result is not None
        assert result.result_id == sample_result.result_id
        assert result.config_id == sample_result.config_id
        assert result.total_pnl == sample_result.total_pnl
        assert result.win_rate == sample_result.win_rate

    async def test_存在しないIDでNoneを返す(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
    ) -> None:
        """get_by_id() が None を返す (行なし)."""
        mock_conn.fetchrow = AsyncMock(return_value=None)

        result = await repo.get_by_id("nonexistent-id")

        assert result is None

    async def test_get_by_idでfetchrowが呼ばれる(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
    ) -> None:
        """get_by_id() が fetchrow を呼び出す."""
        mock_conn.fetchrow = AsyncMock(return_value=None)

        await repo.get_by_id("result-001")

        mock_conn.fetchrow.assert_called_once()


# ---------------------------------------------------------------------------
# get_by_strategy テスト
# ---------------------------------------------------------------------------


class TestPgBacktestRepositoryGetByStrategy:
    """get_by_strategy メソッドのテスト."""

    async def test_戦略IDで結果一覧を取得できる(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
        sample_result: BacktestResult,
    ) -> None:
        """get_by_strategy() が BacktestResult のリストを返す."""
        import json

        row = {
            "result_id": sample_result.result_id,
            "config_id": sample_result.config_id,
            "strategy_parameters": json.dumps(sample_result.strategy_parameters),
            "total_pnl": str(sample_result.total_pnl),
            "win_rate": sample_result.win_rate,
            "max_drawdown": str(sample_result.max_drawdown),
            "sharpe_ratio": sample_result.sharpe_ratio,
            "profit_factor": sample_result.profit_factor,
            "total_trades": sample_result.total_trades,
            "winning_trades": sample_result.winning_trades,
            "losing_trades": sample_result.losing_trades,
            "trades_json": json.dumps([]),
            "equity_curve_json": json.dumps([]),
        }
        mock_conn.fetch = AsyncMock(return_value=[row])

        results = await repo.get_by_strategy("strategy-001")

        assert len(results) == 1
        assert results[0].result_id == sample_result.result_id

    async def test_結果が存在しない場合は空リストを返す(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
    ) -> None:
        """get_by_strategy() が空リストを返す."""
        mock_conn.fetch = AsyncMock(return_value=[])

        results = await repo.get_by_strategy("nonexistent-strategy")

        assert results == []

    async def test_get_by_strategyでfetchが呼ばれる(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
    ) -> None:
        """get_by_strategy() が fetch を呼び出す."""
        mock_conn.fetch = AsyncMock(return_value=[])

        await repo.get_by_strategy("strategy-001")

        mock_conn.fetch.assert_called_once()

    async def test_複数の結果を取得できる(
        self,
        repo: PgBacktestRepository,
        mock_conn: AsyncMock,
        sample_result: BacktestResult,
    ) -> None:
        """get_by_strategy() が複数の BacktestResult を返す."""
        import json

        row_template = {
            "config_id": sample_result.config_id,
            "strategy_parameters": json.dumps(sample_result.strategy_parameters),
            "total_pnl": str(sample_result.total_pnl),
            "win_rate": sample_result.win_rate,
            "max_drawdown": str(sample_result.max_drawdown),
            "sharpe_ratio": sample_result.sharpe_ratio,
            "profit_factor": sample_result.profit_factor,
            "total_trades": sample_result.total_trades,
            "winning_trades": sample_result.winning_trades,
            "losing_trades": sample_result.losing_trades,
            "trades_json": json.dumps([]),
            "equity_curve_json": json.dumps([]),
        }
        rows = [
            {**row_template, "result_id": "result-001"},
            {**row_template, "result_id": "result-002"},
        ]
        mock_conn.fetch = AsyncMock(return_value=rows)

        results = await repo.get_by_strategy("strategy-001")

        assert len(results) == 2
        assert results[0].result_id == "result-001"
        assert results[1].result_id == "result-002"
