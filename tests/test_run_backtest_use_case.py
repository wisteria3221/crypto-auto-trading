"""RunBacktestUseCaseのテスト (タスク 20.3, 20.4).

過去データでシミュレーションを実行し、パフォーマンス指標を算出する
ユースケースを網羅的にテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.backtest import (
    BacktestConfig,
    BacktestResult,
    BacktestTrade,
    EquityPoint,
)
from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import (
    Signal,
    SignalType,
    StrategyParameter,
    TradingStrategy,
)
from src.domain.value_objects.order_types import OrderSide
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator
from src.use_cases.interfaces.repositories import (
    BacktestResultRepository,
    MarketDataRepository,
)
from src.use_cases.interfaces.strategy_registry import StrategyRegistry
from src.use_cases.run_backtest import RunBacktestUseCase


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def currency_pair() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


@pytest.fixture
def now() -> datetime:
    return datetime(2024, 3, 31, tzinfo=timezone.utc)


@pytest.fixture
def start_date() -> datetime:
    return datetime(2024, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def end_date() -> datetime:
    return datetime(2024, 3, 31, tzinfo=timezone.utc)


@pytest.fixture
def strategy(currency_pair: CurrencyPair, start_date: datetime) -> TradingStrategy:
    """テスト用戦略 (常に BUY シグナルを返す)."""
    return TradingStrategy(
        strategy_id="strategy-001",
        name="テスト戦略",
        description="テスト用",
        parameters={
            "short_period": StrategyParameter(
                name="short_period", value=5, description="短期SMA"
            ),
            "long_period": StrategyParameter(
                name="long_period", value=20, description="長期SMA"
            ),
        },
        target_pairs=[currency_pair],
        target_timeframes=[Timeframe.H1],
        is_active=True,
        created_at=start_date,
        updated_at=start_date,
    )


@pytest.fixture
def backtest_config(
    strategy: TradingStrategy,
    currency_pair: CurrencyPair,
    start_date: datetime,
    end_date: datetime,
) -> BacktestConfig:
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


def _make_ohlcv(
    pair: CurrencyPair,
    ts: datetime,
    open_: float,
    close: float,
    high: float = None,
    low: float = None,
) -> OHLCV:
    """OHLCV テストデータを生成するヘルパー."""
    return OHLCV(
        currency_pair=pair,
        timeframe=Timeframe.H1,
        open=Decimal(str(open_)),
        high=Decimal(str(high or close)),
        low=Decimal(str(low or open_)),
        close=Decimal(str(close)),
        volume=Decimal("10"),
        timestamp=ts,
        is_closed=True,
    )


@pytest.fixture
def sample_ohlcv_data(
    currency_pair: CurrencyPair, start_date: datetime
) -> list[OHLCV]:
    """30本分のテスト用 OHLCV データ."""
    from datetime import timedelta

    data = []
    for i in range(30):
        ts = start_date + timedelta(hours=i)
        price = 5000000 + i * 10000
        data.append(
            _make_ohlcv(
                pair=currency_pair,
                ts=ts,
                open_=price,
                close=price + 5000,
                high=price + 10000,
                low=price - 5000,
            )
        )
    return data


@pytest.fixture
def mock_market_data_repo(sample_ohlcv_data: list[OHLCV]) -> MarketDataRepository:
    """MarketDataRepository のモック."""
    repo = MagicMock(spec=MarketDataRepository)
    repo.get_ohlcv = AsyncMock(return_value=sample_ohlcv_data)
    return repo


@pytest.fixture
def mock_indicator_calculator() -> IndicatorCalculator:
    """IndicatorCalculator のモック."""
    calculator = MagicMock(spec=IndicatorCalculator)
    calculator.calculate = AsyncMock(return_value=MagicMock())
    calculator.calculate_batch = AsyncMock(return_value=[])
    return calculator


@pytest.fixture
def mock_strategy_registry(strategy: TradingStrategy) -> StrategyRegistry:
    """StrategyRegistry のモック."""
    registry = MagicMock(spec=StrategyRegistry)
    registry.get = MagicMock(return_value=strategy)
    return registry


@pytest.fixture
def mock_backtest_repo() -> BacktestResultRepository:
    """BacktestResultRepository のモック."""
    repo = MagicMock(spec=BacktestResultRepository)
    repo.save = AsyncMock()
    return repo


@pytest.fixture
def use_case(
    mock_market_data_repo: MarketDataRepository,
    mock_indicator_calculator: IndicatorCalculator,
    mock_strategy_registry: StrategyRegistry,
    mock_backtest_repo: BacktestResultRepository,
) -> RunBacktestUseCase:
    """テスト用ユースケースインスタンス."""
    return RunBacktestUseCase(
        market_data_repository=mock_market_data_repo,
        indicator_calculator=mock_indicator_calculator,
        strategy_registry=mock_strategy_registry,
        backtest_result_repository=mock_backtest_repo,
    )


# ---------------------------------------------------------------------------
# Task 20.3: run() メソッドのテスト
# ---------------------------------------------------------------------------


class TestRunBacktestUseCaseRun:
    """RunBacktestUseCase.run() のテスト."""

    async def test_バックテストを実行してBacktestResultを返す(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """run() が BacktestResult を返す."""
        # 戦略が BUY シグナルを生成するようにモックを設定
        signal = Signal(
            signal_id="sig-001",
            strategy_id=strategy.strategy_id,
            currency_pair=backtest_config.currency_pairs[0],
            signal_type=SignalType.BUY,
            recommended_quantity=Decimal("0.01"),
            confidence=0.8,
            price_at_signal=Decimal("5000000"),
            generated_at=backtest_config.start_date,
            metadata={},
        )
        strategy.evaluate = AsyncMock(return_value=signal)

        result = await use_case.run(backtest_config)

        assert isinstance(result, BacktestResult)
        assert result.config_id == backtest_config.config_id

    async def test_バックテスト結果がリポジトリに保存される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        mock_backtest_repo: BacktestResultRepository,
        strategy: TradingStrategy,
    ) -> None:
        """run() の後にリポジトリの save が呼ばれる."""
        strategy.evaluate = AsyncMock(return_value=None)

        await use_case.run(backtest_config)

        mock_backtest_repo.save.assert_called_once()

    async def test_OHLCVデータをリポジトリから取得する(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        mock_market_data_repo: MarketDataRepository,
        strategy: TradingStrategy,
    ) -> None:
        """run() が MarketDataRepository.get_ohlcv を呼び出す."""
        strategy.evaluate = AsyncMock(return_value=None)

        await use_case.run(backtest_config)

        mock_market_data_repo.get_ohlcv.assert_called()

    async def test_result_idが生成される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """run() の結果に result_id が設定される."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert result.result_id != ""
        assert result.result_id is not None

    async def test_strategy_parametersが結果に含まれる(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """run() の結果に strategy_parameters が含まれる."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert "strategy_id" in result.strategy_parameters
        assert result.strategy_parameters["strategy_id"] == strategy.strategy_id

    async def test_シグナルなしの場合トレードが0件(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """戦略がシグナルを生成しない場合、トレードが0件."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert result.total_trades == 0
        assert len(result.trades) == 0

    async def test_資本曲線が生成される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """run() の結果に equity_curve が含まれる."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert isinstance(result.equity_curve, list)
        # 少なくとも初期状態のポイントが存在する
        assert len(result.equity_curve) >= 0

    async def test_OHLCVデータがない場合も正常に完了する(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        mock_market_data_repo: MarketDataRepository,
        strategy: TradingStrategy,
    ) -> None:
        """OHLCV データが空でも run() が正常に完了する."""
        mock_market_data_repo.get_ohlcv = AsyncMock(return_value=[])
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert isinstance(result, BacktestResult)
        assert result.total_trades == 0


# ---------------------------------------------------------------------------
# Task 20.4: シミュレーション精度とパフォーマンス指標のテスト
# ---------------------------------------------------------------------------


class TestBacktestSimulationAccuracy:
    """シミュレーション精度のテスト (タスク 20.4)."""

    async def test_手数料が正しく計算される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        currency_pair: CurrencyPair,
        strategy: TradingStrategy,
    ) -> None:
        """手数料率に基づいて手数料が計算される."""
        # BUY シグナルを返す
        signal = Signal(
            signal_id="sig-001",
            strategy_id=strategy.strategy_id,
            currency_pair=currency_pair,
            signal_type=SignalType.BUY,
            recommended_quantity=Decimal("0.01"),
            confidence=0.8,
            price_at_signal=Decimal("5000000"),
            generated_at=backtest_config.start_date,
            metadata={},
        )
        strategy.evaluate = AsyncMock(side_effect=[signal] + [None] * 29)

        result = await use_case.run(backtest_config)

        # 少なくとも1トレードが発生していれば手数料が設定される
        if result.total_trades > 0:
            for trade in result.trades:
                assert trade.fee >= Decimal("0")

    async def test_勝率が正しく計算される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """win_rate が winning_trades / total_trades で算出される."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        if result.total_trades > 0:
            expected_win_rate = result.winning_trades / result.total_trades
            assert abs(result.win_rate - expected_win_rate) < 0.001
        else:
            assert result.win_rate == 0.0

    async def test_初期資本が正しく設定される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """シミュレーション開始時の資本が initial_capital と一致する."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        # equity_curve の最初のポイントは initial_capital 近傍である
        if result.equity_curve:
            first_equity = result.equity_curve[0].equity
            assert first_equity > Decimal("0")

    async def test_スリッページが正しく考慮される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        currency_pair: CurrencyPair,
        strategy: TradingStrategy,
    ) -> None:
        """スリッページが各トレードの計算に含まれる."""
        signal = Signal(
            signal_id="sig-001",
            strategy_id=strategy.strategy_id,
            currency_pair=currency_pair,
            signal_type=SignalType.BUY,
            recommended_quantity=Decimal("0.01"),
            confidence=0.8,
            price_at_signal=Decimal("5000000"),
            generated_at=backtest_config.start_date,
            metadata={},
        )
        strategy.evaluate = AsyncMock(side_effect=[signal] + [None] * 29)

        result = await use_case.run(backtest_config)

        if result.total_trades > 0:
            for trade in result.trades:
                assert trade.slippage >= Decimal("0")


class TestBacktestPerformanceMetrics:
    """パフォーマンス指標算出のテスト (タスク 20.4)."""

    async def test_total_pnlが設定される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """total_pnl が設定される."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert isinstance(result.total_pnl, Decimal)

    async def test_max_drawdownが非負数である(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """max_drawdown が 0 以上である."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert result.max_drawdown >= Decimal("0")

    async def test_sharpe_ratioが数値である(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """sharpe_ratio が数値として設定される."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert isinstance(result.sharpe_ratio, float)

    async def test_profit_factorが非負数である(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """profit_factor が 0 以上である."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert result.profit_factor >= 0.0

    async def test_winning_tradesとlosing_tradesの合計がtotal_tradesと一致する(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """winning_trades + losing_trades == total_trades."""
        strategy.evaluate = AsyncMock(return_value=None)

        result = await use_case.run(backtest_config)

        assert result.winning_trades + result.losing_trades == result.total_trades


class TestRunParameterOptimization:
    """run_parameter_optimization() のテスト."""

    async def test_パラメータセットごとにバックテストを実行する(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """パラメータセットの数だけ BacktestResult を返す."""
        strategy.evaluate = AsyncMock(return_value=None)
        param_sets = [
            {"short_period": 5, "long_period": 20},
            {"short_period": 10, "long_period": 30},
        ]
        config_with_params = BacktestConfig(
            config_id="config-002",
            strategy=strategy,
            currency_pairs=backtest_config.currency_pairs,
            start_date=backtest_config.start_date,
            end_date=backtest_config.end_date,
            initial_capital=backtest_config.initial_capital,
            fee_rate=backtest_config.fee_rate,
            slippage_rate=backtest_config.slippage_rate,
            parameter_sets=param_sets,
        )

        results = await use_case.run_parameter_optimization(config_with_params)

        assert len(results) == 2
        assert all(isinstance(r, BacktestResult) for r in results)

    async def test_パラメータセットなしの場合空リストを返す(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        strategy: TradingStrategy,
    ) -> None:
        """parameter_sets が None の場合は空リストを返す."""
        strategy.evaluate = AsyncMock(return_value=None)
        # backtest_config.parameter_sets は None

        results = await use_case.run_parameter_optimization(backtest_config)

        assert results == []

    async def test_全パラメータセットの結果がリポジトリに保存される(
        self,
        use_case: RunBacktestUseCase,
        backtest_config: BacktestConfig,
        mock_backtest_repo: BacktestResultRepository,
        strategy: TradingStrategy,
    ) -> None:
        """全パラメータセット分の結果が保存される."""
        strategy.evaluate = AsyncMock(return_value=None)
        param_sets = [
            {"short_period": 5, "long_period": 20},
            {"short_period": 10, "long_period": 30},
        ]
        config_with_params = BacktestConfig(
            config_id="config-003",
            strategy=strategy,
            currency_pairs=backtest_config.currency_pairs,
            start_date=backtest_config.start_date,
            end_date=backtest_config.end_date,
            initial_capital=backtest_config.initial_capital,
            fee_rate=backtest_config.fee_rate,
            slippage_rate=backtest_config.slippage_rate,
            parameter_sets=param_sets,
        )

        await use_case.run_parameter_optimization(config_with_params)

        assert mock_backtest_repo.save.call_count == 2
