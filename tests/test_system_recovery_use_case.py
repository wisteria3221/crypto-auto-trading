"""SystemRecoveryUseCase および GracefulShutdownUseCase のテスト (タスク 16.1, 16.2).

起動時のシステム状態検証・データ不整合検出・取引停止判定、
シャットダウン時の注文完了待機・全接続クローズをテストする。
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.order import Order
from src.domain.entities.portfolio import Balance, Portfolio, Position
from src.domain.events.domain_events import TradingHalted
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import (
    OrderRepository,
    PortfolioRepository,
    PositionRepository,
    RiskRuleRepository,
)
from src.use_cases.system_recovery import (
    ConnectionStatus,
    GracefulShutdownUseCase,
    RecoveryPhaseResult,
    RecoveryResult,
    RecoveryStatus,
    SystemRecoveryUseCase,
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
def mock_exchange_gateway() -> ExchangeGateway:
    """モックの取引所ゲートウェイ."""
    gateway = AsyncMock(spec=ExchangeGateway)
    gateway.is_connected.return_value = True
    return gateway


@pytest.fixture
def mock_order_repo() -> OrderRepository:
    """モックの注文リポジトリ."""
    repo = AsyncMock(spec=OrderRepository)
    repo.get_pending_orders.return_value = []
    return repo


@pytest.fixture
def mock_position_repo() -> PositionRepository:
    """モックのポジションリポジトリ."""
    repo = AsyncMock(spec=PositionRepository)
    repo.get_open_positions.return_value = []
    return repo


@pytest.fixture
def mock_portfolio_repo() -> PortfolioRepository:
    """モックのポートフォリオリポジトリ."""
    repo = AsyncMock(spec=PortfolioRepository)
    return repo


@pytest.fixture
def mock_risk_rule_repo() -> RiskRuleRepository:
    """モックのリスクルールリポジトリ."""
    repo = AsyncMock(spec=RiskRuleRepository)
    repo.get_active_rules.return_value = []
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
    return gateway


@pytest.fixture
def mock_db_connection() -> MagicMock:
    """モックのDB接続チェッカー."""
    conn = AsyncMock()
    conn.is_healthy.return_value = True
    return conn


@pytest.fixture
def mock_redis_connection() -> MagicMock:
    """モックのRedis接続チェッカー."""
    conn = AsyncMock()
    conn.is_healthy.return_value = True
    return conn


def make_order(
    order_id: str,
    exchange_order_id: Optional[str],
    currency_pair: CurrencyPair,
    status: OrderStatus = OrderStatus.PENDING,
) -> Order:
    """テスト用注文を生成する."""
    now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
    return Order(
        order_id=order_id,
        exchange_order_id=exchange_order_id,
        currency_pair=currency_pair,
        order_type=OrderType.MARKET,
        side=OrderSide.BUY,
        quantity=Decimal("0.001"),
        price=None,
        stop_price=None,
        status=status,
        filled_quantity=Decimal("0"),
        average_fill_price=None,
        signal_id="sig-001",
        exchange_id="coincheck",
        created_at=now,
        updated_at=now,
        error_message=None,
        cancel_condition=None,
    )


def make_position(
    position_id: str,
    currency_pair: CurrencyPair,
    quantity: Decimal = Decimal("0.001"),
    entry_price: Decimal = Decimal("5000000"),
) -> Position:
    """テスト用ポジションを生成する."""
    now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
    return Position(
        position_id=position_id,
        currency_pair=currency_pair,
        exchange_id="coincheck",
        side="LONG",
        quantity=quantity,
        entry_price=entry_price,
        current_price=entry_price,
        unrealized_pnl=Decimal("0"),
        stop_loss_price=None,
        opened_at=now,
    )


def make_portfolio(exchange_id: str = "coincheck") -> Portfolio:
    """テスト用ポートフォリオを生成する."""
    now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
    return Portfolio(
        portfolio_id="port-001",
        balances={
            "JPY": Balance(
                exchange_id=exchange_id,
                currency="JPY",
                free=Decimal("1000000"),
                used=Decimal("0"),
                total=Decimal("1000000"),
                updated_at=now,
            )
        },
        positions=[],
        base_currency="JPY",
        initial_capital=Decimal("1000000"),
    )


@pytest.fixture
def recovery_use_case(
    mock_exchange_gateway: ExchangeGateway,
    mock_order_repo: OrderRepository,
    mock_position_repo: PositionRepository,
    mock_portfolio_repo: PortfolioRepository,
    mock_risk_rule_repo: RiskRuleRepository,
    mock_event_publisher: EventPublisher,
    mock_notification_gateway: NotificationGateway,
    mock_db_connection: MagicMock,
    mock_redis_connection: MagicMock,
) -> SystemRecoveryUseCase:
    """SystemRecoveryUseCase インスタンス."""
    return SystemRecoveryUseCase(
        exchange_gateway=mock_exchange_gateway,
        order_repository=mock_order_repo,
        position_repository=mock_position_repo,
        portfolio_repository=mock_portfolio_repo,
        risk_rule_repository=mock_risk_rule_repo,
        event_publisher=mock_event_publisher,
        notification_gateway=mock_notification_gateway,
        db_connection=mock_db_connection,
        redis_connection=mock_redis_connection,
        position_discrepancy_threshold=Decimal("0.05"),
    )


@pytest.fixture
def shutdown_use_case(
    mock_exchange_gateway: ExchangeGateway,
    mock_order_repo: OrderRepository,
    mock_event_publisher: EventPublisher,
    mock_notification_gateway: NotificationGateway,
) -> GracefulShutdownUseCase:
    """GracefulShutdownUseCase インスタンス."""
    return GracefulShutdownUseCase(
        exchange_gateway=mock_exchange_gateway,
        order_repository=mock_order_repo,
        event_publisher=mock_event_publisher,
        notification_gateway=mock_notification_gateway,
        shutdown_timeout_seconds=5,
    )


# ===========================================================================
# タスク 16.1: SystemRecoveryUseCase のテスト
# ===========================================================================


class TestSystemRecoveryUseCaseConnectionCheck:
    """Phase 1: 接続確認フェーズのテスト."""

    @pytest.mark.asyncio
    async def test_execute_returns_recovery_result(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_portfolio_repo: PortfolioRepository,
        currency_pair: CurrencyPair,
    ) -> None:
        """execute() が RecoveryResult を返すことを確認する."""
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio
        mock_portfolio_repo.save.return_value = None

        result = await recovery_use_case.execute()

        assert isinstance(result, RecoveryResult)

    @pytest.mark.asyncio
    async def test_phase1_db_connection_ok(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_db_connection: MagicMock,
        mock_portfolio_repo: PortfolioRepository,
    ) -> None:
        """DB接続が正常な場合、Phase 1が成功する."""
        mock_db_connection.is_healthy.return_value = True
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        result = await recovery_use_case.execute()

        assert result.connection_status.db_ok is True

    @pytest.mark.asyncio
    async def test_phase1_redis_connection_ok(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_redis_connection: MagicMock,
        mock_portfolio_repo: PortfolioRepository,
    ) -> None:
        """Redis接続が正常な場合、Phase 1が成功する."""
        mock_redis_connection.is_healthy.return_value = True
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        result = await recovery_use_case.execute()

        assert result.connection_status.redis_ok is True

    @pytest.mark.asyncio
    async def test_phase1_exchange_connection_ok(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_exchange_gateway: ExchangeGateway,
        mock_portfolio_repo: PortfolioRepository,
    ) -> None:
        """取引所API接続が正常な場合、Phase 1が成功する."""
        mock_exchange_gateway.is_connected.return_value = True
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        result = await recovery_use_case.execute()

        assert result.connection_status.exchange_ok is True

    @pytest.mark.asyncio
    async def test_phase1_db_connection_failure_sets_critical_status(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_db_connection: MagicMock,
        mock_portfolio_repo: PortfolioRepository,
    ) -> None:
        """DB接続失敗時に RecoveryStatus.CRITICAL になる."""
        mock_db_connection.is_healthy.return_value = False

        result = await recovery_use_case.execute()

        assert result.status == RecoveryStatus.CRITICAL
        assert result.connection_status.db_ok is False

    @pytest.mark.asyncio
    async def test_phase1_redis_connection_failure_sets_warning_status(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_redis_connection: MagicMock,
        mock_portfolio_repo: PortfolioRepository,
    ) -> None:
        """Redis接続失敗時に RecoveryStatus.WARNING 以上になる."""
        mock_db_connection = MagicMock()
        mock_db_connection.is_healthy.return_value = True
        mock_redis_connection.is_healthy.return_value = False

        # Redis失敗でもDBが正常なら続行を試みるが警告を出す
        mock_portfolio_repo.get_current.side_effect = Exception("Redis unavailable")

        result = await recovery_use_case.execute()

        assert result.status in (RecoveryStatus.WARNING, RecoveryStatus.CRITICAL)
        assert result.connection_status.redis_ok is False


class TestSystemRecoveryUseCasePositionSync:
    """Phase 2: ポジション同期フェーズのテスト."""

    @pytest.mark.asyncio
    async def test_phase2_no_discrepancy_when_positions_match(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_position_repo: PositionRepository,
        mock_portfolio_repo: PortfolioRepository,
        mock_exchange_gateway: ExchangeGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """取引所とDBのポジションが一致する場合、差分なしとなる."""
        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
        position = make_position("pos-001", currency_pair)
        mock_position_repo.get_open_positions.return_value = [position]

        # 取引所側の残高も同量
        exchange_balance = Balance(
            exchange_id="coincheck",
            currency="BTC",
            free=Decimal("0.001"),
            used=Decimal("0"),
            total=Decimal("0.001"),
            updated_at=now,
        )
        jpy_balance = Balance(
            exchange_id="coincheck",
            currency="JPY",
            free=Decimal("1000000"),
            used=Decimal("0"),
            total=Decimal("1000000"),
            updated_at=now,
        )
        mock_exchange_gateway.fetch_balances.return_value = {
            "BTC": exchange_balance,
            "JPY": jpy_balance,
        }
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio

        result = await recovery_use_case.execute()

        assert result.position_sync_result.discrepancies == []

    @pytest.mark.asyncio
    async def test_phase2_detects_position_discrepancy(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_position_repo: PositionRepository,
        mock_portfolio_repo: PortfolioRepository,
        mock_exchange_gateway: ExchangeGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """取引所とDBのポジションに差分がある場合に検出される."""
        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
        # DB上のポジション: 0.001 BTC
        position = make_position("pos-001", currency_pair, quantity=Decimal("0.001"))
        mock_position_repo.get_open_positions.return_value = [position]

        # 取引所側: 0.002 BTC (差分あり)
        exchange_balance = Balance(
            exchange_id="coincheck",
            currency="BTC",
            free=Decimal("0.002"),
            used=Decimal("0"),
            total=Decimal("0.002"),
            updated_at=now,
        )
        jpy_balance = Balance(
            exchange_id="coincheck",
            currency="JPY",
            free=Decimal("1000000"),
            used=Decimal("0"),
            total=Decimal("1000000"),
            updated_at=now,
        )
        mock_exchange_gateway.fetch_balances.return_value = {
            "BTC": exchange_balance,
            "JPY": jpy_balance,
        }
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio

        result = await recovery_use_case.execute()

        assert len(result.position_sync_result.discrepancies) > 0

    @pytest.mark.asyncio
    async def test_phase2_large_discrepancy_halts_trading(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_position_repo: PositionRepository,
        mock_portfolio_repo: PortfolioRepository,
        mock_exchange_gateway: ExchangeGateway,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """大きな差分（5%超）の場合、取引を停止しアラートを発報する."""
        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
        # DB上のポジション: 1.0 BTC
        position = make_position("pos-001", currency_pair, quantity=Decimal("1.0"))
        mock_position_repo.get_open_positions.return_value = [position]

        # 取引所側: 0.5 BTC (50%差分 > 5%閾値)
        exchange_balance = Balance(
            exchange_id="coincheck",
            currency="BTC",
            free=Decimal("0.5"),
            used=Decimal("0"),
            total=Decimal("0.5"),
            updated_at=now,
        )
        jpy_balance = Balance(
            exchange_id="coincheck",
            currency="JPY",
            free=Decimal("1000000"),
            used=Decimal("0"),
            total=Decimal("1000000"),
            updated_at=now,
        )
        mock_exchange_gateway.fetch_balances.return_value = {
            "BTC": exchange_balance,
            "JPY": jpy_balance,
        }
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio

        result = await recovery_use_case.execute()

        # 取引停止フラグが立っている
        assert result.trading_halted is True
        # TradingHalted イベントが発行されている
        published_events = [
            call_args[0][0]
            for call_args in mock_event_publisher.publish.call_args_list
        ]
        assert any(isinstance(e, TradingHalted) for e in published_events)

    @pytest.mark.asyncio
    async def test_phase2_updates_db_with_exchange_values(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_position_repo: PositionRepository,
        mock_portfolio_repo: PortfolioRepository,
        mock_exchange_gateway: ExchangeGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """差分がある場合、取引所側の値でDBを更新する."""
        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
        position = make_position("pos-001", currency_pair, quantity=Decimal("0.001"))
        mock_position_repo.get_open_positions.return_value = [position]

        exchange_balance = Balance(
            exchange_id="coincheck",
            currency="BTC",
            free=Decimal("0.002"),
            used=Decimal("0"),
            total=Decimal("0.002"),
            updated_at=now,
        )
        jpy_balance = Balance(
            exchange_id="coincheck",
            currency="JPY",
            free=Decimal("1000000"),
            used=Decimal("0"),
            total=Decimal("1000000"),
            updated_at=now,
        )
        mock_exchange_gateway.fetch_balances.return_value = {
            "BTC": exchange_balance,
            "JPY": jpy_balance,
        }
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio

        await recovery_use_case.execute()

        # ポジションが更新されていることを確認する
        mock_position_repo.update.assert_called_once()


class TestSystemRecoveryUseCaseOrderStatusRecovery:
    """Phase 3: 注文ステータス復旧フェーズのテスト."""

    @pytest.mark.asyncio
    async def test_phase3_pending_order_synced_to_filled(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
        mock_portfolio_repo: PortfolioRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
    ) -> None:
        """pending 注文が取引所で約定済みの場合、filled に更新される."""
        order = make_order("ord-001", "ex-001", currency_pair, OrderStatus.PENDING)
        mock_order_repo.get_pending_orders.return_value = [order]
        # 取引所では約定済み
        mock_exchange_gateway.get_order_status.return_value = OrderStatus.FILLED
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio

        result = await recovery_use_case.execute()

        assert result.order_recovery_result.recovered_count > 0
        mock_order_repo.update.assert_called()
        updated_order = mock_order_repo.update.call_args[0][0]
        assert updated_order.status == OrderStatus.FILLED

    @pytest.mark.asyncio
    async def test_phase3_pending_order_synced_to_cancelled(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
        mock_portfolio_repo: PortfolioRepository,
        currency_pair: CurrencyPair,
    ) -> None:
        """pending 注文が取引所でキャンセル済みの場合、cancelled に更新される."""
        order = make_order("ord-001", "ex-001", currency_pair, OrderStatus.PENDING)
        mock_order_repo.get_pending_orders.return_value = [order]
        mock_exchange_gateway.get_order_status.return_value = OrderStatus.CANCELLED
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio

        await recovery_use_case.execute()

        mock_order_repo.update.assert_called()
        updated_order = mock_order_repo.update.call_args[0][0]
        assert updated_order.status == OrderStatus.CANCELLED

    @pytest.mark.asyncio
    async def test_phase3_order_without_exchange_id_skipped(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
        mock_portfolio_repo: PortfolioRepository,
        currency_pair: CurrencyPair,
    ) -> None:
        """exchange_order_id がない pending 注文はスキップされる."""
        order = make_order("ord-001", None, currency_pair, OrderStatus.PENDING)
        mock_order_repo.get_pending_orders.return_value = [order]
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio

        await recovery_use_case.execute()

        # 取引所ステータス照会が呼ばれていない
        mock_exchange_gateway.get_order_status.assert_not_called()

    @pytest.mark.asyncio
    async def test_phase3_order_not_found_in_exchange_marked_as_lost(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
        mock_portfolio_repo: PortfolioRepository,
        mock_event_publisher: EventPublisher,
        currency_pair: CurrencyPair,
    ) -> None:
        """取引所に存在しない注文は 'lost' として記録され、アラートが発報される."""
        order = make_order("ord-001", "ex-001", currency_pair, OrderStatus.PENDING)
        mock_order_repo.get_pending_orders.return_value = [order]
        # 取引所側で注文が見つからない
        from src.domain.exceptions.domain_exceptions import OrderExecutionError
        mock_exchange_gateway.get_order_status.side_effect = OrderExecutionError(
            "Order not found"
        )
        portfolio = make_portfolio()
        mock_portfolio_repo.get_current.return_value = portfolio

        result = await recovery_use_case.execute()

        assert result.order_recovery_result.lost_count > 0

    @pytest.mark.asyncio
    async def test_phase3_no_pending_orders_returns_empty_result(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_order_repo: OrderRepository,
        mock_portfolio_repo: PortfolioRepository,
    ) -> None:
        """pending 注文が存在しない場合、空の復旧結果が返る."""
        mock_order_repo.get_pending_orders.return_value = []
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        result = await recovery_use_case.execute()

        assert result.order_recovery_result.recovered_count == 0
        assert result.order_recovery_result.lost_count == 0


class TestSystemRecoveryUseCaseRiskReassessment:
    """Phase 4: リスク状態再評価フェーズのテスト."""

    @pytest.mark.asyncio
    async def test_phase4_risk_violation_halts_trading(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_order_repo: OrderRepository,
        mock_portfolio_repo: PortfolioRepository,
        mock_event_publisher: EventPublisher,
    ) -> None:
        """リスクルール違反がある場合、取引を停止状態で起動する."""
        from src.domain.entities.risk import RiskRule, RiskEvaluationResult
        from src.domain.value_objects.risk_types import RiskRuleType, RiskScope

        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
        # 日次損失上限ルールを設定 (上限: 10000 JPY)
        rule = RiskRule(
            rule_id="rule-001",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL,
            currency_pair=None,
            exchange_id=None,
            threshold=Decimal("10000"),
            is_active=True,
        )
        mock_risk_rule_repo.get_active_rules.return_value = [rule]

        # 当日の約定済み注文から計算される損失が上限超過を模擬する
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        # daily_pnl_override を渡してリスク違反を発生させる
        result = await recovery_use_case.execute(
            daily_pnl_override=Decimal("-15000")  # 損失額が上限超過
        )

        assert result.trading_halted is True

    @pytest.mark.asyncio
    async def test_phase4_no_risk_violation_allows_trading(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_risk_rule_repo: RiskRuleRepository,
        mock_portfolio_repo: PortfolioRepository,
    ) -> None:
        """リスクルール違反がない場合、取引が許可される."""
        mock_risk_rule_repo.get_active_rules.return_value = []
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        result = await recovery_use_case.execute()

        assert result.trading_halted is False


class TestSystemRecoveryUseCaseOverallStatus:
    """Phase 5: 最終ステータス判定のテスト."""

    @pytest.mark.asyncio
    async def test_all_phases_ok_returns_ok_status(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_portfolio_repo: PortfolioRepository,
    ) -> None:
        """全フェーズ正常の場合、RecoveryStatus.OK が返る."""
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        result = await recovery_use_case.execute()

        assert result.status == RecoveryStatus.OK
        assert result.trading_halted is False

    @pytest.mark.asyncio
    async def test_critical_phase_failure_returns_critical_status(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_db_connection: MagicMock,
    ) -> None:
        """DB接続失敗などの重大異常時は RecoveryStatus.CRITICAL が返る."""
        mock_db_connection.is_healthy.return_value = False

        result = await recovery_use_case.execute()

        assert result.status == RecoveryStatus.CRITICAL
        assert result.trading_halted is True

    @pytest.mark.asyncio
    async def test_warning_phase_failure_returns_warning_status(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_portfolio_repo: PortfolioRepository,
        mock_position_repo: PositionRepository,
        mock_exchange_gateway: ExchangeGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """小さな差分など警告レベルの異常時は RecoveryStatus.WARNING が返る."""
        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
        # DB上のポジション: 1.0 BTC
        position = make_position("pos-001", currency_pair, quantity=Decimal("1.0"))
        mock_position_repo.get_open_positions.return_value = [position]

        # 取引所側: 1.02 BTC (2%差分、閾値5%以下なので警告)
        exchange_balance = Balance(
            exchange_id="coincheck",
            currency="BTC",
            free=Decimal("1.02"),
            used=Decimal("0"),
            total=Decimal("1.02"),
            updated_at=now,
        )
        jpy_balance = Balance(
            exchange_id="coincheck",
            currency="JPY",
            free=Decimal("1000000"),
            used=Decimal("0"),
            total=Decimal("1000000"),
            updated_at=now,
        )
        mock_exchange_gateway.fetch_balances.return_value = {
            "BTC": exchange_balance,
            "JPY": jpy_balance,
        }
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        result = await recovery_use_case.execute()

        assert result.status == RecoveryStatus.WARNING
        assert result.trading_halted is False  # 警告レベルなら取引継続

    @pytest.mark.asyncio
    async def test_recovery_sends_notification_on_warning(
        self,
        recovery_use_case: SystemRecoveryUseCase,
        mock_portfolio_repo: PortfolioRepository,
        mock_position_repo: PositionRepository,
        mock_exchange_gateway: ExchangeGateway,
        mock_notification_gateway: NotificationGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """警告時に通知が送信される."""
        now = datetime(2026, 2, 21, 12, 0, 0, tzinfo=timezone.utc)
        position = make_position("pos-001", currency_pair, quantity=Decimal("1.0"))
        mock_position_repo.get_open_positions.return_value = [position]

        exchange_balance = Balance(
            exchange_id="coincheck",
            currency="BTC",
            free=Decimal("1.02"),
            used=Decimal("0"),
            total=Decimal("1.02"),
            updated_at=now,
        )
        jpy_balance = Balance(
            exchange_id="coincheck",
            currency="JPY",
            free=Decimal("1000000"),
            used=Decimal("0"),
            total=Decimal("1000000"),
            updated_at=now,
        )
        mock_exchange_gateway.fetch_balances.return_value = {
            "BTC": exchange_balance,
            "JPY": jpy_balance,
        }
        mock_portfolio_repo.get_current.return_value = make_portfolio()

        await recovery_use_case.execute()

        mock_notification_gateway.send.assert_called()


# ===========================================================================
# タスク 16.2: GracefulShutdownUseCase のテスト
# ===========================================================================


class TestGracefulShutdownUseCaseOrderCompletion:
    """シャットダウン時の注文完了待機フェーズのテスト."""

    @pytest.mark.asyncio
    async def test_execute_returns_true_when_no_pending_orders(
        self,
        shutdown_use_case: GracefulShutdownUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
    ) -> None:
        """pending 注文がない場合、即座に True を返す."""
        mock_order_repo.get_pending_orders.return_value = []

        result = await shutdown_use_case.execute()

        assert result is True

    @pytest.mark.asyncio
    async def test_execute_stops_new_signal_processing(
        self,
        shutdown_use_case: GracefulShutdownUseCase,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
    ) -> None:
        """シャットダウン開始時に新規シグナル処理停止イベントを発行する."""
        mock_order_repo.get_pending_orders.return_value = []

        await shutdown_use_case.execute()

        published_events = [
            call_args[0][0]
            for call_args in mock_event_publisher.publish.call_args_list
        ]
        # TradingHalted イベントが発行されている
        assert any(isinstance(e, TradingHalted) for e in published_events)

    @pytest.mark.asyncio
    async def test_execute_waits_for_pending_orders_to_complete(
        self,
        shutdown_use_case: GracefulShutdownUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """pending 注文が存在する場合、完了を待機してから終了する."""
        order = make_order("ord-001", "ex-001", currency_pair, OrderStatus.PENDING)

        # 最初の呼び出しは pending、2回目は filled
        mock_order_repo.get_pending_orders.side_effect = [
            [order],  # 1回目: pending あり
            [],       # 2回目: 全て完了
        ]
        mock_exchange_gateway.get_order_status.return_value = OrderStatus.FILLED

        result = await shutdown_use_case.execute()

        assert result is True

    @pytest.mark.asyncio
    async def test_execute_timeout_returns_false(
        self,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """タイムアウト時間内に注文が完了しない場合、False を返す."""
        # タイムアウトを1秒に設定
        shutdown_use_case = GracefulShutdownUseCase(
            exchange_gateway=mock_exchange_gateway,
            order_repository=mock_order_repo,
            event_publisher=mock_event_publisher,
            notification_gateway=mock_notification_gateway,
            shutdown_timeout_seconds=1,
        )
        order = make_order("ord-001", "ex-001", currency_pair, OrderStatus.PENDING)

        # 常に pending を返し続ける
        mock_order_repo.get_pending_orders.return_value = [order]
        mock_exchange_gateway.get_order_status.return_value = OrderStatus.PENDING

        result = await shutdown_use_case.execute()

        assert result is False


class TestGracefulShutdownUseCaseConnectionClose:
    """シャットダウン時の接続クローズフェーズのテスト."""

    @pytest.mark.asyncio
    async def test_execute_closes_exchange_connections(
        self,
        shutdown_use_case: GracefulShutdownUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
    ) -> None:
        """シャットダウン時に取引所接続がクローズされる."""
        mock_order_repo.get_pending_orders.return_value = []
        mock_exchange_gateway.is_connected.return_value = True

        await shutdown_use_case.execute()

        mock_exchange_gateway.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_logs_shutdown_completion(
        self,
        shutdown_use_case: GracefulShutdownUseCase,
        mock_order_repo: OrderRepository,
        mock_notification_gateway: NotificationGateway,
    ) -> None:
        """シャットダウン完了時に通知が送信される."""
        mock_order_repo.get_pending_orders.return_value = []

        await shutdown_use_case.execute()

        mock_notification_gateway.send.assert_called()

    @pytest.mark.asyncio
    async def test_execute_disconnects_even_on_order_timeout(
        self,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
        currency_pair: CurrencyPair,
    ) -> None:
        """注文タイムアウトが発生しても、取引所接続はクローズされる."""
        shutdown_use_case = GracefulShutdownUseCase(
            exchange_gateway=mock_exchange_gateway,
            order_repository=mock_order_repo,
            event_publisher=mock_event_publisher,
            notification_gateway=mock_notification_gateway,
            shutdown_timeout_seconds=1,
        )
        order = make_order("ord-001", "ex-001", currency_pair, OrderStatus.PENDING)
        mock_order_repo.get_pending_orders.return_value = [order]
        mock_exchange_gateway.get_order_status.return_value = OrderStatus.PENDING
        mock_exchange_gateway.is_connected.return_value = True

        await shutdown_use_case.execute()

        # タイムアウトしても disconnect が呼ばれる
        mock_exchange_gateway.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_with_exchange_id_disconnects_specific_exchange(
        self,
        shutdown_use_case: GracefulShutdownUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
    ) -> None:
        """exchange_id を指定した場合、その取引所のみ切断される."""
        mock_order_repo.get_pending_orders.return_value = []
        mock_exchange_gateway.is_connected.return_value = True

        await shutdown_use_case.execute(exchange_ids=["coincheck"])

        mock_exchange_gateway.disconnect.assert_called_once_with("coincheck")


class TestGracefulShutdownUseCaseEdgeCases:
    """GracefulShutdownUseCase のエッジケーステスト."""

    @pytest.mark.asyncio
    async def test_execute_handles_disconnect_error_gracefully(
        self,
        shutdown_use_case: GracefulShutdownUseCase,
        mock_order_repo: OrderRepository,
        mock_exchange_gateway: ExchangeGateway,
    ) -> None:
        """取引所切断時にエラーが発生しても処理を継続する."""
        mock_order_repo.get_pending_orders.return_value = []
        mock_exchange_gateway.disconnect.side_effect = Exception("Disconnect failed")

        # 例外が伝播しないことを確認する
        result = await shutdown_use_case.execute()

        # 切断エラーがあっても完了フラグは True
        assert result is True

    @pytest.mark.asyncio
    async def test_shutdown_use_case_init_with_default_timeout(
        self,
        mock_exchange_gateway: ExchangeGateway,
        mock_order_repo: OrderRepository,
        mock_event_publisher: EventPublisher,
        mock_notification_gateway: NotificationGateway,
    ) -> None:
        """デフォルトタイムアウト (30秒) で初期化できる."""
        use_case = GracefulShutdownUseCase(
            exchange_gateway=mock_exchange_gateway,
            order_repository=mock_order_repo,
            event_publisher=mock_event_publisher,
            notification_gateway=mock_notification_gateway,
        )
        assert use_case._shutdown_timeout == 30


# ===========================================================================
# データクラスのテスト
# ===========================================================================


class TestRecoveryDataClasses:
    """RecoveryResult, ConnectionStatus などのデータクラスのテスト."""

    def test_connection_status_all_ok(self) -> None:
        """全接続が正常な ConnectionStatus を生成できる."""
        status = ConnectionStatus(db_ok=True, redis_ok=True, exchange_ok=True)
        assert status.is_fully_connected() is True

    def test_connection_status_partial_failure(self) -> None:
        """一部接続が失敗した ConnectionStatus を生成できる."""
        status = ConnectionStatus(db_ok=True, redis_ok=False, exchange_ok=True)
        assert status.is_fully_connected() is False

    def test_recovery_result_default_values(self) -> None:
        """RecoveryResult のデフォルト値が適切に設定される."""
        from src.use_cases.system_recovery import OrderRecoveryResult, PositionSyncResult

        result = RecoveryResult(
            status=RecoveryStatus.OK,
            connection_status=ConnectionStatus(
                db_ok=True, redis_ok=True, exchange_ok=True
            ),
            position_sync_result=PositionSyncResult(discrepancies=[]),
            order_recovery_result=OrderRecoveryResult(
                recovered_count=0, lost_count=0
            ),
            trading_halted=False,
        )

        assert result.status == RecoveryStatus.OK
        assert result.trading_halted is False

    def test_recovery_status_enum_values(self) -> None:
        """RecoveryStatus の列挙値を確認する."""
        assert RecoveryStatus.OK.value == "ok"
        assert RecoveryStatus.WARNING.value == "warning"
        assert RecoveryStatus.CRITICAL.value == "critical"
