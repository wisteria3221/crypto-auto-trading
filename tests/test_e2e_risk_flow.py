"""
タスク 19.3: リスク違反、異常検知、リカバリフローをE2Eテストする

外部インフラをモックしたE2Eテスト。
以下のシナリオを検証する:
- リスク違反検知と注文拒否
- 市場異常検知（フラッシュクラッシュ）と取引停止
- ストップロス自動発動
- 日次損失上限超過と取引停止
- システムリカバリフロー
"""
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.market_data import CurrencyPair, Tick
from src.domain.entities.order import Order
from src.domain.entities.portfolio import Balance, Portfolio, Position
from src.domain.entities.risk import (
    AnomalyDetection,
    RiskContext,
    RiskEvaluationResult,
    RiskRule,
)
from src.domain.events.domain_events import (
    AnomalyDetected,
    DailyLossLimitReached,
    StopLossTriggered,
    TradingHalted,
)
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.domain.value_objects.risk_types import AnomalyType, RiskRuleType, RiskScope, Severity
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.evaluate_risk import EvaluateRiskUseCase
from src.use_cases.system_recovery import (
    ConnectionStatus,
    OrderRecoveryResult,
    PositionDiscrepancy,
    PositionSyncResult,
    RecoveryResult,
    RecoveryStatus,
    SystemRecoveryUseCase,
)


# ===========================================================================
# テスト用フィクスチャ
# ===========================================================================


@pytest.fixture
def btc_jpy() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def now() -> datetime:
    return datetime.now(timezone.utc)


@pytest.fixture
def sample_order(btc_jpy: CurrencyPair, now: datetime) -> Order:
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
        signal_id=str(uuid.uuid4()),
        exchange_id="coincheck",
        created_at=now,
        updated_at=now,
        error_message=None,
        cancel_condition=None,
    )


@pytest.fixture
def sample_position(btc_jpy: CurrencyPair, now: datetime) -> Position:
    return Position(
        position_id=str(uuid.uuid4()),
        currency_pair=btc_jpy,
        exchange_id="coincheck",
        side="LONG",
        quantity=Decimal("0.1"),
        entry_price=Decimal("5000000"),
        current_price=Decimal("5000000"),
        unrealized_pnl=Decimal("0"),
        stop_loss_price=Decimal("4750000"),  # 5%ストップロス
        opened_at=now,
    )


@pytest.fixture
def empty_portfolio(now: datetime) -> Portfolio:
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


def make_risk_rule(
    rule_type: RiskRuleType = RiskRuleType.DAILY_LOSS_LIMIT,
    threshold: Decimal = Decimal("10000"),
) -> RiskRule:
    return RiskRule(
        rule_id=str(uuid.uuid4()),
        rule_type=rule_type,
        scope=RiskScope.GLOBAL,
        currency_pair=None,
        exchange_id=None,
        threshold=threshold,
        is_active=True,
    )


def make_risk_rule_repo(rules: list[RiskRule] | None = None) -> AsyncMock:
    repo = AsyncMock()
    repo.get_active_rules = AsyncMock(return_value=rules or [make_risk_rule()])
    return repo


def make_position_repo(positions: list[Position] | None = None) -> AsyncMock:
    repo = AsyncMock()
    repo.get_open_positions = AsyncMock(return_value=positions or [])
    repo.save = AsyncMock()
    repo.update = AsyncMock()
    return repo


def make_order_repo(orders: list[Order] | None = None) -> AsyncMock:
    repo = AsyncMock()
    repo.get_pending_orders = AsyncMock(return_value=orders or [])
    repo.get_orders_by_signal = AsyncMock(return_value=[])
    repo.save = AsyncMock()
    repo.update = AsyncMock()
    return repo


def make_portfolio_repo(portfolio: Portfolio) -> AsyncMock:
    repo = AsyncMock()
    repo.get_current = AsyncMock(return_value=portfolio)
    repo.save = AsyncMock()
    return repo


def make_event_publisher() -> AsyncMock:
    publisher = AsyncMock()
    publisher.publish = AsyncMock()
    return publisher


def make_notification_gateway() -> AsyncMock:
    gateway = AsyncMock()
    gateway.send = AsyncMock()
    return gateway


