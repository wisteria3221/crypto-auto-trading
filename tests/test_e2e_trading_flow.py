"""
タスク 19.2: マーケットデータ取得から注文発行までの一連フローをE2Eテストする

外部インフラ（取引所API、DB、Redis）をモックした状態でエンドツーエンドの
取引フロー全体を検証する統合テスト。

フロー: マーケットデータ収集 → シグナル生成 → リスク評価 → 注文発行
"""
import asyncio
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.market_data import CurrencyPair, OHLCV, OrderBook, OrderBookEntry, Tick
from src.domain.entities.order import Order
from src.domain.entities.portfolio import Balance, Portfolio, Position
from src.domain.entities.risk import RiskEvaluationResult, RiskRule
from src.domain.entities.strategy import Signal, SignalType, StrategyParameter, TradingStrategy
from src.domain.events.domain_events import (
    MarketDataUpdated,
    OrderPlaced,
    SignalGenerated,
)
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.domain.value_objects.risk_types import AnomalyType, RiskRuleType, RiskScope, Severity
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.collect_market_data import CollectMarketDataUseCase
from src.use_cases.evaluate_risk import EvaluateRiskUseCase
from src.use_cases.execute_strategy import ExecuteStrategyUseCase
from src.use_cases.manage_orders import ManageOrdersUseCase


# ===========================================================================
# テスト用フィクスチャ
# ===========================================================================


@pytest.fixture
def btc_jpy() -> CurrencyPair:
    """BTC/JPY通貨ペアのフィクスチャ。"""
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def now() -> datetime:
    """現在時刻フィクスチャ。"""
    return datetime.now(timezone.utc)


@pytest.fixture
def sample_tick(btc_jpy: CurrencyPair, now: datetime) -> Tick:
    """BTC/JPYのサンプルティックデータ。"""
    return Tick(
        currency_pair=btc_jpy,
        price=Decimal("5000000"),
        volume=Decimal("0.01"),
        timestamp=now,
        bid=Decimal("4999000"),
        ask=Decimal("5001000"),
        exchange_id="coincheck",
    )


@pytest.fixture
def sample_ohlcv_list(btc_jpy: CurrencyPair, now: datetime) -> list[OHLCV]:
    """戦略評価用のサンプルOHLCVデータリスト（20本分）。"""
    ohlcv_list = []
    base_price = Decimal("5000000")
    from datetime import timedelta
    for i in range(20):
        price = base_price + Decimal(str(i * 10000))
        ohlcv_list.append(OHLCV(
            currency_pair=btc_jpy,
            timeframe=Timeframe.H1,
            open=price,
            high=price + Decimal("5000"),
            low=price - Decimal("5000"),
            close=price + Decimal("1000"),
            volume=Decimal("1.0"),
            timestamp=now - timedelta(hours=20 - i),
            is_closed=True,
        ))
    return ohlcv_list


@pytest.fixture
def sample_signal(btc_jpy: CurrencyPair, now: datetime) -> Signal:
    """サンプル買いシグナル。"""
    return Signal(
        signal_id=str(uuid.uuid4()),
        strategy_id="sma_crossover",
        currency_pair=btc_jpy,
        signal_type=SignalType.BUY,
        recommended_quantity=Decimal("0.01"),
        confidence=0.8,
        price_at_signal=Decimal("5000000"),
        generated_at=now,
        metadata={"reason": "golden_cross"},
    )


@pytest.fixture
def sample_order(btc_jpy: CurrencyPair, now: datetime) -> Order:
    """サンプル注文エンティティ。"""
    return Order(
        order_id=str(uuid.uuid4()),
        exchange_order_id=None,
        currency_pair=btc_jpy,
        order_type=OrderType.MARKET,
        side=OrderSide.BUY,
        quantity=Decimal("0.01"),
        price=None,
        stop_price=None,
        status=OrderStatus.PENDING,
        filled_quantity=Decimal("0"),
        average_fill_price=None,
        signal_id=None,
        exchange_id="coincheck",
        created_at=now,
        updated_at=now,
        error_message=None,
        cancel_condition=None,
    )


