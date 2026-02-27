"""並行シグナル処理のテスト (タスク 26.1).

複数の取引戦略を同時に実行し、並行シグナル処理が正しく動作することを検証する。
- 異なる種別（SMA、RSI、EMA）の戦略が同時に実行される
- 各戦略のシグナルが独立して生成される
- エラーが発生しても他の戦略の処理が継続される
- シグナルの優先度付け（confidence順）が正しく機能する
"""
import asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import Signal, SignalType, StrategyParameter, TradingStrategy
from src.domain.events.domain_events import MarketDataUpdated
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
def btc_pair() -> CurrencyPair:
    """BTC/JPY通貨ペア."""
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def eth_pair() -> CurrencyPair:
    """ETH/JPY通貨ペア."""
    return CurrencyPair(base="ETH", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def now() -> datetime:
    """固定タイムスタンプ."""
    return datetime.now(timezone.utc)


@pytest.fixture
def sample_ohlcv_list(btc_pair: CurrencyPair, now: datetime) -> list[OHLCV]:
    """テスト用BTC OHLCVデータ."""
    return [
        OHLCV(
            currency_pair=btc_pair,
            timeframe=Timeframe.M15,
            open=Decimal("5000000"),
            high=Decimal("5010000"),
            low=Decimal("4990000"),
            close=Decimal(f"{5000000 + i * 5000}"),
            volume=Decimal("1.0"),
            timestamp=now - timedelta(minutes=15 * (30 - i)),
            is_closed=True,
        )
        for i in range(30)
    ]


def _make_signal(
    signal_id: str,
    strategy_id: str,
    currency_pair: CurrencyPair,
    signal_type: SignalType,
    confidence: float,
    now: datetime,
) -> Signal:
    """テスト用シグナルを生成するヘルパー."""
    return Signal(
        signal_id=signal_id,
        strategy_id=strategy_id,
        currency_pair=currency_pair,
        signal_type=signal_type,
        recommended_quantity=Decimal("0.01"),
        confidence=confidence,
        price_at_signal=Decimal("5000000"),
        generated_at=now,
        metadata={},
    )


def _make_strategy(
    strategy_id: str,
    name: str,
    currency_pair: CurrencyPair,
    now: datetime,
    signal: Signal | None,
) -> TradingStrategy:
    """テスト用戦略を生成するヘルパー."""
    strategy = TradingStrategy(
        strategy_id=strategy_id,
        name=name,
        description=f"{name}の説明",
        parameters={},
        target_pairs=[currency_pair],
        target_timeframes=[Timeframe.M15],
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    strategy.evaluate = AsyncMock(return_value=signal)
    return strategy


@pytest.fixture
def mock_strategy_registry() -> StrategyRegistry:
    """モック戦略レジストリ."""
    return MagicMock(spec=StrategyRegistry)


@pytest.fixture
def mock_market_data_repository() -> MarketDataRepository:
    """モックマーケットデータリポジトリ."""
    repo = AsyncMock(spec=MarketDataRepository)
    return repo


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
    """テスト対象のユースケース."""
    return ExecuteStrategyUseCase(
        strategy_registry=mock_strategy_registry,
        market_data_repository=mock_market_data_repository,
        indicator_calculator=mock_indicator_calculator,
        event_publisher=mock_event_publisher,
    )


# ---------------------------------------------------------------------------
# テストクラス: 複数戦略の並行実行
# ---------------------------------------------------------------------------


class TestConcurrentMultipleStrategies:
    """複数戦略の並行実行テスト."""

    @pytest.mark.asyncio
    async def test_SMA戦略とRSI戦略を同時に実行できる(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        btc_pair: CurrencyPair,
        sample_ohlcv_list: list[OHLCV],
        now: datetime,
    ):
        """SMAとRSIの2つの戦略が同時に実行され、それぞれのシグナルを返す."""
        # SMAからBUYシグナル
        sma_signal = _make_signal("sig-sma", "sma-1", btc_pair, SignalType.BUY, 0.8, now)
        # RSIからSELLシグナル
        rsi_signal = _make_signal("sig-rsi", "rsi-1", btc_pair, SignalType.SELL, 0.6, now)

        sma_strategy = _make_strategy("sma-1", "SMAクロスオーバー", btc_pair, now, sma_signal)
        rsi_strategy = _make_strategy("rsi-1", "RSI戦略", btc_pair, now, rsi_signal)

        mock_strategy_registry.get_active_strategies.return_value = [sma_strategy, rsi_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list

        event = MarketDataUpdated(pair=btc_pair, timeframe=Timeframe.M15, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(event)

        # Assert
        assert len(signals) == 2
        signal_ids = {s.signal_id for s in signals}
        assert "sig-sma" in signal_ids
        assert "sig-rsi" in signal_ids
        assert mock_event_publisher.publish.call_count == 2

    @pytest.mark.asyncio
    async def test_3種類の戦略が全て独立して実行される(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        btc_pair: CurrencyPair,
        sample_ohlcv_list: list[OHLCV],
        now: datetime,
    ):
        """SMA・RSI・EMAの3つの戦略が全て独立して評価される."""
        sma_signal = _make_signal("sig-sma", "sma-1", btc_pair, SignalType.BUY, 0.8, now)
        rsi_signal = _make_signal("sig-rsi", "rsi-1", btc_pair, SignalType.SELL, 0.6, now)
        ema_signal = _make_signal("sig-ema", "ema-1", btc_pair, SignalType.BUY, 0.7, now)

        sma_strategy = _make_strategy("sma-1", "SMAクロスオーバー", btc_pair, now, sma_signal)
        rsi_strategy = _make_strategy("rsi-1", "RSI戦略", btc_pair, now, rsi_signal)
        ema_strategy = _make_strategy("ema-1", "EMAクロスオーバー", btc_pair, now, ema_signal)

        mock_strategy_registry.get_active_strategies.return_value = [
            sma_strategy, rsi_strategy, ema_strategy
        ]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list

        event = MarketDataUpdated(pair=btc_pair, timeframe=Timeframe.M15, timestamp=now)

        signals = await use_case.evaluate_all_strategies(event)

        assert len(signals) == 3
        # 各戦略が独立して evaluate を呼び出したこと
        sma_strategy.evaluate.assert_called_once()
        rsi_strategy.evaluate.assert_called_once()
        ema_strategy.evaluate.assert_called_once()

    @pytest.mark.asyncio
    async def test_1つの戦略がエラーでも他の2つが実行される(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        btc_pair: CurrencyPair,
        sample_ohlcv_list: list[OHLCV],
        now: datetime,
    ):
        """1つの戦略が例外を発生させても、残り2つの戦略は正常に実行される."""
        rsi_signal = _make_signal("sig-rsi", "rsi-1", btc_pair, SignalType.SELL, 0.6, now)
        ema_signal = _make_signal("sig-ema", "ema-1", btc_pair, SignalType.BUY, 0.7, now)

        error_strategy = _make_strategy("sma-1", "エラー戦略", btc_pair, now, None)
        error_strategy.evaluate = AsyncMock(side_effect=Exception("戦略評価エラー"))

        rsi_strategy = _make_strategy("rsi-1", "RSI戦略", btc_pair, now, rsi_signal)
        ema_strategy = _make_strategy("ema-1", "EMAクロスオーバー", btc_pair, now, ema_signal)

        mock_strategy_registry.get_active_strategies.return_value = [
            error_strategy, rsi_strategy, ema_strategy
        ]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list

        event = MarketDataUpdated(pair=btc_pair, timeframe=Timeframe.M15, timestamp=now)

        signals = await use_case.evaluate_all_strategies(event)

        # エラー戦略を除く2つのシグナルが返ること
        assert len(signals) == 2
        signal_ids = {s.signal_id for s in signals}
        assert "sig-rsi" in signal_ids
        assert "sig-ema" in signal_ids

    @pytest.mark.asyncio
    async def test_異なる通貨ペアの戦略が並行実行される(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        btc_pair: CurrencyPair,
        eth_pair: CurrencyPair,
        sample_ohlcv_list: list[OHLCV],
        now: datetime,
    ):
        """BTC向けとETH向けの戦略が並行して実行される."""
        btc_signal = _make_signal("sig-btc", "sma-btc", btc_pair, SignalType.BUY, 0.75, now)
        eth_signal = _make_signal("sig-eth", "rsi-eth", eth_pair, SignalType.SELL, 0.65, now)

        btc_strategy = _make_strategy("sma-btc", "BTC戦略", btc_pair, now, btc_signal)
        eth_strategy = _make_strategy("rsi-eth", "ETH戦略", eth_pair, now, eth_signal)

        mock_strategy_registry.get_active_strategies.return_value = [btc_strategy, eth_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list

        event = MarketDataUpdated(pair=btc_pair, timeframe=Timeframe.M15, timestamp=now)

        signals = await use_case.evaluate_all_strategies(event)

        assert len(signals) == 2
        pairs = {s.currency_pair for s in signals}
        assert btc_pair in pairs
        assert eth_pair in pairs

    @pytest.mark.asyncio
    async def test_全戦略がシグナルなしの場合は空リストを返す(
        self,
        use_case: ExecuteStrategyUseCase,
        mock_strategy_registry: StrategyRegistry,
        mock_market_data_repository: MarketDataRepository,
        mock_event_publisher: EventPublisher,
        btc_pair: CurrencyPair,
        sample_ohlcv_list: list[OHLCV],
        now: datetime,
    ):
        """全ての戦略がシグナルなし（None）を返した場合、空リストを返す."""
        sma_strategy = _make_strategy("sma-1", "SMA戦略", btc_pair, now, None)
        rsi_strategy = _make_strategy("rsi-1", "RSI戦略", btc_pair, now, None)

        mock_strategy_registry.get_active_strategies.return_value = [sma_strategy, rsi_strategy]
        mock_market_data_repository.get_ohlcv.return_value = sample_ohlcv_list

        event = MarketDataUpdated(pair=btc_pair, timeframe=Timeframe.M15, timestamp=now)

        signals = await use_case.evaluate_all_strategies(event)

        assert signals == []
        mock_event_publisher.publish.assert_not_called()


# ---------------------------------------------------------------------------
# テストクラス: 並行シグナルの優先度処理
# ---------------------------------------------------------------------------


class TestConcurrentSignalPriority:
    """並行シグナルの優先度処理テスト."""

    @pytest.mark.asyncio
    async def test_複数シグナルをconfidence降順でソートする(
        self,
        btc_pair: CurrencyPair,
        now: datetime,
    ):
        """process_concurrent_signalsがconfidence降順でシグナルを並び替えること."""
        from src.use_cases.manage_orders import ManageOrdersUseCase
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
        from src.use_cases.interfaces.repositories import OrderRepository, PositionRepository, PortfolioRepository
        from src.use_cases.interfaces.notification_gateway import NotificationGateway

        mock_exchange = AsyncMock(spec=ExchangeGateway)
        mock_order_repo = AsyncMock(spec=OrderRepository)
        mock_position_repo = AsyncMock(spec=PositionRepository)
        mock_portfolio_repo = AsyncMock(spec=PortfolioRepository)
        mock_event_publisher = AsyncMock(spec=EventPublisher)
        mock_notification = AsyncMock(spec=NotificationGateway)

        # リスク評価モック
        mock_risk_result = MagicMock()
        mock_risk_result.is_approved = True

        mock_risk_evaluator = AsyncMock()
        mock_risk_evaluator.evaluate.return_value = mock_risk_result

        # 注文送信モック
        from src.domain.value_objects.order_types import OrderStatus, OrderType
        from src.domain.entities.order import Order
        def make_submitted_order(order):
            order.status = OrderStatus.SUBMITTED
            order.exchange_order_id = "ex-123"
            return order
        mock_exchange.place_order.side_effect = make_submitted_order
        mock_order_repo.get_orders_by_signal.return_value = []
        mock_portfolio_repo.get_current.return_value = MagicMock()

        use_case = ManageOrdersUseCase(
            exchange_gateway=mock_exchange,
            order_repository=mock_order_repo,
            risk_evaluator=mock_risk_evaluator,
            event_publisher=mock_event_publisher,
            notification_gateway=mock_notification,
            position_repository=mock_position_repo,
            portfolio_repository=mock_portfolio_repo,
        )

        # confidence が異なる複数のシグナル
        low_confidence_signal = _make_signal("sig-low", "sma-1", btc_pair, SignalType.BUY, 0.3, now)
        high_confidence_signal = _make_signal("sig-high", "rsi-1", btc_pair, SignalType.SELL, 0.9, now)
        mid_confidence_signal = _make_signal("sig-mid", "ema-1", btc_pair, SignalType.BUY, 0.6, now)

        signals = [low_confidence_signal, high_confidence_signal, mid_confidence_signal]

        orders = await use_case.process_concurrent_signals(signals)

        # 3つの注文が処理されること
        assert len(orders) == 3

        # place_order の呼び出し順を確認: confidence 降順（0.9 → 0.6 → 0.3）
        call_signal_ids = [
            call[0][0].signal_id
            for call in mock_exchange.place_order.call_args_list
        ]
        # 最初に呼び出されたシグナルが最高confidence
        assert call_signal_ids[0] == "sig-high"
        assert call_signal_ids[1] == "sig-mid"
        assert call_signal_ids[2] == "sig-low"

    @pytest.mark.asyncio
    async def test_MAX_CONCURRENT_ORDERSを超えるシグナルは上位のみ処理する(
        self,
        btc_pair: CurrencyPair,
        now: datetime,
    ):
        """MAX_CONCURRENT_ORDERS（5）を超えるシグナルがある場合、上位5つのみ処理する."""
        from src.use_cases.manage_orders import ManageOrdersUseCase
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
        from src.use_cases.interfaces.repositories import OrderRepository, PositionRepository, PortfolioRepository
        from src.use_cases.interfaces.notification_gateway import NotificationGateway
        from src.domain.value_objects.order_types import OrderStatus

        mock_exchange = AsyncMock(spec=ExchangeGateway)
        mock_order_repo = AsyncMock(spec=OrderRepository)
        mock_position_repo = AsyncMock(spec=PositionRepository)
        mock_portfolio_repo = AsyncMock(spec=PortfolioRepository)
        mock_event_publisher = AsyncMock(spec=EventPublisher)
        mock_notification = AsyncMock(spec=NotificationGateway)

        mock_risk_result = MagicMock()
        mock_risk_result.is_approved = True
        mock_risk_evaluator = AsyncMock()
        mock_risk_evaluator.evaluate.return_value = mock_risk_result

        def make_submitted_order(order):
            order.status = OrderStatus.SUBMITTED
            order.exchange_order_id = "ex-123"
            return order
        mock_exchange.place_order.side_effect = make_submitted_order
        mock_order_repo.get_orders_by_signal.return_value = []
        mock_portfolio_repo.get_current.return_value = MagicMock()

        use_case = ManageOrdersUseCase(
            exchange_gateway=mock_exchange,
            order_repository=mock_order_repo,
            risk_evaluator=mock_risk_evaluator,
            event_publisher=mock_event_publisher,
            notification_gateway=mock_notification,
            position_repository=mock_position_repo,
            portfolio_repository=mock_portfolio_repo,
        )

        # MAX_CONCURRENT_ORDERS (5) を超える7つのシグナル
        signals = [
            _make_signal(f"sig-{i}", f"strategy-{i}", btc_pair, SignalType.BUY, 0.1 * (i + 1), now)
            for i in range(7)
        ]

        orders = await use_case.process_concurrent_signals(signals)

        # 5つのみ処理される
        assert len(orders) == ManageOrdersUseCase.MAX_CONCURRENT_ORDERS
        assert mock_exchange.place_order.call_count == ManageOrdersUseCase.MAX_CONCURRENT_ORDERS