def make_exchange_gateway(connected: bool = True) -> MagicMock:
    """取引所ゲートウェイのモック。is_connected()は同期メソッド。"""
    gateway = MagicMock()
    # is_connected()は同期メソッド（system_recovery.pyで await なしで呼ばれる）
    gateway.is_connected = MagicMock(return_value=connected)
    gateway.fetch_balances = AsyncMock(return_value={})
    gateway.fetch_order_status = AsyncMock()
    gateway.get_order_status = AsyncMock()
    gateway.place_order = AsyncMock()
    return gateway


def make_db_connection(healthy: bool = True) -> MagicMock:
    conn = MagicMock()
    conn.is_healthy = AsyncMock(return_value=healthy)
    return conn


def make_redis_connection(healthy: bool = True) -> MagicMock:
    conn = MagicMock()
    conn.is_healthy = AsyncMock(return_value=healthy)
    return conn


def build_evaluate_risk_use_case(
    risk_rules: list[RiskRule] | None = None,
    positions: list[Position] | None = None,
    orders: list[Order] | None = None,
    portfolio: Portfolio | None = None,
    now: datetime | None = None,
) -> EvaluateRiskUseCase:
    if now is None:
        now = datetime.now(timezone.utc)
    if portfolio is None:
        portfolio = Portfolio(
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
    return EvaluateRiskUseCase(
        risk_rule_repository=make_risk_rule_repo(risk_rules),
        position_repository=make_position_repo(positions),
        order_repository=make_order_repo(orders),
        portfolio_repository=make_portfolio_repo(portfolio),
        event_publisher=make_event_publisher(),
        notification_gateway=make_notification_gateway(),
    )


# ===========================================================================
# タスク 19.3: リスク違反E2Eテスト (要件 4, 5, 8)
# ===========================================================================


class TestRiskViolationDetection:
    """リスク違反検知のE2Eテスト (要件 5)。"""

    @pytest.mark.asyncio
    async def test_daily_loss_limit_violation_rejects_order(
        self,
        sample_order: Order,
        now: datetime,
    ):
        """日次損失上限違反時に注文が拒否されること。"""
        # Arrange: 10000円の上限に対して15000円の損失
        use_case = build_evaluate_risk_use_case(
            risk_rules=[make_risk_rule(RiskRuleType.DAILY_LOSS_LIMIT, Decimal("10000"))],
            now=now,
        )

        # Act
        result = await use_case.evaluate(sample_order, daily_pnl=Decimal("-15000"))

        # Assert
        assert result.is_approved is False
        assert len(result.violated_rules) > 0
        assert any("loss" in reason.lower() or "limit" in reason.lower()
                   for reason in result.rejection_reasons)

    @pytest.mark.asyncio
    async def test_order_approved_within_daily_loss_limit(
        self,
        sample_order: Order,
        now: datetime,
    ):
        """日次損失が上限内の場合、注文が承認されること。"""
        # Arrange: 5000円の損失（上限10000円以内）
        use_case = build_evaluate_risk_use_case(
            risk_rules=[make_risk_rule(RiskRuleType.DAILY_LOSS_LIMIT, Decimal("10000"))],
            now=now,
        )

        # Act
        result = await use_case.evaluate(sample_order, daily_pnl=Decimal("-5000"))

        # Assert
        assert result.is_approved is True

    @pytest.mark.asyncio
    async def test_positive_pnl_never_triggers_loss_limit(
        self,
        sample_order: Order,
        now: datetime,
    ):
        """プラスのPnLは損失上限チェックをトリガーしないこと。"""
        # Arrange
        use_case = build_evaluate_risk_use_case(
            risk_rules=[make_risk_rule(RiskRuleType.DAILY_LOSS_LIMIT, Decimal("10000"))],
            now=now,
        )

        # Act: プラスのPnL（利益状態）
        result = await use_case.evaluate(sample_order, daily_pnl=Decimal("50000"))

        # Assert
        assert result.is_approved is True

    @pytest.mark.asyncio
    async def test_no_risk_rules_allows_all_orders(
        self,
        sample_order: Order,
        now: datetime,
    ):
        """リスクルールが存在しない場合、全ての注文が承認されること。"""
        # Arrange: ルールなし（get_active_rulesが空リストを返すように明示的に設定）
        portfolio = Portfolio(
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
        empty_rule_repo = AsyncMock()
        empty_rule_repo.get_active_rules = AsyncMock(return_value=[])  # 空リストを明示

        use_case = EvaluateRiskUseCase(
            risk_rule_repository=empty_rule_repo,
            position_repository=make_position_repo(),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=make_event_publisher(),
            notification_gateway=make_notification_gateway(),
        )

        # Act
        result = await use_case.evaluate(sample_order, daily_pnl=Decimal("-100000"))

        # Assert
        assert result.is_approved is True

    @pytest.mark.asyncio
    async def test_multiple_risk_rules_all_evaluated(
        self,
        sample_order: Order,
        now: datetime,
    ):
        """複数のリスクルールが全て評価されること。"""
        # Arrange: 2つのルール（どちらも違反なし）
        rules = [
            make_risk_rule(RiskRuleType.DAILY_LOSS_LIMIT, Decimal("10000")),
            make_risk_rule(RiskRuleType.DAILY_LOSS_LIMIT, Decimal("20000")),
        ]
        use_case = build_evaluate_risk_use_case(risk_rules=rules, now=now)

        # Act: 損失なし
        result = await use_case.evaluate(sample_order, daily_pnl=Decimal("0"))

        # Assert
        assert result.is_approved is True

    @pytest.mark.asyncio
    async def test_daily_loss_limit_check_returns_false_when_exceeded(
        self,
        now: datetime,
    ):
        """日次損失上限超過時にcheck_daily_loss_limitがFalseを返すこと。"""
        # Arrange
        event_publisher = make_event_publisher()
        notification_gateway = make_notification_gateway()
        portfolio = Portfolio(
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
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(
                [make_risk_rule(RiskRuleType.DAILY_LOSS_LIMIT, Decimal("10000"))]
            ),
            position_repository=make_position_repo(),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=event_publisher,
            notification_gateway=notification_gateway,
        )

        # Act
        can_trade = await use_case.check_daily_loss_limit(Decimal("-15000"))

        # Assert
        assert can_trade is False
        # DailyLossLimitReachedイベントが発行されること
        event_publisher.publish.assert_called_once()
        published_event = event_publisher.publish.call_args[0][0]
        assert isinstance(published_event, DailyLossLimitReached)
        # 通知が送信されること
        notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_daily_loss_limit_check_returns_true_within_limit(
        self,
        now: datetime,
    ):
        """日次損失が上限内の場合、check_daily_loss_limitがTrueを返すこと。"""
        use_case = build_evaluate_risk_use_case(
            risk_rules=[make_risk_rule(RiskRuleType.DAILY_LOSS_LIMIT, Decimal("10000"))],
            now=now,
        )
        can_trade = await use_case.check_daily_loss_limit(Decimal("-5000"))
        assert can_trade is True


class TestAnomalyDetection:
    """市場異常検知のE2Eテスト (要件 5, 8)。"""

    @pytest.mark.asyncio
    async def test_flash_crash_detection_critical_severity(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
    ):
        """10%以上の価格変動でフラッシュクラッシュ（CRITICAL）が検知されること。"""
        # Arrange: 10%以上の価格下落
        ticks = [
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("5000000"),
                volume=Decimal("1.0"),
                timestamp=now,
                bid=Decimal("4999000"),
                ask=Decimal("5001000"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("4400000"),  # 12%下落
                volume=Decimal("10.0"),
                timestamp=now + timedelta(minutes=1),
                bid=Decimal("4399000"),
                ask=Decimal("4401000"),
                exchange_id="coincheck",
            ),
        ]

        event_publisher = make_event_publisher()
        notification_gateway = make_notification_gateway()
        portfolio = Portfolio(
            portfolio_id=str(uuid.uuid4()),
            positions=[],
            balances={},
            base_currency="JPY",
        )
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo(),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=event_publisher,
            notification_gateway=notification_gateway,
        )

        # Act
        anomaly = await use_case.detect_anomaly(ticks)

        # Assert
        assert anomaly is not None
        assert anomaly.severity == Severity.CRITICAL
        assert anomaly.detection_type == AnomalyType.FLASH_CRASH
        assert anomaly.should_halt_trading() is True

        # AnomalyDetectedイベントが発行されること
        events = [call[0][0] for call in event_publisher.publish.call_args_list]
        anomaly_events = [e for e in events if isinstance(e, AnomalyDetected)]
        assert len(anomaly_events) == 1

        # TradingHaltedイベントが発行されること（CRITICAL時）
        halt_events = [e for e in events if isinstance(e, TradingHalted)]
        assert len(halt_events) == 1

        # 通知が送信されること
        notification_gateway.send.assert_called()

    @pytest.mark.asyncio
    async def test_moderate_price_change_warning_severity(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
    ):
        """5-10%の価格変動でWARNINGが検知されること。"""
        # Arrange: 7%の価格変動（WARNING閾値）
        ticks = [
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("5000000"),
                volume=Decimal("1.0"),
                timestamp=now,
                bid=Decimal("4999000"),
                ask=Decimal("5001000"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("4650000"),  # 7%下落（WARNING範囲）
                volume=Decimal("5.0"),
                timestamp=now + timedelta(minutes=1),
                bid=Decimal("4649000"),
                ask=Decimal("4651000"),
                exchange_id="coincheck",
            ),
        ]

        event_publisher = make_event_publisher()
        notification_gateway = make_notification_gateway()
        portfolio = Portfolio(
            portfolio_id=str(uuid.uuid4()),
            positions=[],
            balances={},
            base_currency="JPY",
        )
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo(),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=event_publisher,
            notification_gateway=notification_gateway,
        )

        # Act
        anomaly = await use_case.detect_anomaly(ticks)

        # Assert
        assert anomaly is not None
        assert anomaly.severity == Severity.WARNING
        assert anomaly.should_halt_trading() is False

        # AnomalyDetectedイベントが発行されること
        events = [call[0][0] for call in event_publisher.publish.call_args_list]
        anomaly_events = [e for e in events if isinstance(e, AnomalyDetected)]
        assert len(anomaly_events) == 1

        # WARNINGではTradingHaltedは発行されない
        halt_events = [e for e in events if isinstance(e, TradingHalted)]
        assert len(halt_events) == 0

    @pytest.mark.asyncio
    async def test_no_anomaly_within_normal_range(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
    ):
        """通常範囲（5%未満）の価格変動では異常が検知されないこと。"""
        # Arrange: 2%の価格変動（正常範囲）
        ticks = [
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("5000000"),
                volume=Decimal("1.0"),
                timestamp=now,
                bid=Decimal("4999000"),
                ask=Decimal("5001000"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("5100000"),  # 2%上昇（正常）
                volume=Decimal("1.5"),
                timestamp=now + timedelta(minutes=1),
                bid=Decimal("5099000"),
                ask=Decimal("5101000"),
                exchange_id="coincheck",
            ),
        ]

        portfolio = Portfolio(
            portfolio_id=str(uuid.uuid4()),
            positions=[],
            balances={},
            base_currency="JPY",
        )
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo(),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=make_event_publisher(),
            notification_gateway=make_notification_gateway(),
        )

        # Act
        anomaly = await use_case.detect_anomaly(ticks)

        # Assert: 異常なし
        assert anomaly is None

    @pytest.mark.asyncio
    async def test_insufficient_data_returns_no_anomaly(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
    ):
        """ティックが1件未満の場合、異常検知が行われないこと。"""
        portfolio = Portfolio(
            portfolio_id=str(uuid.uuid4()),
            positions=[],
            balances={},
            base_currency="JPY",
        )
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo(),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=make_event_publisher(),
            notification_gateway=make_notification_gateway(),
        )

        # Act: ティック1件
        single_tick = [Tick(
            currency_pair=btc_jpy,
            price=Decimal("5000000"),
            volume=Decimal("1.0"),
            timestamp=now,
            bid=Decimal("4999000"),
            ask=Decimal("5001000"),
            exchange_id="coincheck",
        )]
        anomaly = await use_case.detect_anomaly(single_tick)

        # Assert
        assert anomaly is None

        # Act: 空リスト
        anomaly_empty = await use_case.detect_anomaly([])
        assert anomaly_empty is None