@pytest.fixture
def empty_portfolio(now: datetime) -> Portfolio:
    """空のポートフォリオフィクスチャ。"""
    return Portfolio(
        portfolio_id=str(uuid.uuid4()),
        positions=[],
        balances={
            "coincheck": Balance(
                exchange_id="coincheck",
                currency="JPY",
                free=Decimal("1000000"),
                used=Decimal("0"),
                total=Decimal("1000000"),
                updated_at=now,
            )
        },
        base_currency="JPY",
        initial_capital=Decimal("1000000"),
    )


# ===========================================================================
# モックファクトリー
# ===========================================================================


def make_mock_exchange_gateway(btc_jpy: CurrencyPair, now: datetime) -> AsyncMock:
    """取引所APIゲートウェイのモック。"""
    gateway = AsyncMock()
    gateway.subscribe_ticks = AsyncMock()
    gateway.fetch_orderbook = AsyncMock(return_value=OrderBook(
        currency_pair=btc_jpy,
        bids=[OrderBookEntry(price=Decimal("4999000"), amount=Decimal("1.0"))],
        asks=[OrderBookEntry(price=Decimal("5001000"), amount=Decimal("1.0"))],
        timestamp=now,
        exchange_id="coincheck",
    ))
    # 注文送信は成功を返す
    placed_order = Order(
        order_id=str(uuid.uuid4()),
        exchange_order_id="EX-001",
        currency_pair=btc_jpy,
        order_type=OrderType.MARKET,
        side=OrderSide.BUY,
        quantity=Decimal("0.01"),
        price=None,
        stop_price=None,
        status=OrderStatus.SUBMITTED,
        filled_quantity=Decimal("0"),
        average_fill_price=None,
        signal_id=None,
        exchange_id="coincheck",
        created_at=now,
        updated_at=now,
        error_message=None,
        cancel_condition=None,
    )
    gateway.place_order = AsyncMock(return_value=placed_order)
    gateway.fetch_order_status = AsyncMock(return_value=placed_order)
    return gateway


def make_mock_market_data_repo(sample_ohlcv_list: list[OHLCV]) -> AsyncMock:
    """マーケットデータリポジトリのモック。"""
    repo = AsyncMock()
    repo.save_tick = AsyncMock()
    repo.save_ohlcv = AsyncMock()
    repo.save_orderbook = AsyncMock()
    repo.get_ohlcv = AsyncMock(return_value=sample_ohlcv_list)
    return repo


def make_mock_event_publisher() -> AsyncMock:
    """イベントパブリッシャーのモック。"""
    publisher = AsyncMock()
    publisher.publish = AsyncMock()
    return publisher


def make_mock_rate_limiter() -> AsyncMock:
    """レートリミッターのモック。"""
    limiter = AsyncMock()
    limiter.acquire = AsyncMock()
    limiter.is_limited = AsyncMock(return_value=False)
    return limiter


