"""EvaluateRiskUseCaseのテスト (タスク 13.2).

リスクルール評価、異常検知、ストップロス発動条件を網羅的にテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from src.domain.entities.market_data import CurrencyPair, Tick
from src.domain.entities.order import Order
from src.domain.entities.portfolio import Position
from src.domain.entities.risk import AnomalyDetection, RiskContext, RiskEvaluationResult, RiskRule
from src.domain.events.domain_events import (
    AnomalyDetected,
    DailyLossLimitReached,
    StopLossTriggered,
    TradingHalted,
)
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.domain.value_objects.risk_types import AnomalyType, RiskRuleType, RiskScope, Severity
from src.use_cases.evaluate_risk import EvaluateRiskUseCase
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import (
    OrderRepository,
    PortfolioRepository,
    PositionRepository,
    RiskRuleRepository,
)


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    """固定タイムスタンプ."""
    return datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def currency_pair() -> CurrencyPair:
    """テスト用通貨ペア."""
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def alt_pair() -> CurrencyPair:
    """テスト用代替通貨ペア."""
    return CurrencyPair(base="ETH", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def mock_risk_rule_repo() -> RiskRuleRepository:
    """モックのリスクルールリポジトリ."""
    repo = AsyncMock(spec=RiskRuleRepository)
    return repo


@pytest.fixture
def mock_position_repo() -> PositionRepository:
    """モックのポジションリポジトリ."""
    repo = AsyncMock(spec=PositionRepository)
    return repo


@pytest.fixture
def mock_order_repo() -> OrderRepository:
    """モックの注文リポジトリ."""
    repo = AsyncMock(spec=OrderRepository)
    return repo


@pytest.fixture
def mock_portfolio_repo() -> PortfolioRepository:
    """モックのポートフォリオリポジトリ."""
    repo = AsyncMock(spec=PortfolioRepository)
    return repo


@pytest.fixture
def mock_event_publisher() -> EventPublisher:
    """モックのイベントパブリッシャー."""
    publisher = AsyncMock(spec=EventPublisher)
    return publisher


@pytest.fixture
def mock_notification_gateway() -> NotificationGateway:
    """モックの通知ゲートウェイ."""
    gateway = AsyncMock(spec=NotificationGateway)
    gateway.send.return_value = True
    return gateway


@pytest.fixture
def use_case(
    mock_risk_rule_repo: RiskRuleRepository,
    mock_position_repo: PositionRepository,
    mock_order_repo: OrderRepository,
    mock_portfolio_repo: PortfolioRepository,
    mock_event_publisher: EventPublisher,
    mock_notification_gateway: NotificationGateway,
) -> EvaluateRiskUseCase:
    """テスト対象のユースケース."""
    return EvaluateRiskUseCase(
        risk_rule_repository=mock_risk_rule_repo,
        position_repository=mock_position_repo,
        order_repository=mock_order_repo,
        portfolio_repository=mock_portfolio_repo,
        event_publisher=mock_event_publisher,
        notification_gateway=mock_notification_gateway,
    )


def make_order(
    order_id: str = "order-001",
    currency_pair: Optional[CurrencyPair] = None,
    side: OrderSide = OrderSide.BUY,
    quantity: Decimal = Decimal("0.01"),
    price: Optional[Decimal] = Decimal("5000000"),
    exchange_id: str = "coincheck",
    now: Optional[datetime] = None,
) -> Order:
    """テスト用注文オブジェクトを生成するヘルパー."""
    if currency_pair is None:
        currency_pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    if now is None:
        now = datetime.now(timezone.utc)
    return Order(
        order_id=order_id,
        exchange_order_id=None,
        currency_pair=currency_pair,
        order_type=OrderType.MARKET,
        side=side,
        quantity=quantity,
        price=price,
        stop_price=None,
        status=OrderStatus.PENDING,
        filled_quantity=Decimal("0"),
        average_fill_price=None,
        signal_id=None,
        exchange_id=exchange_id,
        created_at=now,
        updated_at=now,
        error_message=None,
        cancel_condition=None,
    )


def make_position(
    position_id: str = "pos-001",
    currency_pair: Optional[CurrencyPair] = None,
    entry_price: Decimal = Decimal("5000000"),
    current_price: Decimal = Decimal("5000000"),
    quantity: Decimal = Decimal("0.01"),
    stop_loss_price: Optional[Decimal] = None,
    exchange_id: str = "coincheck",
    now: Optional[datetime] = None,
) -> Position:
    """テスト用ポジションオブジェクトを生成するヘルパー."""
    if currency_pair is None:
        currency_pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    if now is None:
        now = datetime.now(timezone.utc)
    unrealized_pnl = quantity * (current_price - entry_price)
    return Position(
        position_id=position_id,
        currency_pair=currency_pair,
        exchange_id=exchange_id,
        side="LONG",
        quantity=quantity,
        entry_price=entry_price,
        current_price=current_price,
        unrealized_pnl=unrealized_pnl,
        stop_loss_price=stop_loss_price,
        opened_at=now,
    )


def make_risk_rule(
    rule_id: str = "rule-001",
    rule_type: RiskRuleType = RiskRuleType.DAILY_LOSS_LIMIT,
    threshold: Decimal = Decimal("100000"),
    scope: RiskScope = RiskScope.GLOBAL,
    currency_pair: Optional[CurrencyPair] = None,
    exchange_id: Optional[str] = None,
    is_active: bool = True,
) -> RiskRule:
    """テスト用リスクルールを生成するヘルパー."""
    return RiskRule(
        rule_id=rule_id,
        rule_type=rule_type,
        scope=scope,
        currency_pair=currency_pair,
        exchange_id=exchange_id,
        threshold=threshold,
        is_active=is_active,
    )


# ---------------------------------------------------------------------------
# evaluate メソッドのテスト
# ---------------------------------------------------------------------------


class TestEvaluate:
    """evaluate(proposed_order) メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_全ルールが承認する場合_is_approved_True(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_position_repo: PositionRepository,
        mock_order_repo: OrderRepository,
        mock_portfolio_repo,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """アクティブなルールが全て承認する場合、結果は is_approved=True になる."""
        rule = make_risk_rule(
            rule_id="rule-001",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("100000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]
        mock_position_repo.get_open_positions.return_value = []
        mock_order_repo.get_pending_orders.return_value = []

        from src.domain.entities.portfolio import Balance, Portfolio
        portfolio = Portfolio(
            portfolio_id="port-001",
            positions=[],
            balances={"coincheck": Balance(
                exchange_id="coincheck",
                currency="JPY",
                free=Decimal("1000000"),
                used=Decimal("0"),
                total=Decimal("1000000"),
                updated_at=now,
            )},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        order = make_order(currency_pair=currency_pair, now=now)
        result = await use_case.evaluate(order)

        assert result.is_approved is True
        assert len(result.violated_rules) == 0
        assert len(result.rejection_reasons) == 0

    @pytest.mark.asyncio
    async def test_日次損失上限違反で注文を拒否する(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_position_repo: PositionRepository,
        mock_order_repo: OrderRepository,
        mock_portfolio_repo,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """日次損失が上限を超えた場合、注文を拒否する."""
        rule = make_risk_rule(
            rule_id="rule-001",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("50000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]
        mock_position_repo.get_open_positions.return_value = []
        mock_order_repo.get_pending_orders.return_value = []

        from src.domain.entities.portfolio import Balance, Portfolio
        portfolio = Portfolio(
            portfolio_id="port-001",
            positions=[],
            balances={"coincheck": Balance(
                exchange_id="coincheck",
                currency="JPY",
                free=Decimal("950000"),
                used=Decimal("0"),
                total=Decimal("950000"),
                updated_at=now,
            )},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        order = make_order(currency_pair=currency_pair, now=now)
        # 日次PnLが -60000 (上限50000超過)
        result = await use_case.evaluate(order, daily_pnl=Decimal("-60000"))

        assert result.is_approved is False
        assert len(result.violated_rules) > 0
        assert any("Daily loss" in r for r in result.rejection_reasons)

    @pytest.mark.asyncio
    async def test_複数ルールのうち1つが違反する場合_全体で拒否される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_position_repo: PositionRepository,
        mock_order_repo: OrderRepository,
        mock_portfolio_repo,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """複数のルールのうち1つが違反した場合、注文全体が拒否される."""
        rule_ok = make_risk_rule(
            rule_id="rule-ok",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("1000000"),
        )
        rule_fail = make_risk_rule(
            rule_id="rule-fail",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("10000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule_ok, rule_fail]
        mock_position_repo.get_open_positions.return_value = []
        mock_order_repo.get_pending_orders.return_value = []

        from src.domain.entities.portfolio import Balance, Portfolio
        portfolio = Portfolio(
            portfolio_id="port-001",
            positions=[],
            balances={},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        order = make_order(currency_pair=currency_pair, now=now)
        result = await use_case.evaluate(order, daily_pnl=Decimal("-50000"))

        assert result.is_approved is False
        assert len(result.violated_rules) >= 1

    @pytest.mark.asyncio
    async def test_アクティブなルールが0件の場合_承認される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_position_repo: PositionRepository,
        mock_order_repo: OrderRepository,
        mock_portfolio_repo,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """アクティブなルールが存在しない場合、デフォルトで承認される."""
        mock_risk_rule_repo.get_active_rules.return_value = []
        mock_position_repo.get_open_positions.return_value = []
        mock_order_repo.get_pending_orders.return_value = []

        from src.domain.entities.portfolio import Portfolio
        portfolio = Portfolio(
            portfolio_id="port-001",
            positions=[],
            balances={},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        order = make_order(currency_pair=currency_pair, now=now)
        result = await use_case.evaluate(order)

        assert result.is_approved is True

    @pytest.mark.asyncio
    async def test_非アクティブなルールは評価されない(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_position_repo: PositionRepository,
        mock_order_repo: OrderRepository,
        mock_portfolio_repo,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """is_active=False のルールはリポジトリが返さないため評価されない.

        (リポジトリはアクティブなルールのみを返すことが前提)
        """
        # リポジトリは get_active_rules を使用するため非アクティブルールを返さない
        mock_risk_rule_repo.get_active_rules.return_value = []
        mock_position_repo.get_open_positions.return_value = []
        mock_order_repo.get_pending_orders.return_value = []

        from src.domain.entities.portfolio import Portfolio
        portfolio = Portfolio(
            portfolio_id="port-001",
            positions=[],
            balances={},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        order = make_order(currency_pair=currency_pair, now=now)
        result = await use_case.evaluate(order)

        # get_active_rules が呼ばれたことを確認
        mock_risk_rule_repo.get_active_rules.assert_called_once()
        assert result.is_approved is True

    @pytest.mark.asyncio
    async def test_拒否理由が記録される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_position_repo: PositionRepository,
        mock_order_repo: OrderRepository,
        mock_portfolio_repo,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """リスク違反時に拒否理由が記録される."""
        rule = make_risk_rule(
            rule_id="rule-001",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("10000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]
        mock_position_repo.get_open_positions.return_value = []
        mock_order_repo.get_pending_orders.return_value = []

        from src.domain.entities.portfolio import Portfolio
        portfolio = Portfolio(
            portfolio_id="port-001",
            positions=[],
            balances={},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        order = make_order(currency_pair=currency_pair, now=now)
        result = await use_case.evaluate(order, daily_pnl=Decimal("-20000"))

        assert not result.is_approved
        assert len(result.rejection_reasons) > 0
        # 拒否理由は非空文字列であること
        for reason in result.rejection_reasons:
            assert isinstance(reason, str)
            assert len(reason) > 0


# ---------------------------------------------------------------------------
# monitor_stop_loss メソッドのテスト
# ---------------------------------------------------------------------------


class TestMonitorStopLoss:
    """monitor_stop_loss メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_ストップロス未設定のポジションは無視される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """stop_loss_price が None のポジションは決済注文が生成されない."""
        position = make_position(
            stop_loss_price=None,
            currency_pair=currency_pair,
            now=now,
        )
        prices = {currency_pair: Decimal("4500000")}

        orders = await use_case.monitor_stop_loss([position], prices)

        assert orders == []
        mock_event_publisher.publish.assert_not_called()

    @pytest.mark.asyncio
    async def test_ストップロス価格に到達した場合_決済注文が生成される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """current_price がストップロス価格を下回った場合、決済注文が生成される."""
        position = make_position(
            stop_loss_price=Decimal("4800000"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("4700000"),  # ストップロス価格を下回っている
            currency_pair=currency_pair,
            now=now,
        )
        prices = {currency_pair: Decimal("4700000")}

        orders = await use_case.monitor_stop_loss([position], prices)

        assert len(orders) == 1
        order = orders[0]
        assert order.side == OrderSide.SELL
        assert order.quantity == position.quantity
        assert order.currency_pair == currency_pair

    @pytest.mark.asyncio
    async def test_ストップロス発動時にイベントが発行される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """ストップロスが発動した際に StopLossTriggered イベントが発行される."""
        position = make_position(
            stop_loss_price=Decimal("4800000"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("4700000"),
            currency_pair=currency_pair,
            now=now,
        )
        prices = {currency_pair: Decimal("4700000")}

        await use_case.monitor_stop_loss([position], prices)

        mock_event_publisher.publish.assert_called_once()
        call_args = mock_event_publisher.publish.call_args[0][0]
        assert isinstance(call_args, StopLossTriggered)
        assert call_args.position == position

    @pytest.mark.asyncio
    async def test_ストップロス未到達のポジションは無視される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """current_price がストップロス価格を上回っている場合、決済注文は生成されない."""
        position = make_position(
            stop_loss_price=Decimal("4800000"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("5100000"),  # ストップロス価格を上回っている
            currency_pair=currency_pair,
            now=now,
        )
        prices = {currency_pair: Decimal("5100000")}

        orders = await use_case.monitor_stop_loss([position], prices)

        assert orders == []
        mock_event_publisher.publish.assert_not_called()

    @pytest.mark.asyncio
    async def test_複数ポジションで一部がストップロス到達(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        now: datetime,
        currency_pair: CurrencyPair,
        alt_pair: CurrencyPair,
    ):
        """複数ポジションのうち一部だけがストップロス条件を満たす場合."""
        position_triggered = make_position(
            position_id="pos-triggered",
            stop_loss_price=Decimal("4800000"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("4700000"),
            currency_pair=currency_pair,
            now=now,
        )
        position_ok = make_position(
            position_id="pos-ok",
            stop_loss_price=Decimal("200000"),
            entry_price=Decimal("300000"),
            current_price=Decimal("310000"),  # ストップロス未到達
            currency_pair=alt_pair,
            now=now,
        )
        prices = {
            currency_pair: Decimal("4700000"),
            alt_pair: Decimal("310000"),
        }

        orders = await use_case.monitor_stop_loss([position_triggered, position_ok], prices)

        assert len(orders) == 1
        assert orders[0].currency_pair == currency_pair

    @pytest.mark.asyncio
    async def test_価格が存在しないポジションはスキップされる(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """prices に対応する通貨ペアが存在しない場合、そのポジションはスキップされる."""
        position = make_position(
            stop_loss_price=Decimal("4800000"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("4700000"),
            currency_pair=currency_pair,
            now=now,
        )
        prices = {}  # 価格情報なし

        orders = await use_case.monitor_stop_loss([position], prices)

        assert orders == []


# ---------------------------------------------------------------------------
# detect_anomaly メソッドのテスト
# ---------------------------------------------------------------------------


class TestDetectAnomaly:
    """detect_anomaly メソッドのテスト."""

    def make_tick(
        self,
        price: Decimal,
        currency_pair: Optional[CurrencyPair] = None,
        now: Optional[datetime] = None,
        volume: Decimal = Decimal("1.0"),
    ) -> Tick:
        """テスト用ティックを生成するヘルパー."""
        if currency_pair is None:
            currency_pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        if now is None:
            now = datetime.now(timezone.utc)
        return Tick(
            currency_pair=currency_pair,
            price=price,
            volume=volume,
            timestamp=now,
            bid=price - Decimal("100"),
            ask=price + Decimal("100"),
            exchange_id="coincheck",
        )

    @pytest.mark.asyncio
    async def test_正常な価格変動では異常検知しない(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """価格変動が閾値以内なら AnomalyDetection は None を返す."""
        # 5% 以内の変動 (正常)
        ticks = [
            self.make_tick(Decimal("5000000"), currency_pair, now),
            self.make_tick(Decimal("5100000"), currency_pair, now),  # +2%
            self.make_tick(Decimal("5050000"), currency_pair, now),
        ]

        result = await use_case.detect_anomaly(ticks)

        assert result is None
        mock_event_publisher.publish.assert_not_called()
        mock_notification_gateway.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_フラッシュクラッシュを検知する(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """急激な価格下落 (>10%) でフラッシュクラッシュを検知する."""
        ticks = [
            self.make_tick(Decimal("5000000"), currency_pair, now),
            self.make_tick(Decimal("4000000"), currency_pair, now),  # -20% (閾値超過)
        ]

        result = await use_case.detect_anomaly(ticks)

        assert result is not None
        assert result.detection_type == AnomalyType.FLASH_CRASH
        assert result.currency_pair == currency_pair

    @pytest.mark.asyncio
    async def test_フラッシュクラッシュ検知時にAnomalyDetectedイベントが発行される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """フラッシュクラッシュ検知時に AnomalyDetected イベントが発行される."""
        ticks = [
            self.make_tick(Decimal("5000000"), currency_pair, now),
            self.make_tick(Decimal("4000000"), currency_pair, now),  # -20%
        ]

        await use_case.detect_anomaly(ticks)

        mock_event_publisher.publish.assert_called()
        published_events = [c[0][0] for c in mock_event_publisher.publish.call_args_list]
        anomaly_events = [e for e in published_events if isinstance(e, AnomalyDetected)]
        assert len(anomaly_events) >= 1

    @pytest.mark.asyncio
    async def test_CRITICALな異常検知時に取引停止イベントが発行される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """CRITICAL な異常 (>10%) 検知時に TradingHalted イベントが発行される."""
        ticks = [
            self.make_tick(Decimal("5000000"), currency_pair, now),
            self.make_tick(Decimal("4000000"), currency_pair, now),  # -20%
        ]

        result = await use_case.detect_anomaly(ticks)

        assert result is not None
        assert result.severity == Severity.CRITICAL
        assert result.should_halt_trading() is True

        # TradingHalted イベントが発行されているか確認
        published_events = [c[0][0] for c in mock_event_publisher.publish.call_args_list]
        halted_events = [e for e in published_events if isinstance(e, TradingHalted)]
        assert len(halted_events) >= 1

    @pytest.mark.asyncio
    async def test_WARNING_レベルの異常では取引停止しない(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """WARNING レベルの異常では取引停止イベントは発行されない (>5% 以上 10% 未満)."""
        ticks = [
            self.make_tick(Decimal("5000000"), currency_pair, now),
            self.make_tick(Decimal("4600000"), currency_pair, now),  # -8% (WARNING範囲)
        ]

        result = await use_case.detect_anomaly(ticks)

        assert result is not None
        assert result.severity == Severity.WARNING
        assert result.should_halt_trading() is False

        # TradingHalted は発行されない
        published_events = [c[0][0] for c in mock_event_publisher.publish.call_args_list]
        halted_events = [e for e in published_events if isinstance(e, TradingHalted)]
        assert len(halted_events) == 0

    @pytest.mark.asyncio
    async def test_異常検知時にアラートが送信される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """異常検知時に通知ゲートウェイを通じてアラートが送信される."""
        ticks = [
            self.make_tick(Decimal("5000000"), currency_pair, now),
            self.make_tick(Decimal("4000000"), currency_pair, now),  # -20%
        ]

        await use_case.detect_anomaly(ticks)

        mock_notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_ティックが1件以下の場合は異常検知しない(
        self,
        use_case: EvaluateRiskUseCase,
        mock_event_publisher: EventPublisher,
        now: datetime,
        currency_pair: CurrencyPair,
    ):
        """ティックが1件しかない場合、比較できないため None を返す."""
        ticks = [self.make_tick(Decimal("5000000"), currency_pair, now)]

        result = await use_case.detect_anomaly(ticks)

        assert result is None

    @pytest.mark.asyncio
    async def test_空リストの場合は異常検知しない(
        self,
        use_case: EvaluateRiskUseCase,
        now: datetime,
    ):
        """ティックが空リストの場合、None を返す."""
        result = await use_case.detect_anomaly([])

        assert result is None


# ---------------------------------------------------------------------------
# check_daily_loss_limit メソッドのテスト
# ---------------------------------------------------------------------------


class TestCheckDailyLossLimit:
    """check_daily_loss_limit メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_損失が上限未満なら取引継続(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
    ):
        """日次損失が上限未満の場合、True (取引可能) を返す."""
        rule = make_risk_rule(
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("100000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]

        can_trade = await use_case.check_daily_loss_limit(Decimal("-50000"))

        assert can_trade is True
        mock_event_publisher.publish.assert_not_called()

    @pytest.mark.asyncio
    async def test_損失が上限に達したら取引停止(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
    ):
        """日次損失が上限に達した場合、False (取引停止) を返す."""
        rule = make_risk_rule(
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("100000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]

        can_trade = await use_case.check_daily_loss_limit(Decimal("-120000"))

        assert can_trade is False

    @pytest.mark.asyncio
    async def test_日次損失上限到達時にDailyLossLimitReachedイベントが発行される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
    ):
        """日次損失上限到達時に DailyLossLimitReached イベントが発行される."""
        rule = make_risk_rule(
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("100000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]

        await use_case.check_daily_loss_limit(Decimal("-120000"))

        mock_event_publisher.publish.assert_called_once()
        call_args = mock_event_publisher.publish.call_args[0][0]
        assert isinstance(call_args, DailyLossLimitReached)
        assert call_args.daily_pnl == Decimal("-120000")

    @pytest.mark.asyncio
    async def test_日次損失上限到達時に通知が送信される(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        now: datetime,
    ):
        """日次損失上限到達時に通知が送信される."""
        rule = make_risk_rule(
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("100000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]

        await use_case.check_daily_loss_limit(Decimal("-120000"))

        mock_notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_日次損失ルールが存在しない場合_取引継続(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_event_publisher: EventPublisher,
        now: datetime,
    ):
        """DAILY_LOSS_LIMIT ルールが存在しない場合、True を返す."""
        mock_risk_rule_repo.get_active_rules.return_value = []

        can_trade = await use_case.check_daily_loss_limit(Decimal("-999999"))

        assert can_trade is True

    @pytest.mark.asyncio
    async def test_損失がゼロの場合は取引継続(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_event_publisher: EventPublisher,
        now: datetime,
    ):
        """日次PnLがゼロの場合、True を返す."""
        rule = make_risk_rule(
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("100000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]

        can_trade = await use_case.check_daily_loss_limit(Decimal("0"))

        assert can_trade is True

    @pytest.mark.asyncio
    async def test_損益がプラスの場合は取引継続(
        self,
        use_case: EvaluateRiskUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_event_publisher: EventPublisher,
        now: datetime,
    ):
        """日次PnLがプラスの場合、True を返す."""
        rule = make_risk_rule(
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            threshold=Decimal("100000"),
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]

        can_trade = await use_case.check_daily_loss_limit(Decimal("50000"))

        assert can_trade is True
