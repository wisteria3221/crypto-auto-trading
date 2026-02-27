"""バックテストエンティティのテスト (タスク 20.2).

BacktestConfig, BacktestResult, BacktestTrade, EquityPoint エンティティを
網羅的にテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pytest

from src.domain.entities.backtest import (
    BacktestConfig,
    BacktestReport,
    BacktestResult,
    BacktestTrade,
    EquityPoint,
)
from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.strategy import (
    StrategyParameter,
    TradingStrategy,
)
from src.domain.value_objects.order_types import OrderSide
from src.domain.value_objects.timeframe import Timeframe


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def currency_pair() -> CurrencyPair:
    """テスト用通貨ペア."""
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


@pytest.fixture
def strategy(currency_pair: CurrencyPair) -> TradingStrategy:
    """テスト用戦略."""
    now = datetime.now(timezone.utc)
    return TradingStrategy(
        strategy_id="strategy-001",
        name="SMAクロスオーバー",
        description="短期・長期SMAのクロスオーバー戦略",
        parameters={
            "short_period": StrategyParameter(
                name="short_period", value=5, description="短期SMA期間"
            ),
            "long_period": StrategyParameter(
                name="long_period", value=20, description="長期SMA期間"
            ),
        },
        target_pairs=[currency_pair],
        target_timeframes=[Timeframe.H1],
        is_active=True,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def start_date() -> datetime:
    return datetime(2024, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def end_date() -> datetime:
    return datetime(2024, 3, 31, tzinfo=timezone.utc)


@pytest.fixture
def backtest_config(
    strategy: TradingStrategy,
    currency_pair: CurrencyPair,
    start_date: datetime,
    end_date: datetime,
) -> BacktestConfig:
    """テスト用バックテスト設定."""
    return BacktestConfig(
        config_id="config-001",
        strategy=strategy,
        currency_pairs=[currency_pair],
        start_date=start_date,
        end_date=end_date,
        initial_capital=Decimal("1000000"),
        fee_rate=Decimal("0.001"),
        slippage_rate=Decimal("0.001"),
    )


@pytest.fixture
def winning_trade(start_date: datetime) -> BacktestTrade:
    """勝ちトレードのサンプル."""
    return BacktestTrade(
        entry_time=datetime(2024, 1, 10, tzinfo=timezone.utc),
        exit_time=datetime(2024, 1, 15, tzinfo=timezone.utc),
        side=OrderSide.BUY,
        entry_price=Decimal("5000000"),
        exit_price=Decimal("5200000"),
        quantity=Decimal("0.1"),
        pnl=Decimal("18000"),  # (5200000 - 5000000) * 0.1 - fees
        fee=Decimal("1000"),
        slippage=Decimal("1000"),
    )


@pytest.fixture
def losing_trade() -> BacktestTrade:
    """負けトレードのサンプル."""
    return BacktestTrade(
        entry_time=datetime(2024, 2, 1, tzinfo=timezone.utc),
        exit_time=datetime(2024, 2, 5, tzinfo=timezone.utc),
        side=OrderSide.SELL,
        entry_price=Decimal("5100000"),
        exit_price=Decimal("5300000"),
        quantity=Decimal("0.05"),
        pnl=Decimal("-11000"),
        fee=Decimal("500"),
        slippage=Decimal("500"),
    )


@pytest.fixture
def equity_points(start_date: datetime) -> list[EquityPoint]:
    """資本曲線サンプル."""
    return [
        EquityPoint(
            timestamp=datetime(2024, 1, i + 1, tzinfo=timezone.utc),
            equity=Decimal(f"{1000000 + i * 1000}"),
        )
        for i in range(10)
    ]


@pytest.fixture
def backtest_result(
    backtest_config: BacktestConfig,
    winning_trade: BacktestTrade,
    losing_trade: BacktestTrade,
    equity_points: list[EquityPoint],
) -> BacktestResult:
    """テスト用バックテスト結果."""
    return BacktestResult(
        result_id="result-001",
        config_id=backtest_config.config_id,
        strategy_parameters={"short_period": 5, "long_period": 20},
        total_pnl=Decimal("7000"),
        win_rate=0.5,
        max_drawdown=Decimal("11000"),
        sharpe_ratio=1.2,
        profit_factor=1.636,
        total_trades=2,
        winning_trades=1,
        losing_trades=1,
        trades=[winning_trade, losing_trade],
        equity_curve=equity_points,
    )


# ---------------------------------------------------------------------------
# BacktestConfig テスト
# ---------------------------------------------------------------------------


class TestBacktestConfig:
    """BacktestConfig エンティティのテスト."""

    def test_正常なバックテスト設定を作成できる(
        self, backtest_config: BacktestConfig
    ) -> None:
        """必須フィールドが正しく設定される."""
        assert backtest_config.config_id == "config-001"
        assert backtest_config.initial_capital == Decimal("1000000")
        assert backtest_config.fee_rate == Decimal("0.001")
        assert backtest_config.slippage_rate == Decimal("0.001")

    def test_通貨ペアが正しく設定される(
        self,
        backtest_config: BacktestConfig,
        currency_pair: CurrencyPair,
    ) -> None:
        """currency_pairs フィールドが設定される."""
        assert len(backtest_config.currency_pairs) == 1
        assert backtest_config.currency_pairs[0] == currency_pair

    def test_開始日と終了日が正しく設定される(
        self,
        backtest_config: BacktestConfig,
        start_date: datetime,
        end_date: datetime,
    ) -> None:
        """start_date と end_date が設定される."""
        assert backtest_config.start_date == start_date
        assert backtest_config.end_date == end_date

    def test_戦略が正しく設定される(
        self, backtest_config: BacktestConfig, strategy: TradingStrategy
    ) -> None:
        """strategy フィールドが設定される."""
        assert backtest_config.strategy.strategy_id == strategy.strategy_id

    def test_parameter_setsのデフォルトはNone(
        self, backtest_config: BacktestConfig
    ) -> None:
        """parameter_sets はデフォルトで None."""
        assert backtest_config.parameter_sets is None

    def test_parameter_setsを設定できる(
        self,
        strategy: TradingStrategy,
        currency_pair: CurrencyPair,
        start_date: datetime,
        end_date: datetime,
    ) -> None:
        """パラメータ最適化用の parameter_sets を設定できる."""
        param_sets = [
            {"short_period": 5, "long_period": 20},
            {"short_period": 10, "long_period": 30},
        ]
        config = BacktestConfig(
            config_id="config-002",
            strategy=strategy,
            currency_pairs=[currency_pair],
            start_date=start_date,
            end_date=end_date,
            initial_capital=Decimal("1000000"),
            fee_rate=Decimal("0.001"),
            slippage_rate=Decimal("0.0005"),
            parameter_sets=param_sets,
        )
        assert config.parameter_sets == param_sets
        assert len(config.parameter_sets) == 2


# ---------------------------------------------------------------------------
# BacktestTrade テスト
# ---------------------------------------------------------------------------


class TestBacktestTrade:
    """BacktestTrade 値オブジェクトのテスト."""

    def test_勝ちトレードの属性が正しい(self, winning_trade: BacktestTrade) -> None:
        """BUY トレードの属性が正しく設定される."""
        assert winning_trade.side == OrderSide.BUY
        assert winning_trade.entry_price == Decimal("5000000")
        assert winning_trade.exit_price == Decimal("5200000")
        assert winning_trade.quantity == Decimal("0.1")
        assert winning_trade.pnl == Decimal("18000")
        assert winning_trade.fee == Decimal("1000")
        assert winning_trade.slippage == Decimal("1000")

    def test_負けトレードの属性が正しい(self, losing_trade: BacktestTrade) -> None:
        """SELL トレードでマイナスPnLが設定される."""
        assert losing_trade.side == OrderSide.SELL
        assert losing_trade.pnl == Decimal("-11000")

    def test_エントリー時刻と決済時刻が設定される(
        self, winning_trade: BacktestTrade
    ) -> None:
        """entry_time と exit_time が設定される."""
        assert winning_trade.entry_time < winning_trade.exit_time


# ---------------------------------------------------------------------------
# EquityPoint テスト
# ---------------------------------------------------------------------------


class TestEquityPoint:
    """EquityPoint 値オブジェクトのテスト."""

    def test_資本曲線ポイントを作成できる(self) -> None:
        """timestamp と equity が設定される."""
        ts = datetime(2024, 1, 1, tzinfo=timezone.utc)
        point = EquityPoint(timestamp=ts, equity=Decimal("1000000"))
        assert point.timestamp == ts
        assert point.equity == Decimal("1000000")


# ---------------------------------------------------------------------------
# BacktestResult テスト
# ---------------------------------------------------------------------------


class TestBacktestResult:
    """BacktestResult エンティティのテスト."""

    def test_正常なバックテスト結果を作成できる(
        self, backtest_result: BacktestResult
    ) -> None:
        """必須フィールドが正しく設定される."""
        assert backtest_result.result_id == "result-001"
        assert backtest_result.config_id == "config-001"
        assert backtest_result.total_pnl == Decimal("7000")
        assert backtest_result.win_rate == 0.5
        assert backtest_result.max_drawdown == Decimal("11000")
        assert backtest_result.sharpe_ratio == 1.2
        assert backtest_result.profit_factor == 1.636
        assert backtest_result.total_trades == 2
        assert backtest_result.winning_trades == 1
        assert backtest_result.losing_trades == 1

    def test_トレードリストが正しく設定される(
        self, backtest_result: BacktestResult
    ) -> None:
        """trades リストが設定される."""
        assert len(backtest_result.trades) == 2

    def test_資本曲線が正しく設定される(
        self, backtest_result: BacktestResult
    ) -> None:
        """equity_curve リストが設定される."""
        assert len(backtest_result.equity_curve) == 10

    def test_strategy_parametersが設定される(
        self, backtest_result: BacktestResult
    ) -> None:
        """strategy_parameters 辞書が設定される."""
        assert backtest_result.strategy_parameters["short_period"] == 5
        assert backtest_result.strategy_parameters["long_period"] == 20

    def test_レポートを生成できる(self, backtest_result: BacktestResult) -> None:
        """generate_report() が BacktestReport を返す."""
        report = backtest_result.generate_report()
        assert isinstance(report, BacktestReport)

    def test_レポートに必要な情報が含まれる(
        self, backtest_result: BacktestResult
    ) -> None:
        """BacktestReport に主要指標が含まれる."""
        report = backtest_result.generate_report()
        assert report.result_id == backtest_result.result_id
        assert report.total_pnl == backtest_result.total_pnl
        assert report.win_rate == backtest_result.win_rate
        assert report.max_drawdown == backtest_result.max_drawdown
        assert report.sharpe_ratio == backtest_result.sharpe_ratio
        assert report.profit_factor == backtest_result.profit_factor
        assert report.total_trades == backtest_result.total_trades
        assert report.winning_trades == backtest_result.winning_trades
        assert report.losing_trades == backtest_result.losing_trades

    def test_レポートに資本曲線が含まれる(
        self, backtest_result: BacktestResult
    ) -> None:
        """BacktestReport に equity_curve が含まれる."""
        report = backtest_result.generate_report()
        assert len(report.equity_curve) == len(backtest_result.equity_curve)

    def test_レポートにトレード一覧が含まれる(
        self, backtest_result: BacktestResult
    ) -> None:
        """BacktestReport に trades が含まれる."""
        report = backtest_result.generate_report()
        assert len(report.trades) == len(backtest_result.trades)

    def test_ゼロトレードの結果を作成できる(
        self,
        equity_points: list[EquityPoint],
    ) -> None:
        """トレードがない場合も BacktestResult を作成できる."""
        result = BacktestResult(
            result_id="result-empty",
            config_id="config-001",
            strategy_parameters={},
            total_pnl=Decimal("0"),
            win_rate=0.0,
            max_drawdown=Decimal("0"),
            sharpe_ratio=0.0,
            profit_factor=0.0,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            trades=[],
            equity_curve=equity_points,
        )
        assert result.total_trades == 0
        assert result.win_rate == 0.0