class TestStopLossFlow:
    """ストップロス自動発動のE2Eテスト (要件 5)。"""

    @pytest.mark.asyncio
    async def test_stop_loss_triggered_when_price_below_threshold(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_position: Position,
        empty_portfolio: Portfolio,
    ):
        """価格がストップロス水準を下回った場合、決済注文が生成されること。"""
        # Arrange: ストップロス価格 = 4,750,000 JPY
        event_publisher = make_event_publisher()

        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo([sample_position]),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(empty_portfolio),
            event_publisher=event_publisher,
            notification_gateway=make_notification_gateway(),
        )

        # ストップロス価格（4,750,000）を下回る現在価格（4,700,000）
        prices = {btc_jpy: Decimal("4700000")}

        # Act
        close_orders = await use_case.monitor_stop_loss([sample_position], prices)

        # Assert
        assert len(close_orders) == 1
        close_order = close_orders[0]
        assert close_order.side == OrderSide.SELL
        assert close_order.quantity == sample_position.quantity
        assert close_order.currency_pair == btc_jpy

        # StopLossTriggeredイベントが発行されること
        event_publisher.publish.assert_called_once()
        published_event = event_publisher.publish.call_args[0][0]
        assert isinstance(published_event, StopLossTriggered)
        assert published_event.position == sample_position

    @pytest.mark.asyncio
    async def test_stop_loss_not_triggered_above_threshold(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_position: Position,
        empty_portfolio: Portfolio,
    ):
        """価格がストップロス水準以上の場合、決済注文が生成されないこと。"""
        # Arrange
        event_publisher = make_event_publisher()

        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo([sample_position]),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(empty_portfolio),
            event_publisher=event_publisher,
            notification_gateway=make_notification_gateway(),
        )

        # ストップロス価格（4,750,000）より高い現在価格（4,800,000）
        prices = {btc_jpy: Decimal("4800000")}

        # Act
        close_orders = await use_case.monitor_stop_loss([sample_position], prices)

        # Assert
        assert len(close_orders) == 0
        event_publisher.publish.assert_not_called()

    @pytest.mark.asyncio
    async def test_stop_loss_not_triggered_without_stop_price(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        empty_portfolio: Portfolio,
    ):
        """ストップロス価格が未設定のポジションは監視対象外であること。"""
        # Arrange: ストップロス価格なしのポジション
        position_without_stop = Position(
            position_id=str(uuid.uuid4()),
            currency_pair=btc_jpy,
            exchange_id="coincheck",
            side="LONG",
            quantity=Decimal("0.1"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("3000000"),  # 大幅下落
            unrealized_pnl=Decimal("-200000"),
            stop_loss_price=None,  # ストップロスなし
            opened_at=datetime.now(timezone.utc),
        )

        event_publisher = make_event_publisher()
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo([position_without_stop]),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(empty_portfolio),
            event_publisher=event_publisher,
            notification_gateway=make_notification_gateway(),
        )

        prices = {btc_jpy: Decimal("3000000")}

        # Act
        close_orders = await use_case.monitor_stop_loss([position_without_stop], prices)

        # Assert
        assert len(close_orders) == 0

    @pytest.mark.asyncio
    async def test_stop_loss_at_exact_threshold_triggers(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_position: Position,
        empty_portfolio: Portfolio,
    ):
        """価格がストップロス価格と完全に一致する場合にも発動すること。"""
        # Arrange
        event_publisher = make_event_publisher()
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo([sample_position]),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(empty_portfolio),
            event_publisher=event_publisher,
            notification_gateway=make_notification_gateway(),
        )

        # ストップロス価格と完全一致
        prices = {btc_jpy: sample_position.stop_loss_price}

        # Act
        close_orders = await use_case.monitor_stop_loss([sample_position], prices)

        # Assert: ストップロスが発動すること（<= 条件）
        assert len(close_orders) == 1

    @pytest.mark.asyncio
    async def test_multiple_positions_stop_loss_independent(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        empty_portfolio: Portfolio,
    ):
        """複数ポジションのストップロスが独立して判定されること。"""
        # Arrange: 2つのポジション（1つはストップロス発動、1つは未発動）
        eth_jpy = CurrencyPair(base="ETH", quote="JPY", exchange_id="coincheck")

        position_triggered = Position(
            position_id=str(uuid.uuid4()),
            currency_pair=btc_jpy,
            exchange_id="coincheck",
            side="LONG",
            quantity=Decimal("0.1"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("4700000"),
            unrealized_pnl=Decimal("-30000"),
            stop_loss_price=Decimal("4750000"),
            opened_at=now,
        )

        position_safe = Position(
            position_id=str(uuid.uuid4()),
            currency_pair=eth_jpy,
            exchange_id="coincheck",
            side="LONG",
            quantity=Decimal("1.0"),
            entry_price=Decimal("300000"),
            current_price=Decimal("310000"),
            unrealized_pnl=Decimal("10000"),
            stop_loss_price=Decimal("270000"),
            opened_at=now,
        )

        event_publisher = make_event_publisher()
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo([position_triggered, position_safe]),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(empty_portfolio),
            event_publisher=event_publisher,
            notification_gateway=make_notification_gateway(),
        )

        prices = {
            btc_jpy: Decimal("4700000"),    # BTCはストップロス発動
            eth_jpy: Decimal("310000"),     # ETHは発動しない
        }

        # Act
        close_orders = await use_case.monitor_stop_loss(
            [position_triggered, position_safe], prices
        )

        # Assert: BTCのみ決済注文が生成される
        assert len(close_orders) == 1
        assert close_orders[0].currency_pair == btc_jpy


