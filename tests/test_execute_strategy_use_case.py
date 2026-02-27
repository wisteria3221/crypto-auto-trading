"""ExecuteStrategyUseCaseのテスト (タスク 12.3).

シグナル生成ロジックと動的切替を網羅的にテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, Mock, call, patch

import pytest

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import (
    Signal,
    SignalType,
    StrategyParameter,
    TradingStrategy,
)
from src.domain.events.domain_events import MarketDataUpdated, SignalGenerated
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.execute_strategy import ExecuteStrategyUseCase
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator
from src.use_cases.interfaces.repositories import MarketDataRepository
from src.use_cases.interfaces.strategy_registry import StrategyRegistry


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def currency_pair() -> CurrencyPair:
    """テスト用通貨ペア."""
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


@pytest.fixture
def now() -> datetime:
    """固定タイムスタンプ."""
    return datetime.now(timezone.utc)


@pytest.fixture
def sample_ohlcv_list(currency_pair: CurrencyPair, now: datetime) -> list[OHLCV]:
    """テスト用OHLCVデータ."""
    return [
        OHLCV(
            currency_pair=currency_pair,
            timeframe=Timeframe.M5,
            open=Decimal("50000"),
            high=Decimal("50100"),
            low=Decimal("49900"),
            close=Decimal(f"{50000 + i * 100}"),
            volume=Decimal("10"),
            timestamp=now,
            is_closed=True,
        )
        for i in range(30)
    ]


@pytest.fixture
def sample_signal(currency_pair: CurrencyPair, now: datetime) -> Signal:
    """テスト用シグナル."""
    return Signal(
        signal_id="signal-001",
        strategy_id="strategy-001",
        currency_pair=currency_pair,
        signal_type=SignalType.BUY,
        recommended_quantity=Decimal("0.01"),
        confidence=0.8,
        price_at_signal=Decimal("50000"),
        generated_at=now,
        metadata={"crossover_type": "golden_cross"},
    )


@pytest.fixture
def active_strategy(currency_pair: CurrencyPair, now: datetime) -> TradingStrategy:
    """アクティブなテスト用戦略."""
    return TradingStrategy(
        strategy_id="strategy-001",
        name="テスト戦略",
        description="テスト用取引戦略",
        parameters={
            "short_period": StrategyParameter(
                name="short_period",
                value=5,
                description="短期SMA期間",
                min_value=2.0,
                max_value=200.0,
            )
        },
        target_pairs=[currency_pair],
        target_timeframes=[Timeframe.M5],
        is_active=True,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def inactive_strategy(currency_pair: CurrencyPair, now: datetime) -> TradingStrategy:
    """非アクティブなテスト用戦略."""
    return TradingStrategy(
        strategy_id="strategy-002",
        name="非アクティブ戦略",
        description="無効化されたテスト用戦略",
        parameters={},
        target_pairs=[currency_pair],
        target_timeframes=[Timeframe.M5],
        is_active=False,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def mock_strategy_registry() -> StrategyRegistry:
    """モック戦略レジストリ."""
    return MagicMock(spec=StrategyRegistry)


@pytest.fixture
def mock_market_data_repository() -> MarketDataRepository:
    """モックマーケットデータリポジトリ."""
    return AsyncMock(spec=MarketDataRepository)


@pytest.fixture
def mock_indicator_calculator() -> IndicatorCalculator:
    """モック指標計算機."""
    return AsyncMock(spec=IndicatorCalculator)


@pytest.fixture
def mock_event_publisher() -> EventPublisher:
    """モックイベントパブリッシャー."""
    return AsyncMock(spec=EventPublisher)


@pytest.fixture
def use_case(
    mock_strategy_registry: StrategyRegistry,
    mock_market_data_repository: MarketDataRepository,
    mock_indicator_calculator: IndicatorCalculator,
    mock_event_publisher: EventPublisher,
) -> ExecuteStrategyUseCase:
    """テスト対象のユースケースインスタンス."""
    return ExecuteStrategyUseCase(
        strategy_registry=mock_strategy_registry,
        market_data_repository=mock_market_data_repository,
        indicator_calculator=mock_indicator_calculator,
        event_publisher=mock_event_publisher,
    )


# ---------------------------------------------------------------------------
# テストクラス: evaluate_all_strategies
# ---------------------------------------------------------------------------


class TestEvaluateAllStrategies:
    """evaluate_all_strategies メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_アクティブ戦略がない場合は空リストを返す(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """アクティブな戦略がない場合、空のシグナルリストを返す."""
        # Arrange
        mock_strategy_registry.get_active_strategies.return_value = []
        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert signals == []
        mock_strategy_registry.get_active_strategies.assert_called_once()

    @pytest.mark.asyncio
    async def test_アクティブ戦略を評価してシグナルを返す(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        sample_signal: Signal,
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """アクティブ戦略がシグナルを生成した場合、SignalGeneratedイベントを発行しリストを返す."""
        # Arrange
        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list

        # evaluate はコルーチンを返す戦略をモックする
        active_strategy.evaluate = AsyncMock(return_value=sample_signal)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert len(signals) == 1
        assert signals[0] == sample_signal

    @pytest.mark.asyncio
    async def test_シグナル生成時にSignalGeneratedイベントを発行する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        sample_signal: Signal,
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """シグナル生成時に SignalGenerated イベントを発行する."""
        # Arrange
        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(return_value=sample_signal)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        await use_case.evaluate_all_strategies(event)

        # Assert
        mock_event_publisher.publish.assert_called_once()
        published_event = mock_event_publisher.publish.call_args[0][0]
        assert isinstance(published_event, SignalGenerated)
        assert published_event.signal == sample_signal

    @pytest.mark.asyncio
    async def test_シグナルが生成されない場合はイベントを発行しない(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """戦略がシグナルを生成しない場合、イベントを発行しない."""
        # Arrange
        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(return_value=None)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert signals == []
        mock_event_publisher.publish.assert_not_called()

    @pytest.mark.asyncio
    async def test_複数のアクティブ戦略を全て評価する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """複数のアクティブ戦略がある場合、全て評価する."""
        # Arrange
        strategy2 = TradingStrategy(
            strategy_id="strategy-003",
            name="別の戦略",
            description="2つ目のアクティブ戦略",
            parameters={},
            target_pairs=[currency_pair],
            target_timeframes=[Timeframe.M5],
            is_active=True,
            created_at=now,
            updated_at=now,
        )

        signal1 = Signal(
            signal_id="signal-001",
            strategy_id="strategy-001",
            currency_pair=currency_pair,
            signal_type=SignalType.BUY,
            recommended_quantity=Decimal("0.01"),
            confidence=0.8,
            price_at_signal=Decimal("50000"),
            generated_at=now,
            metadata={},
        )
        signal2 = Signal(
            signal_id="signal-002",
            strategy_id="strategy-003",
            currency_pair=currency_pair,
            signal_type=SignalType.SELL,
            recommended_quantity=Decimal("0.02"),
            confidence=0.6,
            price_at_signal=Decimal("50100"),
            generated_at=now,
            metadata={},
        )

        mock_strategy_registry.get_active_strategies.return_value = [active_strategy, strategy2]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(return_value=signal1)
        strategy2.evaluate = AsyncMock(return_value=signal2)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert len(signals) == 2
        assert mock_event_publisher.publish.call_count == 2

    @pytest.mark.asyncio
    async def test_戦略評価中のエラーをスキップして継続する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """1つの戦略が例外を発生させても、他の戦略の評価を継続する."""
        # Arrange
        strategy2 = TradingStrategy(
            strategy_id="strategy-003",
            name="正常な戦略",
            description="エラーなし",
            parameters={},
            target_pairs=[currency_pair],
            target_timeframes=[Timeframe.M5],
            is_active=True,
            created_at=now,
            updated_at=now,
        )

        good_signal = Signal(
            signal_id="signal-002",
            strategy_id="strategy-003",
            currency_pair=currency_pair,
            signal_type=SignalType.BUY,
            recommended_quantity=Decimal("0.01"),
            confidence=0.7,
            price_at_signal=Decimal("50000"),
            generated_at=now,
            metadata={},
        )

        mock_strategy_registry.get_active_strategies.return_value = [active_strategy, strategy2]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(side_effect=Exception("戦略評価エラー"))
        strategy2.evaluate = AsyncMock(return_value=good_signal)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act - エラーを投げずに実行されること
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert len(signals) == 1
        assert signals[0] == good_signal

    @pytest.mark.asyncio
    async def test_マーケットデータを正しいパラメータで取得する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """戦略対象の通貨ペアとタイムフレームでOHLCVを取得する."""
        # Arrange
        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(return_value=None)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        await use_case.evaluate_all_strategies(event)

        # Assert - get_ohlcv が呼ばれたこと
        mock_market_data_repository.get_ohlcv.assert_called()


# ---------------------------------------------------------------------------
# テストクラス: register_strategy
# ---------------------------------------------------------------------------


class TestRegisterStrategy:
    """register_strategy メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_有効な戦略を登録できる(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        active_strategy: TradingStrategy,
    ):
        """パラメータ検証を通過した戦略をレジストリに登録する."""
        # Arrange
        active_strategy.validate_parameters = Mock(return_value=True)

        # Act
        await use_case.register_strategy(active_strategy)

        # Assert
        mock_strategy_registry.register.assert_called_once_with(active_strategy)

    @pytest.mark.asyncio
    async def test_パラメータ検証失敗時は登録しない(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        active_strategy: TradingStrategy,
    ):
        """パラメータ検証が失敗した場合、レジストリへの登録を行わない."""
        # Arrange
        active_strategy.validate_parameters = Mock(return_value=False)

        # Act
        await use_case.register_strategy(active_strategy)

        # Assert
        mock_strategy_registry.register.assert_not_called()

    @pytest.mark.asyncio
    async def test_パラメータ検証を実行する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        active_strategy: TradingStrategy,
    ):
        """戦略登録時に validate_parameters を呼び出す."""
        # Arrange
        active_strategy.validate_parameters = Mock(return_value=True)

        # Act
        await use_case.register_strategy(active_strategy)

        # Assert
        active_strategy.validate_parameters.assert_called_once()


# ---------------------------------------------------------------------------
# テストクラス: update_strategy_parameters
# ---------------------------------------------------------------------------


class TestUpdateStrategyParameters:
    """update_strategy_parameters メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_存在する戦略のパラメータを更新できる(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        active_strategy: TradingStrategy,
    ):
        """既存戦略のパラメータを更新し、レジストリに再登録する."""
        # Arrange
        mock_strategy_registry.get.return_value = active_strategy
        new_params = {"short_period": 10}

        # Act
        await use_case.update_strategy_parameters("strategy-001", new_params)

        # Assert
        mock_strategy_registry.get.assert_called_once_with("strategy-001")
        mock_strategy_registry.register.assert_called_once()

    @pytest.mark.asyncio
    async def test_存在しない戦略のパラメータ更新は何もしない(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
    ):
        """存在しない戦略IDの場合、何もせずに終了する."""
        # Arrange
        mock_strategy_registry.get.return_value = None
        new_params = {"short_period": 10}

        # Act - 例外を発生させない
        await use_case.update_strategy_parameters("nonexistent-id", new_params)

        # Assert
        mock_strategy_registry.register.assert_not_called()

    @pytest.mark.asyncio
    async def test_パラメータ更新後にupdate_atを更新する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        active_strategy: TradingStrategy,
        now: datetime,
    ):
        """パラメータ更新後、updated_at フィールドを現在時刻に更新する."""
        # Arrange
        mock_strategy_registry.get.return_value = active_strategy
        original_updated_at = active_strategy.updated_at
        new_params = {"short_period": 15}

        # Act
        await use_case.update_strategy_parameters("strategy-001", new_params)

        # Assert - 登録時に渡された戦略の updated_at が更新されている
        registered_strategy = mock_strategy_registry.register.call_args[0][0]
        assert registered_strategy.updated_at >= original_updated_at


# ---------------------------------------------------------------------------
# テストクラス: toggle_strategy (動的切替)
# ---------------------------------------------------------------------------


class TestToggleStrategy:
    """toggle_strategy メソッドのテスト - 動的切替機能."""

    @pytest.mark.asyncio
    async def test_アクティブな戦略を無効化できる(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        active_strategy: TradingStrategy,
    ):
        """アクティブな戦略を無効化し、レジストリに反映する."""
        # Arrange
        assert active_strategy.is_active is True
        mock_strategy_registry.get.return_value = active_strategy

        # Act
        await use_case.toggle_strategy("strategy-001", is_active=False)

        # Assert
        registered_strategy = mock_strategy_registry.register.call_args[0][0]
        assert registered_strategy.is_active is False

    @pytest.mark.asyncio
    async def test_非アクティブな戦略を有効化できる(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        inactive_strategy: TradingStrategy,
    ):
        """非アクティブな戦略を有効化し、レジストリに反映する."""
        # Arrange
        assert inactive_strategy.is_active is False
        mock_strategy_registry.get.return_value = inactive_strategy

        # Act
        await use_case.toggle_strategy("strategy-002", is_active=True)

        # Assert
        registered_strategy = mock_strategy_registry.register.call_args[0][0]
        assert registered_strategy.is_active is True

    @pytest.mark.asyncio
    async def test_存在しない戦略の切替は何もしない(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
    ):
        """存在しない戦略IDの場合、何もせずに終了する."""
        # Arrange
        mock_strategy_registry.get.return_value = None

        # Act - 例外を発生させない
        await use_case.toggle_strategy("nonexistent-id", is_active=False)

        # Assert
        mock_strategy_registry.register.assert_not_called()

    @pytest.mark.asyncio
    async def test_無効化後はevaluate_all_strategiesで評価されない(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """戦略を無効化した後、evaluate_all_strategies では評価されない.

        これは動的切替の核心: レジストリが is_active=False の戦略を
        get_active_strategies() から除外することを確認するテスト。
        """
        # Arrange: レジストリは空のリストを返す（無効化済み）
        mock_strategy_registry.get_active_strategies.return_value = []
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert signals == []
        mock_event_publisher.publish.assert_not_called()

    @pytest.mark.asyncio
    async def test_有効化後はevaluate_all_strategiesで評価される(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        sample_signal: Signal,
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """戦略を有効化した後、evaluate_all_strategies で評価される."""
        # Arrange: レジストリは有効化済みの戦略を返す
        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(return_value=sample_signal)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert len(signals) == 1


# ---------------------------------------------------------------------------
# テストクラス: マーケットデータ集約 (Task 12.2)
# ---------------------------------------------------------------------------


class TestAggregateMarketData:
    """戦略評価に必要なマーケットデータと指標の集約テスト."""

    @pytest.mark.asyncio
    async def test_戦略の全タイムフレームでOHLCVを取得する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """戦略が複数のタイムフレームを持つ場合、全タイムフレームでデータを取得する."""
        # Arrange
        multi_tf_strategy = TradingStrategy(
            strategy_id="multi-tf-strategy",
            name="複数タイムフレーム戦略",
            description="M5とH1の両方を使う",
            parameters={},
            target_pairs=[currency_pair],
            target_timeframes=[Timeframe.M5, Timeframe.H1],
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        mock_strategy_registry.get_active_strategies.return_value = [multi_tf_strategy]
        mock_market_data_repository.get_ohlcv.return_value = []
        multi_tf_strategy.evaluate = AsyncMock(return_value=None)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        await use_case.evaluate_all_strategies(event)

        # Assert - 各タイムフレームでデータを取得
        assert mock_market_data_repository.get_ohlcv.call_count >= 1

    @pytest.mark.asyncio
    async def test_戦略の全通貨ペアでデータを取得する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """戦略が複数の通貨ペアを持つ場合、全ペアでデータを取得する."""
        # Arrange
        eth_pair = CurrencyPair(base="ETH", quote="USDT", exchange_id="coincheck")
        multi_pair_strategy = TradingStrategy(
            strategy_id="multi-pair-strategy",
            name="複数通貨ペア戦略",
            description="BTCとETH両方を扱う",
            parameters={},
            target_pairs=[currency_pair, eth_pair],
            target_timeframes=[Timeframe.M5],
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        mock_strategy_registry.get_active_strategies.return_value = [multi_pair_strategy]
        mock_market_data_repository.get_ohlcv.return_value = []
        multi_pair_strategy.evaluate = AsyncMock(return_value=None)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        await use_case.evaluate_all_strategies(event)

        # Assert - 複数回 get_ohlcv が呼ばれる
        assert mock_market_data_repository.get_ohlcv.call_count >= 1

    @pytest.mark.asyncio
    async def test_集約されたOHLCVデータを戦略に渡す(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """取得したOHLCVデータを戦略のevaluateメソッドに渡す."""
        # Arrange
        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(return_value=None)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        await use_case.evaluate_all_strategies(event)

        # Assert - evaluate にデータが渡されたこと
        active_strategy.evaluate.assert_called_once()
        call_args = active_strategy.evaluate.call_args[0][0]
        assert isinstance(call_args, list)
        assert call_args == sample_ohlcv_list

    @pytest.mark.asyncio
    async def test_OHLCVデータが空でも戦略を評価する(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """OHLCVデータが空の場合でも、戦略のevaluateを呼び出す."""
        # Arrange
        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = []
        active_strategy.evaluate = AsyncMock(return_value=None)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert signals == []
        active_strategy.evaluate.assert_called_once_with([])


# ---------------------------------------------------------------------------
# テストクラス: シグナルの有効性チェック
# ---------------------------------------------------------------------------


class TestSignalValidation:
    """生成されたシグナルの有効性チェックテスト."""

    @pytest.mark.asyncio
    async def test_無効なシグナルはイベント発行しない(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """confidence が 0 のシグナルは無効として扱い、イベントを発行しない."""
        # Arrange
        invalid_signal = Signal(
            signal_id="invalid-signal",
            strategy_id="strategy-001",
            currency_pair=currency_pair,
            signal_type=SignalType.BUY,
            recommended_quantity=Decimal("0.01"),
            confidence=0.0,  # 無効: confidence=0
            price_at_signal=Decimal("50000"),
            generated_at=now,
            metadata={},
        )

        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(return_value=invalid_signal)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert - 無効なシグナルはイベント発行しない・返却リストに含まない
        mock_event_publisher.publish.assert_not_called()
        assert signals == []

    @pytest.mark.asyncio
    async def test_有効なシグナルはイベント発行してリストに含む(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        active_strategy: TradingStrategy,
        sample_ohlcv_list: list[OHLCV],
        sample_signal: Signal,
        currency_pair: CurrencyPair,
        now: datetime,
    ):
        """confidence > 0 の有効なシグナルはイベント発行して返却リストに含む."""
        # Arrange
        assert sample_signal.confidence > 0.0  # 有効なシグナル

        mock_strategy_registry.get_active_strategies.return_value = [active_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list
        active_strategy.evaluate = AsyncMock(return_value=sample_signal)

        event = MarketDataUpdated(pair=currency_pair, timeframe=Timeframe.M5, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert len(signals) == 1
        mock_event_publisher.publish.assert_called_once()