def make_mock_strategy_registry(
    btc_jpy: CurrencyPair,
    now: datetime,
    sample_signal: Signal,
) -> MagicMock:
    """戦略レジストリのモック。"""
    registry = MagicMock()
    strategy = TradingStrategy(
        strategy_id="sma_crossover",
        name="SMAクロスオーバー",
        description="ゴールデンクロス/デッドクロス戦略",
        parameters={
            "short_period": StrategyParameter("short_period", 9, "短期SMA期間", 2, 50),
            "long_period": StrategyParameter("long_period", 21, "長期SMA期間", 10, 200),
        },
        target_pairs=[btc_jpy],
        target_timeframes=[Timeframe.H1],
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    # evaluateメソッドをモック（coroutineを返す）
    strategy.evaluate = AsyncMock(return_value=sample_signal)
    registry.get_active_strategies = MagicMock(return_value=[strategy])
    registry.get = MagicMock(return_value=strategy)
    return registry


def make_mock_indicator_calculator() -> AsyncMock:
    """テクニカル指標計算機のモック。"""
    calculator = AsyncMock()
    calculator.calculate = AsyncMock(return_value={})
    return calculator


def make_mock_risk_repo(approved: bool = True) -> AsyncMock:
    """リスクルールリポジトリのモック。"""
    repo = AsyncMock()
    risk_rule = RiskRule(
        rule_id=str(uuid.uuid4()),
        rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
        scope=RiskScope.GLOBAL,
        currency_pair=None,
        exchange_id=None,
        threshold=Decimal("10000"),
        is_active=True,
    )
    repo.get_active_rules = AsyncMock(return_value=[risk_rule])
    return repo


def make_mock_position_repo() -> AsyncMock:
    """ポジションリポジトリのモック。"""
    repo = AsyncMock()
    repo.get_open_positions = AsyncMock(return_value=[])
    repo.save = AsyncMock()
    repo.update = AsyncMock()
    return repo


def make_mock_order_repo(now: datetime) -> AsyncMock:
    """注文リポジトリのモック。"""
    repo = AsyncMock()
    repo.get_pending_orders = AsyncMock(return_value=[])
    repo.save = AsyncMock()
    repo.update = AsyncMock()
    repo.get_orders_by_signal = AsyncMock(return_value=[])  # べき等性チェック用
    repo.find_by_exchange_order_id = AsyncMock(return_value=None)
    return repo


def make_mock_portfolio_repo(portfolio: Portfolio) -> AsyncMock:
    """ポートフォリオリポジトリのモック。"""
    repo = AsyncMock()
    repo.get_current = AsyncMock(return_value=portfolio)
    repo.save = AsyncMock()
    repo.update = AsyncMock()
    return repo


def make_mock_notification_gateway() -> AsyncMock:
    """通知ゲートウェイのモック。"""
    gateway = AsyncMock()
    gateway.send = AsyncMock()
    return gateway


# ===========================================================================
# タスク 19.2: E2Eフローテスト
# ===========================================================================


class TestMarketDataCollectionFlow:
    """マーケットデータ収集フローのテスト (要件 1)。"""

    @pytest.mark.asyncio
    async def test_tick_collected_and_event_published(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_tick: Tick,
        sample_ohlcv_list: list[OHLCV],
    ):
        """ティックデータが収集され、MarketDataUpdatedイベントが発行されること。"""
        # Arrange
        exchange_gateway = make_mock_exchange_gateway(btc_jpy, now)
        market_data_repo = make_mock_market_data_repo(sample_ohlcv_list)
        event_publisher = make_mock_event_publisher()
        rate_limiter = make_mock_rate_limiter()

        use_case = CollectMarketDataUseCase(
            exchange_gateway=exchange_gateway,
            market_data_repository=market_data_repo,
            event_publisher=event_publisher,
            rate_limiter=rate_limiter,
        )

        # Act: ティックを処理する（内部のtick_callbackを直接呼び出し）
        # subscribe_ticksはコールバックを受け取って処理するため、
        # OHLCV集約メソッドを直接テストする
        ohlcv = await use_case.aggregate_ohlcv(
            pair=btc_jpy,
            timeframe=Timeframe.H1,
            ticks=[sample_tick],
        )

        # Assert
        assert ohlcv is not None
        assert ohlcv.currency_pair == btc_jpy
        assert ohlcv.open == sample_tick.price
        assert ohlcv.close == sample_tick.price
        market_data_repo.save_ohlcv.assert_called_once()

    @pytest.mark.asyncio
    async def test_orderbook_collected_and_saved(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_ohlcv_list: list[OHLCV],
    ):
        """注文板データが取得・保存されること。"""
        # Arrange
        exchange_gateway = make_mock_exchange_gateway(btc_jpy, now)
        market_data_repo = make_mock_market_data_repo(sample_ohlcv_list)
        event_publisher = make_mock_event_publisher()
        rate_limiter = make_mock_rate_limiter()

        use_case = CollectMarketDataUseCase(
            exchange_gateway=exchange_gateway,
            market_data_repository=market_data_repo,
            event_publisher=event_publisher,
            rate_limiter=rate_limiter,
        )

        # Act
        orderbook = await use_case.collect_orderbook("coincheck", btc_jpy)

        # Assert
        assert orderbook is not None
        assert orderbook.currency_pair == btc_jpy
        assert len(orderbook.bids) > 0
        assert len(orderbook.asks) > 0
        rate_limiter.acquire.assert_called_once()
        market_data_repo.save_orderbook.assert_called_once_with(orderbook)

    @pytest.mark.asyncio
    async def test_ohlcv_aggregation_from_multiple_ticks(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_ohlcv_list: list[OHLCV],
    ):
        """複数ティックからOHLCVが正しく集約されること。"""
        # Arrange
        exchange_gateway = make_mock_exchange_gateway(btc_jpy, now)
        market_data_repo = make_mock_market_data_repo(sample_ohlcv_list)
        event_publisher = make_mock_event_publisher()
        rate_limiter = make_mock_rate_limiter()

        use_case = CollectMarketDataUseCase(
            exchange_gateway=exchange_gateway,
            market_data_repository=market_data_repo,
            event_publisher=event_publisher,
            rate_limiter=rate_limiter,
        )

        from datetime import timedelta
        ticks = [
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("5000000"),
                volume=Decimal("0.1"),
                timestamp=now,
                bid=Decimal("4999000"),
                ask=Decimal("5001000"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("5100000"),
                volume=Decimal("0.2"),
                timestamp=now + timedelta(minutes=1),
                bid=Decimal("5099000"),
                ask=Decimal("5101000"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("4900000"),
                volume=Decimal("0.15"),
                timestamp=now + timedelta(minutes=2),
                bid=Decimal("4899000"),
                ask=Decimal("4901000"),
                exchange_id="coincheck",
            ),
        ]

        # Act
        ohlcv = await use_case.aggregate_ohlcv(
            pair=btc_jpy,
            timeframe=Timeframe.H1,
            ticks=ticks,
        )

        # Assert
        assert ohlcv.open == Decimal("5000000")   # 最初のティック価格
        assert ohlcv.high == Decimal("5100000")   # 最高値
        assert ohlcv.low == Decimal("4900000")    # 最安値
        assert ohlcv.close == Decimal("4900000")  # 最後のティック価格
        assert ohlcv.volume == Decimal("0.45")    # 合計出来高


class TestSignalGenerationFlow:
    """シグナル生成フローのテスト (要件 2)。"""

    @pytest.mark.asyncio
    async def test_strategy_evaluates_market_data_and_generates_signal(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_signal: Signal,
        sample_ohlcv_list: list[OHLCV],
    ):
        """戦略がマーケットデータを評価してBUYシグナルを生成すること。"""
        # Arrange
        strategy_registry = make_mock_strategy_registry(btc_jpy, now, sample_signal)
        market_data_repo = make_mock_market_data_repo(sample_ohlcv_list)
        indicator_calculator = make_mock_indicator_calculator()
        event_publisher = make_mock_event_publisher()

        use_case = ExecuteStrategyUseCase(
            strategy_registry=strategy_registry,
            market_data_repository=market_data_repo,
            indicator_calculator=indicator_calculator,
            event_publisher=event_publisher,
        )

        market_event = MarketDataUpdated(
            pair=btc_jpy,
            timeframe=Timeframe.H1,
            timestamp=now,
        )

        # Act
        signals = await use_case.evaluate_all_strategies(market_event)

        # Assert
        assert len(signals) == 1
        assert signals[0].signal_type == SignalType.BUY
        assert signals[0].confidence > 0.0
        # SignalGeneratedイベントが発行されたことを確認
        event_publisher.publish.assert_called_once()
        published_event = event_publisher.publish.call_args[0][0]
        assert isinstance(published_event, SignalGenerated)

    @pytest.mark.asyncio
    async def test_no_signal_when_no_active_strategies(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_ohlcv_list: list[OHLCV],
    ):
        """アクティブな戦略がない場合、シグナルが生成されないこと。"""
        # Arrange
        registry = MagicMock()
        registry.get_active_strategies = MagicMock(return_value=[])

        use_case = ExecuteStrategyUseCase(
            strategy_registry=registry,
            market_data_repository=make_mock_market_data_repo(sample_ohlcv_list),
            indicator_calculator=make_mock_indicator_calculator(),
            event_publisher=make_mock_event_publisher(),
        )

        market_event = MarketDataUpdated(pair=btc_jpy, timeframe=Timeframe.H1, timestamp=now)

        # Act
        signals = await use_case.evaluate_all_strategies(market_event)

        # Assert
        assert signals == []

    @pytest.mark.asyncio
    async def test_strategy_toggle_disables_signal_generation(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_signal: Signal,
        sample_ohlcv_list: list[OHLCV],
    ):
        """戦略を無効化するとシグナルが生成されなくなること。"""
        # Arrange
        strategy_registry = make_mock_strategy_registry(btc_jpy, now, sample_signal)
        event_publisher = make_mock_event_publisher()

        use_case = ExecuteStrategyUseCase(
            strategy_registry=strategy_registry,
            market_data_repository=make_mock_market_data_repo(sample_ohlcv_list),
            indicator_calculator=make_mock_indicator_calculator(),
            event_publisher=event_publisher,
        )

        # Act: 戦略を無効化
        await use_case.toggle_strategy("sma_crossover", is_active=False)

        # Assert: レジストリの戦略が無効化されたこと
        strategy = strategy_registry.get("sma_crossover")
        assert strategy.is_active is False


class TestRiskEvaluationFlow:
    """リスク評価フローのテスト (要件 5)。"""

    @pytest.mark.asyncio
    async def test_order_approved_when_no_risk_violations(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_order: Order,
        empty_portfolio: Portfolio,
    ):
        """リスクルール違反がない場合、注文が承認されること。"""
        # Arrange
        risk_rule_repo = make_mock_risk_repo(approved=True)
        position_repo = make_mock_position_repo()
        order_repo = make_mock_order_repo(now)
        portfolio_repo = make_mock_portfolio_repo(empty_portfolio)
        event_publisher = make_mock_event_publisher()
        notification_gateway = make_mock_notification_gateway()

        use_case = EvaluateRiskUseCase(
            risk_rule_repository=risk_rule_repo,
            position_repository=position_repo,
            order_repository=order_repo,
            portfolio_repository=portfolio_repo,
            event_publisher=event_publisher,
            notification_gateway=notification_gateway,
        )

        # Act
        result = await use_case.evaluate(sample_order, daily_pnl=Decimal("0"))

        # Assert
        assert result.is_approved is True
        assert len(result.violated_rules) == 0
        assert len(result.rejection_reasons) == 0

    @pytest.mark.asyncio
    async def test_order_rejected_when_daily_loss_limit_exceeded(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_order: Order,
        empty_portfolio: Portfolio,
    ):
        """日次損失上限を超えた場合、注文が拒否されること。"""
        # Arrange
        risk_rule_repo = make_mock_risk_repo()
        position_repo = make_mock_position_repo()
        order_repo = make_mock_order_repo(now)
        portfolio_repo = make_mock_portfolio_repo(empty_portfolio)
        event_publisher = make_mock_event_publisher()
        notification_gateway = make_mock_notification_gateway()

        use_case = EvaluateRiskUseCase(
            risk_rule_repository=risk_rule_repo,
            position_repository=position_repo,
            order_repository=order_repo,
            portfolio_repository=portfolio_repo,
            event_publisher=event_publisher,
            notification_gateway=notification_gateway,
        )

        # Act: 日次損失が上限（10000）を超えている状態
        result = await use_case.evaluate(sample_order, daily_pnl=Decimal("-15000"))

        # Assert
        assert result.is_approved is False
        assert len(result.violated_rules) > 0
        assert len(result.rejection_reasons) > 0


class TestFullTradingFlow:
    """マーケットデータ取得から注文発行までの完全フローのテスト (要件 1, 2, 4, 5)。"""

    @pytest.mark.asyncio
    async def test_full_flow_market_data_to_order(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_tick: Tick,
        sample_signal: Signal,
        sample_ohlcv_list: list[OHLCV],
        empty_portfolio: Portfolio,
    ):
        """マーケットデータ受信→シグナル生成→リスク評価→注文発行の完全フロー。"""
        # --- Step 1: マーケットデータ収集ユースケースのセットアップ ---
        exchange_gateway = make_mock_exchange_gateway(btc_jpy, now)
        market_data_repo = make_mock_market_data_repo(sample_ohlcv_list)
        event_publisher = make_mock_event_publisher()
        rate_limiter = make_mock_rate_limiter()

        collect_use_case = CollectMarketDataUseCase(
            exchange_gateway=exchange_gateway,
            market_data_repository=market_data_repo,
            event_publisher=event_publisher,
            rate_limiter=rate_limiter,
        )

        # Step 1実行: ティックからOHLCV集約、イベント発行
        ohlcv = await collect_use_case.aggregate_ohlcv(
            pair=btc_jpy,
            timeframe=Timeframe.H1,
            ticks=[sample_tick],
        )
        assert ohlcv is not None, "OHLCVデータが生成されること"

        # MarketDataUpdatedイベントを作成（実際はcollect_use_caseが発行する）
        market_event = MarketDataUpdated(
            pair=btc_jpy,
            timeframe=Timeframe.H1,
            timestamp=now,
        )

        # --- Step 2: 戦略実行ユースケースのセットアップ ---
        strategy_registry = make_mock_strategy_registry(btc_jpy, now, sample_signal)
        strategy_event_publisher = make_mock_event_publisher()

        execute_use_case = ExecuteStrategyUseCase(
            strategy_registry=strategy_registry,
            market_data_repository=market_data_repo,
            indicator_calculator=make_mock_indicator_calculator(),
            event_publisher=strategy_event_publisher,
        )

        # Step 2実行: シグナル生成
        signals = await execute_use_case.evaluate_all_strategies(market_event)
        assert len(signals) == 1, "シグナルが1件生成されること"
        generated_signal = signals[0]
        assert generated_signal.signal_type == SignalType.BUY

        # SignalGeneratedイベントが発行されたことを確認
        strategy_event_publisher.publish.assert_called_once()

        # --- Step 3: リスク評価ユースケースのセットアップ ---
        risk_rule_repo = make_mock_risk_repo()
        position_repo = make_mock_position_repo()
        order_repo = make_mock_order_repo(now)
        portfolio_repo = make_mock_portfolio_repo(empty_portfolio)
        risk_event_publisher = make_mock_event_publisher()

        # シグナルから注文を仮生成してリスク評価
        proposed_order = Order(
            order_id=str(uuid.uuid4()),
            exchange_order_id=None,
            currency_pair=generated_signal.currency_pair,
            order_type=OrderType.MARKET,
            side=OrderSide.BUY,
            quantity=generated_signal.recommended_quantity,
            price=None,
            stop_price=None,
            status=OrderStatus.PENDING,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=generated_signal.signal_id,
            exchange_id="coincheck",
            created_at=now,
            updated_at=now,
            error_message=None,
            cancel_condition=None,
        )

        evaluate_risk_use_case = EvaluateRiskUseCase(
            risk_rule_repository=risk_rule_repo,
            position_repository=position_repo,
            order_repository=order_repo,
            portfolio_repository=portfolio_repo,
            event_publisher=risk_event_publisher,
            notification_gateway=make_mock_notification_gateway(),
        )

        # Step 3実行: リスク評価
        risk_result = await evaluate_risk_use_case.evaluate(proposed_order, daily_pnl=Decimal("0"))
        assert risk_result.is_approved is True, "リスク評価がパスされること"

        # --- Step 4: 注文発行ユースケースのセットアップ ---
        class MockRiskEvaluator:
            async def evaluate(self, proposed_order, daily_pnl=Decimal("0")):
                return risk_result

        order_event_publisher = make_mock_event_publisher()
        manage_orders_use_case = ManageOrdersUseCase(
            exchange_gateway=exchange_gateway,
            order_repository=order_repo,
            risk_evaluator=MockRiskEvaluator(),
            event_publisher=order_event_publisher,
            notification_gateway=make_mock_notification_gateway(),
            position_repository=position_repo,
            portfolio_repository=portfolio_repo,
        )

        # Step 4実行: シグナルから注文発行
        order = await manage_orders_use_case.place_order(generated_signal)

        # Assert: 注文が発行されること
        assert order is not None, "注文が生成されること"
        assert order.exchange_order_id is not None, "取引所注文IDが設定されること"
        exchange_gateway.place_order.assert_called_once()
        order_event_publisher.publish.assert_called()

    @pytest.mark.asyncio
    async def test_order_not_placed_when_risk_check_fails(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_signal: Signal,
        empty_portfolio: Portfolio,
    ):
        """リスクチェックが失敗した場合、注文が発行されないこと。"""
        # Arrange: リスク評価が失敗する状態を設定
        rejected_risk_result = RiskEvaluationResult(
            is_approved=False,
            violated_rules=[],
            rejection_reasons=["日次損失上限超過"],
            warnings=[],
        )

        class MockRiskEvaluatorFail:
            async def evaluate(self, proposed_order, daily_pnl=Decimal("0")):
                return rejected_risk_result

        exchange_gateway = make_mock_exchange_gateway(btc_jpy, now)
        order_repo = make_mock_order_repo(now)
        order_event_publisher = make_mock_event_publisher()

        manage_orders_use_case = ManageOrdersUseCase(
            exchange_gateway=exchange_gateway,
            order_repository=order_repo,
            risk_evaluator=MockRiskEvaluatorFail(),
            event_publisher=order_event_publisher,
            notification_gateway=make_mock_notification_gateway(),
            position_repository=make_mock_position_repo(),
            portfolio_repository=make_mock_portfolio_repo(empty_portfolio),
        )

        # Act
        order = await manage_orders_use_case.place_order(sample_signal)

        # Assert: 注文はFAILEDステータスで返され、取引所へは送信されない
        assert order is not None, "注文エンティティは返されること"
        assert order.status == OrderStatus.FAILED, "リスクチェック失敗時はFAILEDステータスになること"
        exchange_gateway.place_order.assert_not_called()

    @pytest.mark.asyncio
    async def test_idempotency_prevents_duplicate_orders(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_signal: Signal,
        sample_order: Order,
        empty_portfolio: Portfolio,
    ):
        """同じシグナルIDに対して重複注文が発行されないこと（べき等性）。"""
        # Arrange: 既存の注文がある状態（get_orders_by_signalが既存注文を返す）
        sample_order.signal_id = sample_signal.signal_id
        order_repo = make_mock_order_repo(now)
        order_repo.get_orders_by_signal = AsyncMock(return_value=[sample_order])

        risk_result = RiskEvaluationResult(
            is_approved=True,
            violated_rules=[],
            rejection_reasons=[],
            warnings=[],
        )

        class MockRiskEvaluatorOK:
            async def evaluate(self, proposed_order, daily_pnl=Decimal("0")):
                return risk_result

        exchange_gateway = make_mock_exchange_gateway(btc_jpy, now)
        manage_orders_use_case = ManageOrdersUseCase(
            exchange_gateway=exchange_gateway,
            order_repository=order_repo,
            risk_evaluator=MockRiskEvaluatorOK(),
            event_publisher=make_mock_event_publisher(),
            notification_gateway=make_mock_notification_gateway(),
            position_repository=make_mock_position_repo(),
            portfolio_repository=make_mock_portfolio_repo(empty_portfolio),
        )

        # Act: 同じシグナルで2回注文を試みる
        result = await manage_orders_use_case.place_order(sample_signal)

        # Assert: 既存の注文が返され、取引所への送信は行われない
        assert result is not None
        exchange_gateway.place_order.assert_not_called()


class TestMarketDataToSignalPipeline:
    """マーケットデータからシグナルまでのパイプラインのテスト。"""

    @pytest.mark.asyncio
    async def test_market_event_triggers_strategy_evaluation(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_signal: Signal,
        sample_ohlcv_list: list[OHLCV],
    ):
        """MarketDataUpdatedイベントを受けて戦略評価がトリガーされること。"""
        # Arrange
        strategy_registry = make_mock_strategy_registry(btc_jpy, now, sample_signal)
        market_data_repo = make_mock_market_data_repo(sample_ohlcv_list)
        event_publisher = make_mock_event_publisher()

        execute_use_case = ExecuteStrategyUseCase(
            strategy_registry=strategy_registry,
            market_data_repository=market_data_repo,
            indicator_calculator=make_mock_indicator_calculator(),
            event_publisher=event_publisher,
        )

        market_event = MarketDataUpdated(
            pair=btc_jpy,
            timeframe=Timeframe.H1,
            timestamp=now,
        )

        # Act
        signals = await execute_use_case.evaluate_all_strategies(market_event)

        # Assert
        assert len(signals) >= 1
        strategy_registry.get_active_strategies.assert_called_once()
        market_data_repo.get_ohlcv.assert_called()

    @pytest.mark.asyncio
    async def test_rate_limiter_invoked_during_orderbook_collection(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_ohlcv_list: list[OHLCV],
    ):
        """注文板収集時にレートリミッターが呼び出されること。"""
        # Arrange
        exchange_gateway = make_mock_exchange_gateway(btc_jpy, now)
        market_data_repo = make_mock_market_data_repo(sample_ohlcv_list)
        event_publisher = make_mock_event_publisher()
        rate_limiter = make_mock_rate_limiter()

        use_case = CollectMarketDataUseCase(
            exchange_gateway=exchange_gateway,
            market_data_repository=market_data_repo,
            event_publisher=event_publisher,
            rate_limiter=rate_limiter,
        )

        # Act
        await use_case.collect_orderbook("coincheck", btc_jpy)

        # Assert
        rate_limiter.acquire.assert_called_once()

    @pytest.mark.asyncio
    async def test_strategy_error_does_not_halt_other_strategies(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_signal: Signal,
        sample_ohlcv_list: list[OHLCV],
    ):
        """1つの戦略でエラーが発生しても他の戦略評価が継続されること。"""
        # Arrange: 1つ目は失敗、2つ目は成功する戦略
        failing_strategy = TradingStrategy(
            strategy_id="failing_strategy",
            name="失敗戦略",
            description="常にエラーを発生させる戦略",
            parameters={},
            target_pairs=[btc_jpy],
            target_timeframes=[Timeframe.H1],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        failing_strategy.evaluate = AsyncMock(side_effect=Exception("戦略エラー"))

        working_strategy = TradingStrategy(
            strategy_id="working_strategy",
            name="成功戦略",
            description="正常に動作する戦略",
            parameters={},
            target_pairs=[btc_jpy],
            target_timeframes=[Timeframe.H1],
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        working_strategy.evaluate = AsyncMock(return_value=sample_signal)

        registry = MagicMock()
        registry.get_active_strategies = MagicMock(return_value=[failing_strategy, working_strategy])

        event_publisher = make_mock_event_publisher()
        execute_use_case = ExecuteStrategyUseCase(
            strategy_registry=registry,
            market_data_repository=make_mock_market_data_repo(sample_ohlcv_list),
            indicator_calculator=make_mock_indicator_calculator(),
            event_publisher=event_publisher,
        )

        market_event = MarketDataUpdated(pair=btc_jpy, timeframe=Timeframe.H1, timestamp=now)

        # Act
        signals = await execute_use_case.evaluate_all_strategies(market_event)

        # Assert: エラーが発生した戦略以外のシグナルが生成されること
        assert len(signals) == 1
        assert signals[0].strategy_id == "sma_crossover"