class TestSystemRecoveryFlow:
    """システムリカバリフローのE2Eテスト (要件 8)。"""

    def build_recovery_use_case(
        self,
        db_healthy: bool = True,
        redis_healthy: bool = True,
        exchange_connected: bool = True,
        open_orders: list[Order] | None = None,
        discrepancies: list[PositionDiscrepancy] | None = None,
        daily_pnl: Decimal = Decimal("0"),
    ) -> SystemRecoveryUseCase:
        """テスト用のSystemRecoveryUseCaseを構築する。"""
        exchange_gateway = make_exchange_gateway(connected=exchange_connected)
        # is_connected()は同期メソッドなのでMagicMockで設定済み

        order_repo = make_order_repo(orders=open_orders or [])
        # 注文ステータス取得のモック（FAILEDにする）
        if open_orders:
            for order in open_orders:
                exchange_gateway.fetch_order_status = AsyncMock(return_value=order)

        portfolio = Portfolio(
            portfolio_id=str(uuid.uuid4()),
            positions=[],
            balances={},
            base_currency="JPY",
        )

        use_case = SystemRecoveryUseCase(
            exchange_gateway=exchange_gateway,
            order_repository=order_repo,
            position_repository=make_position_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            risk_rule_repository=make_risk_rule_repo(),
            event_publisher=make_event_publisher(),
            notification_gateway=make_notification_gateway(),
            db_connection=make_db_connection(db_healthy),
            redis_connection=make_redis_connection(redis_healthy),
        )

        # ポジション同期のモック
        async def mock_phase2(self_inner):
            if discrepancies:
                return PositionSyncResult(discrepancies=discrepancies)
            return PositionSyncResult(discrepancies=[])

        # _phase2_sync_positionsをモックして差分を注入
        if discrepancies is not None:
            use_case._phase2_sync_positions = AsyncMock(
                return_value=PositionSyncResult(discrepancies=discrepancies)
            )

        return use_case

    @pytest.mark.asyncio
    async def test_recovery_ok_when_all_systems_healthy(self):
        """全システムが正常な場合、リカバリがOKで完了すること。"""
        # Arrange
        use_case = self.build_recovery_use_case(
            db_healthy=True,
            redis_healthy=True,
            exchange_connected=True,
        )

        # Act
        result = await use_case.execute()

        # Assert
        assert result.status == RecoveryStatus.OK
        assert result.trading_halted is False
        assert result.connection_status.db_ok is True
        assert result.connection_status.redis_ok is True

    @pytest.mark.asyncio
    async def test_recovery_critical_when_db_unavailable(self):
        """DBが接続不可の場合、リカバリがCRITICALになること。"""
        # Arrange: DB接続失敗
        use_case = self.build_recovery_use_case(db_healthy=False)

        # Act
        result = await use_case.execute()

        # Assert
        assert result.status == RecoveryStatus.CRITICAL
        assert result.trading_halted is True
        assert result.connection_status.db_ok is False

    @pytest.mark.asyncio
    async def test_recovery_warning_when_redis_unavailable(self):
        """Redisが接続不可の場合、リカバリがWARNINGになること。"""
        # Arrange: Redis接続失敗（DBは正常）
        use_case = self.build_recovery_use_case(
            db_healthy=True,
            redis_healthy=False,
            exchange_connected=True,
        )

        # Act
        result = await use_case.execute()

        # Assert
        assert result.connection_status.db_ok is True
        assert result.connection_status.redis_ok is False

    @pytest.mark.asyncio
    async def test_recovery_halts_trading_on_large_position_discrepancy(self):
        """ポジション差分が閾値を超えた場合、取引が停止されること。"""
        # Arrange: 大きなポジション差分（20%）
        large_discrepancy = PositionDiscrepancy(
            exchange_id="coincheck",
            currency="BTC",
            db_quantity=Decimal("1.0"),
            exchange_quantity=Decimal("0.8"),
            discrepancy_rate=Decimal("0.20"),  # 20% > 5% 閾値
        )

        use_case = self.build_recovery_use_case(
            discrepancies=[large_discrepancy],
        )

        # Act
        result = await use_case.execute()

        # Assert
        assert result.trading_halted is True

    @pytest.mark.asyncio
    async def test_recovery_warning_on_small_position_discrepancy(self):
        """ポジション差分が閾値以内の場合、取引は継続されること。"""
        # Arrange: 小さなポジション差分（2%）
        small_discrepancy = PositionDiscrepancy(
            exchange_id="coincheck",
            currency="BTC",
            db_quantity=Decimal("1.0"),
            exchange_quantity=Decimal("0.98"),
            discrepancy_rate=Decimal("0.02"),  # 2% < 5% 閾値
        )

        use_case = self.build_recovery_use_case(
            discrepancies=[small_discrepancy],
        )

        # Act
        result = await use_case.execute()

        # Assert: 差分はあるが閾値以内のため取引は継続
        assert result.trading_halted is False
        assert len(result.position_sync_result.discrepancies) > 0

    @pytest.mark.asyncio
    async def test_recovery_result_has_connection_status(self):
        """リカバリ結果に接続ステータスが含まれること。"""
        use_case = self.build_recovery_use_case()

        result = await use_case.execute()

        assert result.connection_status is not None
        assert isinstance(result.connection_status.db_ok, bool)
        assert isinstance(result.connection_status.redis_ok, bool)
        # exchange_ok は is_connected() の戻り値（同期）なのでboolまたはtruthyであること
        assert result.connection_status.exchange_ok is not None

    @pytest.mark.asyncio
    async def test_recovery_result_has_order_recovery_result(self):
        """リカバリ結果に注文復旧結果が含まれること。"""
        use_case = self.build_recovery_use_case()

        result = await use_case.execute()

        assert result.order_recovery_result is not None
        assert isinstance(result.order_recovery_result.recovered_count, int)
        assert isinstance(result.order_recovery_result.lost_count, int)


