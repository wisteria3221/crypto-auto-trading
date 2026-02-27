"""ManageOrdersUseCaseのテスト (タスク 14.5).

注文管理ユースケースの正常フロー、べき等性、排他制御、リカバリをテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.order import CancelCondition, Order, Trade
from src.domain.entities.portfolio import Balance, Portfolio, Position
from src.domain.entities.strategy import Signal, SignalType
from src.domain.events.domain_events import (
    OrderCancelled,
    OrderFailed,
    OrderFilled,
    OrderPlaced,
)
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import (
    OrderRepository,
    PortfolioRepository,
    PositionRepository,
)
from src.use_cases.manage_orders import ManageOrdersUseCase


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
def mock_exchange_gateway() -> ExchangeGateway:
    """モックの取引所ゲートウェイ."""
    gateway = AsyncMock(spec=ExchangeGateway)
    gateway.is_connected.return_value = True
    return gateway


@pytest.fixture
def mock_order_repo() -> OrderRepository:
    """モックの注文リポジトリ."""
    repo = AsyncMock(spec=OrderRepository)
    return repo


@pytest.fixture
def mock_position_repo() -> PositionRepository:
    """モックのポジションリポジトリ."""
    repo = AsyncMock(spec=PositionRepository)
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
def mock_risk_evaluator():
    """モックのリスク評価インターフェース."""
    evaluator = AsyncMock()
    # デフォルトで承認するリスク評価結果
    result = MagicMock()
    result.is_approved = True
    result.rejection_reasons = []
    evaluator.evaluate.return_value = result
    return evaluator


@pytest.fixture
def use_case(
    mock_exchange_gateway: ExchangeGateway,
    mock_order_repo: OrderRepository,
    mock_position_repo: PositionRepository,
    mock_portfolio_repo: PortfolioRepository,
    mock_event_publisher: EventPublisher,
    mock_notification_gateway: NotificationGateway,
    mock_risk_evaluator,
) -> ManageOrdersUseCase:
    """テスト対象のユースケース."""
    return ManageOrdersUseCase(
        exchange_gateway=mock_exchange_gateway,
        order_repository=mock_order_repo,
        risk_evaluator=mock_risk_evaluator,
        event_publisher=mock_event_publisher,
        notification_gateway=mock_notification_gateway,
        position_repository=mock_position_repo,
        portfolio_repository=mock_portfolio_repo,
    )


def make_signal(
    signal_id: str = "signal-001",
    currency_pair: Optional[CurrencyPair] = None,
    signal_type: SignalType = SignalType.BUY,
    quantity: Decimal = Decimal("0.01"),
    price: Decimal = Decimal("5000000"),
    confidence: float = 0.8,
    now: Optional[datetime] = None,
) -> Signal:
    """テスト用シグナルオブジェクトを生成するヘルパー."""
    if currency_pair is None:
        currency_pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    if now is None:
        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
    return Signal(
        signal_id=signal_id,
        strategy_id="strategy-001",
        currency_pair=currency_pair,
        signal_type=signal_type,
        recommended_quantity=quantity,
        confidence=confidence,
        price_at_signal=price,
        generated_at=now,
        metadata={},
    )


def make_order(
    order_id: str = "order-001",
    currency_pair: Optional[CurrencyPair] = None,
    side: OrderSide = OrderSide.BUY,
    quantity: Decimal = Decimal("0.01"),
    price: Optional[Decimal] = Decimal("5000000"),
    status: OrderStatus = OrderStatus.PENDING,
    exchange_order_id: Optional[str] = None,
    signal_id: Optional[str] = "signal-001",
    exchange_id: str = "coincheck",
    now: Optional[datetime] = None,
    cancel_condition: Optional[CancelCondition] = None,
) -> Order:
    """テスト用注文オブジェクトを生成するヘルパー."""
    if currency_pair is None:
        currency_pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    if now is None:
        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
    return Order(
        order_id=order_id,
        exchange_order_id=exchange_order_id,
        currency_pair=currency_pair,
        order_type=OrderType.MARKET,
        side=side,
        quantity=quantity,
        price=price,
        stop_price=None,
        status=status,
        filled_quantity=Decimal("0"),
        average_fill_price=None,
        signal_id=signal_id,
        exchange_id=exchange_id,
        created_at=now,
        updated_at=now,
        error_message=None,
        cancel_condition=cancel_condition,
    )


# ---------------------------------------------------------------------------
# テスト: place_order (タスク 14.1 - シグナルから注文を生成しリスクチェック後に送信)
# ---------------------------------------------------------------------------


class TestPlaceOrder:
    """place_orderメソッドのテスト."""

    @pytest.mark.asyncio
    async def test_place_order_success(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """正常フロー: シグナルから注文を生成し、リスクチェック後に取引所へ送信する."""
        signal = make_signal(currency_pair=currency_pair, now=now)
        submitted_order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-order-001",
            now=now,
        )
        mock_exchange_gateway.place_order.return_value = submitted_order

        result = await use_case.place_order(signal)

        # リスク評価が呼び出されていることを確認
        use_case._risk_evaluator.evaluate.assert_awaited_once()

        # 取引所へ注文が送信されていることを確認
        mock_exchange_gateway.place_order.assert_awaited_once()

        # リポジトリに保存されていることを確認
        mock_order_repo.save.assert_awaited_once()

        # イベントが発行されていることを確認
        published_events = [
            call_args[0][0]
            for call_args in mock_event_publisher.publish.call_args_list
        ]
        assert any(isinstance(e, OrderPlaced) for e in published_events)

        # 戻り値が注文エンティティであることを確認
        assert isinstance(result, Order)

    @pytest.mark.asyncio
    async def test_place_order_risk_rejected(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        mock_risk_evaluator,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """リスクチェック失敗時: 注文を拒否し取引所には送信しない."""
        # リスク評価で拒否する設定
        risk_result = MagicMock()
        risk_result.is_approved = False
        risk_result.rejection_reasons = ["日次損失上限超過"]
        mock_risk_evaluator.evaluate.return_value = risk_result

        signal = make_signal(currency_pair=currency_pair, now=now)

        result = await use_case.place_order(signal)

        # 取引所への送信が行われていないことを確認
        mock_exchange_gateway.place_order.assert_not_awaited()

        # 保存が行われていないことを確認 (もしくは FAILED ステータスで保存)
        # 注文は FAILED ステータスで返却される
        assert result.status == OrderStatus.FAILED

    @pytest.mark.asyncio
    async def test_place_order_idempotency(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """べき等性: 同じシグナルIDで既存の注文がある場合は重複して送信しない."""
        signal = make_signal(signal_id="signal-dup", currency_pair=currency_pair, now=now)
        existing_order = make_order(
            order_id="order-existing",
            currency_pair=currency_pair,
            signal_id="signal-dup",
            status=OrderStatus.SUBMITTED,
            now=now,
        )
        # 既存の注文が見つかる設定
        mock_order_repo.get_orders_by_signal.return_value = [existing_order]

        result = await use_case.place_order(signal)

        # 取引所への送信が行われていないことを確認 (既存注文を返す)
        mock_exchange_gateway.place_order.assert_not_awaited()

        # 既存注文が返却されることを確認
        assert result.order_id == "order-existing"

    @pytest.mark.asyncio
    async def test_place_order_exchange_error(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """取引所エラー時: 注文をFAILEDステータスで保存しOrderFailedイベントを発行する."""
        signal = make_signal(currency_pair=currency_pair, now=now)
        mock_exchange_gateway.place_order.side_effect = Exception("取引所接続エラー")

        result = await use_case.place_order(signal)

        # 注文が FAILED ステータスになっていることを確認
        assert result.status == OrderStatus.FAILED
        assert result.error_message is not None

        # OrderFailed イベントが発行されていることを確認
        published_events = [
            call_args[0][0]
            for call_args in mock_event_publisher.publish.call_args_list
        ]
        assert any(isinstance(e, OrderFailed) for e in published_events)


# ---------------------------------------------------------------------------
# テスト: sync_order_status (タスク 14.2 - 注文ステータス同期)
# ---------------------------------------------------------------------------


class TestSyncOrderStatus:
    """sync_order_statusメソッドのテスト."""

    @pytest.mark.asyncio
    async def test_sync_order_status_filled(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """約定時: ステータスをFILLEDに更新しOrderFilledイベントを発行する."""
        order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-001",
            now=now,
        )
        mock_order_repo.get_by_id.return_value = order
        mock_exchange_gateway.get_order_status.return_value = OrderStatus.FILLED

        result = await use_case.sync_order_status("order-001")

        # ステータスが更新されていることを確認
        assert result.status == OrderStatus.FILLED

        # リポジトリで更新されていることを確認
        mock_order_repo.update.assert_awaited_once()

        # OrderFilled イベントが発行されていることを確認
        published_events = [
            call_args[0][0]
            for call_args in mock_event_publisher.publish.call_args_list
        ]
        assert any(isinstance(e, OrderFilled) for e in published_events)

    @pytest.mark.asyncio
    async def test_sync_order_status_no_change(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """ステータス変更なし: リポジトリ更新とイベント発行はしない."""
        order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-001",
            now=now,
        )
        mock_order_repo.get_by_id.return_value = order
        mock_exchange_gateway.get_order_status.return_value = OrderStatus.SUBMITTED

        result = await use_case.sync_order_status("order-001")

        # ステータスが変更されていないことを確認
        assert result.status == OrderStatus.SUBMITTED

        # リポジトリ更新が行われていないことを確認
        mock_order_repo.update.assert_not_awaited()

        # イベントが発行されていないことを確認
        mock_event_publisher.publish.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_sync_order_status_order_not_found(
        self,
        use_case: ManageOrdersUseCase,
        mock_order_repo: OrderRepository,
        now: datetime,
    ) -> None:
        """注文が見つからない場合: 例外を発生させる."""
        mock_order_repo.get_by_id.return_value = None

        with pytest.raises(ValueError, match="order-999"):
            await use_case.sync_order_status("order-999")


# ---------------------------------------------------------------------------
# テスト: cancel_expired_orders (タスク 14.2 - 期限切れ注文のキャンセル)
# ---------------------------------------------------------------------------


class TestCancelExpiredOrders:
    """cancel_expired_ordersメソッドのテスト."""

    @pytest.mark.asyncio
    async def test_cancel_expired_orders(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """期限切れ条件を満たす注文をキャンセルする."""
        from datetime import timedelta

        # 期限切れ条件を持つ注文 (max_age_seconds=60、作成から120秒経過)
        cancel_condition = CancelCondition(max_age_seconds=60)
        old_time = datetime(2026, 2, 21, 11, 58, 0, tzinfo=timezone.utc)
        expired_order = make_order(
            order_id="order-expired",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-expired",
            cancel_condition=cancel_condition,
            now=old_time,
        )
        mock_order_repo.get_pending_orders.return_value = [expired_order]
        mock_exchange_gateway.cancel_order.return_value = True

        with patch("src.use_cases.manage_orders.datetime") as mock_dt:
            mock_dt.now.return_value = now
            result = await use_case.cancel_expired_orders()

        # キャンセルが実行されていることを確認
        mock_exchange_gateway.cancel_order.assert_awaited_once_with("ex-expired")

        # キャンセルされた注文が返却されることを確認
        assert len(result) == 1
        assert result[0].order_id == "order-expired"
        assert result[0].status == OrderStatus.CANCELLED

        # OrderCancelled イベントが発行されていることを確認
        published_events = [
            call_args[0][0]
            for call_args in mock_event_publisher.publish.call_args_list
        ]
        assert any(isinstance(e, OrderCancelled) for e in published_events)

    @pytest.mark.asyncio
    async def test_cancel_expired_orders_not_expired(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """期限切れでない注文はキャンセルしない."""
        # 期限切れ条件を持つが、まだ期限切れでない注文
        cancel_condition = CancelCondition(max_age_seconds=3600)
        recent_order = make_order(
            order_id="order-recent",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-recent",
            cancel_condition=cancel_condition,
            now=now,
        )
        mock_order_repo.get_pending_orders.return_value = [recent_order]

        with patch("src.use_cases.manage_orders.datetime") as mock_dt:
            mock_dt.now.return_value = now
            result = await use_case.cancel_expired_orders()

        # キャンセルが実行されていないことを確認
        mock_exchange_gateway.cancel_order.assert_not_awaited()

        # 空のリストが返却されることを確認
        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_cancel_order_no_condition(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """キャンセル条件がない注文はキャンセルしない."""
        order_no_condition = make_order(
            order_id="order-no-cond",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-no-cond",
            cancel_condition=None,
            now=now,
        )
        mock_order_repo.get_pending_orders.return_value = [order_no_condition]

        with patch("src.use_cases.manage_orders.datetime") as mock_dt:
            mock_dt.now.return_value = now
            result = await use_case.cancel_expired_orders()

        mock_exchange_gateway.cancel_order.assert_not_awaited()
        assert len(result) == 0


# ---------------------------------------------------------------------------
# テスト: process_concurrent_signals (タスク 14.2 - 並行シグナル制御)
# ---------------------------------------------------------------------------


class TestProcessConcurrentSignals:
    """process_concurrent_signalsメソッドのテスト."""

    @pytest.mark.asyncio
    async def test_process_concurrent_signals_success(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """複数シグナルを優先度順に処理する."""
        signals = [
            make_signal(signal_id="signal-low", confidence=0.5, now=now),
            make_signal(signal_id="signal-high", confidence=0.9, now=now),
        ]
        submitted_order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-001",
            now=now,
        )
        mock_exchange_gateway.place_order.return_value = submitted_order
        mock_order_repo.get_orders_by_signal.return_value = []

        results = await use_case.process_concurrent_signals(signals)

        # 全シグナルが処理されていることを確認
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_process_concurrent_signals_max_limit(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """同時処理上限を超えるシグナルは処理しない."""
        # 上限 (デフォルト5) を超える数のシグナルを作成
        signals = [
            make_signal(signal_id=f"signal-{i}", confidence=0.8, now=now)
            for i in range(10)
        ]
        submitted_order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-001",
            now=now,
        )
        mock_exchange_gateway.place_order.return_value = submitted_order
        mock_order_repo.get_orders_by_signal.return_value = []

        results = await use_case.process_concurrent_signals(signals)

        # 上限数のみ処理されていることを確認
        assert len(results) <= use_case.MAX_CONCURRENT_ORDERS


# ---------------------------------------------------------------------------
# テスト: handle_order_filled (タスク 14.3 - 排他的ポジション・残高更新)
# ---------------------------------------------------------------------------


class TestHandleOrderFilled:
    """handle_order_filledメソッドのテスト."""

    @pytest.mark.asyncio
    async def test_handle_order_filled_creates_position(
        self,
        use_case: ManageOrdersUseCase,
        mock_position_repo: PositionRepository,
        mock_portfolio_repo: PortfolioRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """BUY注文約定時にポジションを作成する."""
        order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            status=OrderStatus.FILLED,
            exchange_order_id="ex-001",
            now=now,
        )
        order.filled_quantity = Decimal("0.01")
        order.average_fill_price = Decimal("5000000")

        trade = Trade(
            trade_id="trade-001",
            order_id="order-001",
            currency_pair=currency_pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=Decimal("5000000"),
            fee=Decimal("500"),
            fee_currency="JPY",
            executed_at=now,
            exchange_id="coincheck",
        )

        # ポジションが存在しない設定
        mock_position_repo.get_by_pair.return_value = []

        # ポートフォリオのモック
        portfolio = Portfolio(
            portfolio_id="portfolio-001",
            positions=[],
            balances={},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        await use_case.handle_order_filled(order, trade)

        # ポジションが保存されていることを確認
        mock_position_repo.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_handle_order_filled_updates_existing_position(
        self,
        use_case: ManageOrdersUseCase,
        mock_position_repo: PositionRepository,
        mock_portfolio_repo: PortfolioRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """既存ポジションがある場合は更新する."""
        order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            status=OrderStatus.FILLED,
            exchange_order_id="ex-001",
            now=now,
        )
        order.filled_quantity = Decimal("0.01")
        order.average_fill_price = Decimal("5000000")

        trade = Trade(
            trade_id="trade-001",
            order_id="order-001",
            currency_pair=currency_pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=Decimal("5000000"),
            fee=Decimal("500"),
            fee_currency="JPY",
            executed_at=now,
            exchange_id="coincheck",
        )

        existing_position = Position(
            position_id="pos-001",
            currency_pair=currency_pair,
            exchange_id="coincheck",
            side="SPOT",
            quantity=Decimal("0.01"),
            entry_price=Decimal("4900000"),
            current_price=Decimal("5000000"),
            unrealized_pnl=Decimal("1000"),
            stop_loss_price=None,
            opened_at=now,
        )
        mock_position_repo.get_by_pair.return_value = [existing_position]

        portfolio = Portfolio(
            portfolio_id="portfolio-001",
            positions=[existing_position],
            balances={},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        await use_case.handle_order_filled(order, trade)

        # ポジションが更新されていることを確認
        mock_position_repo.update.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_handle_order_filled_exclusive_lock(
        self,
        use_case: ManageOrdersUseCase,
        mock_position_repo: PositionRepository,
        mock_portfolio_repo: PortfolioRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """排他制御: 並行して実行されても一貫性を保つ."""
        import asyncio

        order1 = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            status=OrderStatus.FILLED,
            exchange_order_id="ex-001",
            now=now,
        )
        order1.filled_quantity = Decimal("0.01")
        order1.average_fill_price = Decimal("5000000")

        order2 = make_order(
            order_id="order-002",
            currency_pair=currency_pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.02"),
            status=OrderStatus.FILLED,
            exchange_order_id="ex-002",
            now=now,
        )
        order2.filled_quantity = Decimal("0.02")
        order2.average_fill_price = Decimal("5100000")

        trade1 = Trade(
            trade_id="trade-001",
            order_id="order-001",
            currency_pair=currency_pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=Decimal("5000000"),
            fee=Decimal("500"),
            fee_currency="JPY",
            executed_at=now,
            exchange_id="coincheck",
        )
        trade2 = Trade(
            trade_id="trade-002",
            order_id="order-002",
            currency_pair=currency_pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.02"),
            price=Decimal("5100000"),
            fee=Decimal("1020"),
            fee_currency="JPY",
            executed_at=now,
            exchange_id="coincheck",
        )

        mock_position_repo.get_by_pair.return_value = []
        portfolio = Portfolio(
            portfolio_id="portfolio-001",
            positions=[],
            balances={},
            base_currency="JPY",
        )
        mock_portfolio_repo.get_current.return_value = portfolio

        # 並行実行してもエラーなく完了することを確認
        await asyncio.gather(
            use_case.handle_order_filled(order1, trade1),
            use_case.handle_order_filled(order2, trade2),
        )

        # 両方の注文が処理されていることを確認
        assert mock_position_repo.save.await_count == 2


# ---------------------------------------------------------------------------
# テスト: recover_from_timeout (タスク 14.4 - ネットワークタイムアウトリカバリ)
# ---------------------------------------------------------------------------


class TestRecoverFromTimeout:
    """recover_from_timeoutメソッドのテスト."""

    @pytest.mark.asyncio
    async def test_recover_submitted_orders(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """タイムアウト後: SUBMITTEDステータスの注文を照会して同期する."""
        submitted_order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-001",
            now=now,
        )
        mock_order_repo.get_pending_orders.return_value = [submitted_order]
        mock_exchange_gateway.get_order_status.return_value = OrderStatus.FILLED

        result = await use_case.recover_from_timeout()

        # 取引所へステータス照会が行われていることを確認
        mock_exchange_gateway.get_order_status.assert_awaited_once_with("ex-001")

        # 注文が更新されていることを確認
        mock_order_repo.update.assert_awaited_once()

        # 同期された注文が返却されることを確認
        assert len(result) == 1
        assert result[0].status == OrderStatus.FILLED

    @pytest.mark.asyncio
    async def test_recover_pending_orders_without_exchange_id(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """exchange_order_idがない注文 (送信前にタイムアウト) はスキップする."""
        pending_order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            status=OrderStatus.PENDING,
            exchange_order_id=None,  # 取引所IDなし
            now=now,
        )
        mock_order_repo.get_pending_orders.return_value = [pending_order]

        result = await use_case.recover_from_timeout()

        # 取引所への照会が行われていないことを確認
        mock_exchange_gateway.get_order_status.assert_not_awaited()

        # 空のリストが返却されることを確認
        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_recover_handles_gateway_error(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """取引所照会エラー時: エラーをログ記録し処理を継続する."""
        submitted_order = make_order(
            order_id="order-001",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-001",
            now=now,
        )
        mock_order_repo.get_pending_orders.return_value = [submitted_order]
        mock_exchange_gateway.get_order_status.side_effect = Exception("接続タイムアウト")

        # エラーが発生しても例外を送出せずに完了することを確認
        result = await use_case.recover_from_timeout()

        # エラーのある注文は結果に含まれない
        assert len(result) == 0


# ---------------------------------------------------------------------------
# テスト: べき等性の追加ケース (タスク 14.1)
# ---------------------------------------------------------------------------


class TestIdempotency:
    """べき等性の詳細テスト."""

    @pytest.mark.asyncio
    async def test_place_order_idempotency_with_filled_order(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """既に約定済みの注文がある場合も重複して送信しない."""
        signal = make_signal(signal_id="signal-filled", currency_pair=currency_pair, now=now)
        filled_order = make_order(
            order_id="order-filled",
            currency_pair=currency_pair,
            signal_id="signal-filled",
            status=OrderStatus.FILLED,
            exchange_order_id="ex-filled",
            now=now,
        )
        mock_order_repo.get_orders_by_signal.return_value = [filled_order]

        result = await use_case.place_order(signal)

        # 取引所への送信が行われていないことを確認
        mock_exchange_gateway.place_order.assert_not_awaited()

        # 既存の約定済み注文が返却されることを確認
        assert result.order_id == "order-filled"
        assert result.status == OrderStatus.FILLED

    @pytest.mark.asyncio
    async def test_place_order_idempotency_with_failed_order_retries(
        self,
        use_case: ManageOrdersUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        currency_pair: CurrencyPair,
        now: datetime,
    ) -> None:
        """FAILED状態の注文がある場合は再試行する."""
        signal = make_signal(signal_id="signal-retry", currency_pair=currency_pair, now=now)
        failed_order = make_order(
            order_id="order-failed",
            currency_pair=currency_pair,
            signal_id="signal-retry",
            status=OrderStatus.FAILED,
            exchange_order_id=None,
            now=now,
        )
        submitted_order = make_order(
            order_id="order-new",
            currency_pair=currency_pair,
            status=OrderStatus.SUBMITTED,
            exchange_order_id="ex-new",
            now=now,
        )
        # FAILED状態の注文のみが存在する
        mock_order_repo.get_orders_by_signal.return_value = [failed_order]
        mock_exchange_gateway.place_order.return_value = submitted_order

        result = await use_case.place_order(signal)

        # 再試行されて新しい注文が送信されていることを確認
        mock_exchange_gateway.place_order.assert_awaited_once()