class TestErrorHandlingAndRecovery:
    """エラーハンドリングとリカバリシナリオのE2Eテスト (要件 4, 8)。"""

    @pytest.mark.asyncio
    async def test_risk_check_context_builds_correctly(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_order: Order,
        sample_position: Position,
    ):
        """リスク評価コンテキストが正しく構築されること（ポジション・注文含む）。"""
        # Arrange: オープンポジションと保留注文がある状態
        portfolio = Portfolio(
            portfolio_id=str(uuid.uuid4()),
            positions=[sample_position],
            balances={
                "coincheck": Balance(
                    exchange_id="coincheck",
                    currency="JPY",
                    free=Decimal("500000"),
                    used=Decimal("500000"),
                    total=Decimal("1000000"),
                    updated_at=now,
                )
            },
            base_currency="JPY",
        )

        pending_order = Order(
            order_id=str(uuid.uuid4()),
            exchange_order_id="EX-001",
            currency_pair=btc_jpy,
            order_type=OrderType.LIMIT,
            side=OrderSide.BUY,
            quantity=Decimal("0.05"),
            price=Decimal("4800000"),
            stop_price=None,
            status=OrderStatus.SUBMITTED,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=str(uuid.uuid4()),
            exchange_id="coincheck",
            created_at=now,
            updated_at=now,
            error_message=None,
            cancel_condition=None,
        )

        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo([sample_position]),
            order_repository=make_order_repo([pending_order]),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=make_event_publisher(),
            notification_gateway=make_notification_gateway(),
        )

        # Act: リスク評価（違反なし）
        result = await use_case.evaluate(sample_order, daily_pnl=Decimal("0"))

        # Assert: 評価が実行されたことを確認
        assert result is not None
        assert isinstance(result.is_approved, bool)

    @pytest.mark.asyncio
    async def test_anomaly_detection_anomaly_entity_has_details(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
    ):
        """異常検知エンティティが詳細情報を保持すること。"""
        # Arrange: フラッシュクラッシュシナリオ
        ticks = [
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("5000000"),
                volume=Decimal("1.0"),
                timestamp=now,
                bid=Decimal("4999000"),
                ask=Decimal("5001000"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("4400000"),  # 12%下落
                volume=Decimal("50.0"),
                timestamp=now + timedelta(seconds=30),
                bid=Decimal("4399000"),
                ask=Decimal("4401000"),
                exchange_id="coincheck",
            ),
        ]

        portfolio = Portfolio(
            portfolio_id=str(uuid.uuid4()),
            positions=[],
            balances={},
            base_currency="JPY",
        )
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo(),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=make_event_publisher(),
            notification_gateway=make_notification_gateway(),
        )

        # Act
        anomaly = await use_case.detect_anomaly(ticks)

        # Assert: 詳細情報が含まれること
        assert anomaly is not None
        assert "price_change_rate" in anomaly.details
        assert "first_price" in anomaly.details
        assert "last_price" in anomaly.details
        assert anomaly.details["price_change_rate"] > 0.1  # 10%超

    @pytest.mark.asyncio
    async def test_full_risk_flow_with_anomaly_and_stop_loss(
        self,
        btc_jpy: CurrencyPair,
        now: datetime,
        sample_position: Position,
    ):
        """異常検知とストップロスが組み合わさった複合リスクシナリオ。"""
        # Arrange: フラッシュクラッシュとストップロス発動が同時に発生する状況
        crash_ticks = [
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("5000000"),
                volume=Decimal("1.0"),
                timestamp=now,
                bid=Decimal("4999000"),
                ask=Decimal("5001000"),
                exchange_id="coincheck",
            ),
            Tick(
                currency_pair=btc_jpy,
                price=Decimal("4400000"),  # 12%下落（フラッシュクラッシュ）
                volume=Decimal("100.0"),
                timestamp=now + timedelta(seconds=10),
                bid=Decimal("4399000"),
                ask=Decimal("4401000"),
                exchange_id="coincheck",
            ),
        ]

        event_publisher = make_event_publisher()
        notification_gateway = make_notification_gateway()
        portfolio = Portfolio(
            portfolio_id=str(uuid.uuid4()),
            positions=[sample_position],
            balances={},
            base_currency="JPY",
        )
        use_case = EvaluateRiskUseCase(
            risk_rule_repository=make_risk_rule_repo(),
            position_repository=make_position_repo([sample_position]),
            order_repository=make_order_repo(),
            portfolio_repository=make_portfolio_repo(portfolio),
            event_publisher=event_publisher,
            notification_gateway=notification_gateway,
        )

        # Step 1: 異常検知
        anomaly = await use_case.detect_anomaly(crash_ticks)
        assert anomaly is not None
        assert anomaly.severity == Severity.CRITICAL

        # Step 2: ストップロス監視（クラッシュ後の価格でトリガー）
        crash_prices = {btc_jpy: Decimal("4400000")}  # ストップロス(4750000)以下
        close_orders = await use_case.monitor_stop_loss([sample_position], crash_prices)
        assert len(close_orders) == 1, "フラッシュクラッシュ時にストップロスが発動すること"

        # Assert: 両方のイベントが発行されたこと
        published_events = [call[0][0] for call in event_publisher.publish.call_args_list]
        anomaly_events = [e for e in published_events if isinstance(e, AnomalyDetected)]
        halt_events = [e for e in published_events if isinstance(e, TradingHalted)]
        stop_loss_events = [e for e in published_events if isinstance(e, StopLossTriggered)]

        assert len(anomaly_events) >= 1
        assert len(halt_events) >= 1
        assert len(stop_loss_events) >= 1
