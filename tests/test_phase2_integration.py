"""Phase 2 統合テスト (タスク 23.4).

バックテスト、ポートフォリオ、通知、監視機能を組み合わせて
Phase 2 全体が正しく連携して動作することを確認する。

対象ユースケース:
- RunBacktestUseCase (要件: 3)
- ManagePortfolioUseCase (要件: 6)
- SendNotificationUseCase (要件: 7)
- MonitorSystemUseCase (要件: 8)

各テストは独立したモックを使用し、外部依存 (DB / Redis / 取引所 API) を
排除した状態で連携ロジックを検証する。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.entities.backtest import (
    BacktestConfig,
    BacktestResult,
    BacktestTrade,
    EquityPoint,
)
from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.notification import (
    ChannelType,
    NotificationChannel,
    NotificationConfig,
    NotificationEventType,
    NotificationRule,
)
from src.domain.entities.portfolio import (
    Balance,
    Portfolio,
    Position,
    SnapshotPeriod,
)
from src.domain.entities.strategy import (
    Signal,
    SignalType,
    StrategyParameter,
    TradingStrategy,
)
from src.domain.value_objects.order_types import OrderSide
from src.domain.value_objects.risk_types import Severity
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import (
    BacktestResultRepository,
    ConfigRepository,
    MarketDataRepository,
    NotificationRepository,
    OrderRepository,
    PortfolioRepository,
    PositionRepository,
)
from src.use_cases.interfaces.strategy_registry import StrategyRegistry
from src.use_cases.monitor_system import BackupResult, MonitorSystemUseCase
from src.use_cases.run_backtest import RunBacktestUseCase
from src.use_cases.send_notification import SendNotificationUseCase


# ---------------------------------------------------------------------------
# 共通フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 2, 22, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def currency_pair() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def slack_channel() -> NotificationChannel:
    return NotificationChannel(
        channel_type=ChannelType.SLACK,
        endpoint="https://hooks.slack.com/services/test",
        is_active=True,
    )


@pytest.fixture
def notification_config(slack_channel) -> NotificationConfig:
    return NotificationConfig(
        channels=[slack_channel],
        rules=[
            NotificationRule(
                event_type=NotificationEventType.TRADE_EXECUTED,
                channels=[ChannelType.SLACK],
                is_active=True,
            ),
            NotificationRule(
                event_type=NotificationEventType.SYSTEM_ERROR,
                channels=[ChannelType.SLACK],
                is_active=True,
            ),
            NotificationRule(
                event_type=NotificationEventType.RISK_HALT,
                channels=[ChannelType.SLACK],
                is_active=True,
            ),
            NotificationRule(
                event_type=NotificationEventType.PNL_THRESHOLD,
                channels=[ChannelType.SLACK],
                is_active=True,
            ),
            NotificationRule(
                event_type=NotificationEventType.CONNECTION_LOST,
                channels=[ChannelType.SLACK],
                is_active=True,
            ),
        ],
    )


@pytest.fixture
def mock_notification_gateway() -> AsyncMock:
    gw = AsyncMock(spec=NotificationGateway)
    gw.send.return_value = True
    return gw


@pytest.fixture
def mock_notification_repo() -> AsyncMock:
    return AsyncMock(spec=NotificationRepository)


@pytest.fixture
def mock_config_repo(notification_config) -> AsyncMock:
    from src.domain.entities.config import TradingConfig
    config = MagicMock(spec=TradingConfig)
    config.notification_settings = notification_config
    repo = AsyncMock(spec=ConfigRepository)
    repo.get_trading_config.return_value = config
    return repo


@pytest.fixture
def send_notification_use_case(
    mock_notification_gateway,
    mock_notification_repo,
    mock_config_repo,
) -> SendNotificationUseCase:
    return SendNotificationUseCase(
        notification_gateway=mock_notification_gateway,
        notification_repository=mock_notification_repo,
        config_repository=mock_config_repo,
    )


@pytest.fixture
def mock_event_publisher() -> AsyncMock:
    return AsyncMock(spec=EventPublisher)


@pytest.fixture
def simple_strategy(currency_pair, now) -> TradingStrategy:
    """テスト用シンプル戦略 (常にシグナルなし)."""
    return TradingStrategy(
        strategy_id="strategy-001",
        name="TestStrategy",
        description="テスト用",
        parameters={
            "short_period": StrategyParameter(
                name="short_period", value=5,
                description="short", min_value=2.0, max_value=200.0,
            ),
            "long_period": StrategyParameter(
                name="long_period", value=20,
                description="long", min_value=5.0, max_value=500.0,
            ),
        },
        target_pairs=[currency_pair],
        target_timeframes=[Timeframe.H1],
        is_active=True,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def backtest_config(currency_pair, simple_strategy, now) -> BacktestConfig:
    return BacktestConfig(
        config_id="cfg-001",
        strategy=simple_strategy,
        currency_pairs=[currency_pair],
        start_date=now - timedelta(days=30),
        end_date=now,
        initial_capital=Decimal("1000000"),
        fee_rate=Decimal("0.001"),
        slippage_rate=Decimal("0.0005"),
    )


def make_ohlcv(currency_pair: CurrencyPair, ts: datetime, price: Decimal) -> OHLCV:
    return OHLCV(
        currency_pair=currency_pair,
        timeframe=Timeframe.H1,
        open=price,
        high=price * Decimal("1.01"),
        low=price * Decimal("0.99"),
        close=price,
        volume=Decimal("10"),
        timestamp=ts,
        is_closed=True,
    )


def make_portfolio(portfolio_id: str = "port-001") -> Portfolio:
    return Portfolio(
        portfolio_id=portfolio_id,
        positions=[],
        balances={},
        base_currency="JPY",
        initial_capital=Decimal("1000000"),
    )


# ---------------------------------------------------------------------------
# RunBacktestUseCase 統合テスト
# ---------------------------------------------------------------------------


class TestRunBacktestIntegration:
    """RunBacktestUseCase の統合テスト (要件: 3)."""

    @pytest.fixture
    def mock_market_repo(self, currency_pair, now) -> AsyncMock:
        repo = AsyncMock(spec=MarketDataRepository)
        # 30 日分の OHLCV データを返す
        data = [
            make_ohlcv(
                currency_pair,
                now - timedelta(days=30 - i),
                Decimal("5000000") + Decimal(str(i * 1000)),
            )
            for i in range(30)
        ]
        repo.get_ohlcv.return_value = data
        return repo

    @pytest.fixture
    def mock_strategy_registry(self, simple_strategy) -> AsyncMock:
        registry = AsyncMock(spec=StrategyRegistry)
        registry.get.return_value = simple_strategy
        return registry

    @pytest.fixture
    def mock_indicator_calculator(self) -> AsyncMock:
        calc = AsyncMock(spec=IndicatorCalculator)
        calc.calculate.return_value = {}
        return calc

    @pytest.fixture
    def mock_backtest_result_repo(self) -> AsyncMock:
        return AsyncMock(spec=BacktestResultRepository)

    @pytest.fixture
    def backtest_use_case(
        self,
        mock_market_repo,
        mock_indicator_calculator,
        mock_strategy_registry,
        mock_backtest_result_repo,
    ) -> RunBacktestUseCase:
        return RunBacktestUseCase(
            market_data_repository=mock_market_repo,
            indicator_calculator=mock_indicator_calculator,
            strategy_registry=mock_strategy_registry,
            backtest_result_repository=mock_backtest_result_repo,
        )

    @pytest.mark.asyncio
    async def test_backtest_runs_and_returns_result(
        self, backtest_use_case, backtest_config
    ):
        """バックテストが実行されて BacktestResult を返す."""
        result = await backtest_use_case.run(backtest_config)
        assert isinstance(result, BacktestResult)

    @pytest.mark.asyncio
    async def test_backtest_result_is_saved(
        self, backtest_use_case, backtest_config, mock_backtest_result_repo
    ):
        """バックテスト結果がリポジトリに保存される."""
        await backtest_use_case.run(backtest_config)
        mock_backtest_result_repo.save.assert_called_once()

    @pytest.mark.asyncio
    async def test_backtest_result_has_required_fields(
        self, backtest_use_case, backtest_config
    ):
        """バックテスト結果に必要なフィールドが揃っている."""
        result = await backtest_use_case.run(backtest_config)
        assert result.result_id is not None
        assert result.config_id == backtest_config.config_id
        assert isinstance(result.total_pnl, Decimal)
        assert isinstance(result.win_rate, float)
        assert isinstance(result.max_drawdown, Decimal)
        assert isinstance(result.total_trades, int)

    @pytest.mark.asyncio
    async def test_backtest_fetches_ohlcv_data(
        self, backtest_use_case, backtest_config, mock_market_repo
    ):
        """バックテストが MarketDataRepository から OHLCV データを取得する."""
        await backtest_use_case.run(backtest_config)
        mock_market_repo.get_ohlcv.assert_called()

    @pytest.mark.asyncio
    async def test_backtest_result_report_generation(
        self, backtest_use_case, backtest_config
    ):
        """BacktestResult からレポートを生成できる."""
        result = await backtest_use_case.run(backtest_config)
        report = result.generate_report()
        assert report.result_id == result.result_id
        assert report.total_pnl == result.total_pnl
        assert report.win_rate == result.win_rate

    @pytest.mark.asyncio
    async def test_backtest_parameter_optimization(
        self, backtest_use_case, backtest_config
    ):
        """パラメータ最適化モードで複数の結果が返される."""
        backtest_config.parameter_sets = [
            {"short_period": 5, "long_period": 20},
            {"short_period": 10, "long_period": 30},
        ]
        results = await backtest_use_case.run_parameter_optimization(backtest_config)
        assert isinstance(results, list)
        assert len(results) == 2
        for result in results:
            assert isinstance(result, BacktestResult)


# ---------------------------------------------------------------------------
# ManagePortfolioUseCase 統合テスト
# ---------------------------------------------------------------------------


class TestManagePortfolioIntegration:
    """ManagePortfolioUseCase の統合テスト (要件: 6)."""

    @pytest.fixture
    def mock_exchange_gateway(self, now) -> AsyncMock:
        gw = AsyncMock(spec=ExchangeGateway)
        gw.fetch_balances.return_value = {
            "JPY": Balance(
                exchange_id="coincheck",
                currency="JPY",
                free=Decimal("950000"),
                used=Decimal("0"),
                total=Decimal("950000"),
                updated_at=now,
            ),
            "BTC": Balance(
                exchange_id="coincheck",
                currency="BTC",
                free=Decimal("0.01"),
                used=Decimal("0"),
                total=Decimal("0.01"),
                updated_at=now,
            ),
        }
        return gw

    @pytest.fixture
    def mock_portfolio_repo(self, now) -> AsyncMock:
        portfolio = make_portfolio()
        repo = AsyncMock(spec=PortfolioRepository)
        repo.get_current.return_value = portfolio
        repo.save.return_value = portfolio
        repo.get_snapshots.return_value = []
        return repo

    @pytest.fixture
    def mock_position_repo(self) -> AsyncMock:
        repo = AsyncMock(spec=PositionRepository)
        repo.get_open_positions.return_value = []
        repo.save.return_value = None
        repo.update.return_value = None
        return repo

    @pytest.fixture
    def mock_market_repo(self) -> AsyncMock:
        repo = AsyncMock(spec=MarketDataRepository)
        repo.get_latest_tick.return_value = None
        return repo

    @pytest.fixture
    def portfolio_use_case(
        self,
        mock_exchange_gateway,
        mock_portfolio_repo,
        mock_position_repo,
        mock_market_repo,
        mock_event_publisher,
    ):
        from src.use_cases.manage_portfolio import ManagePortfolioUseCase
        return ManagePortfolioUseCase(
            exchange_gateway=mock_exchange_gateway,
            portfolio_repository=mock_portfolio_repo,
            position_repository=mock_position_repo,
            market_data_repository=mock_market_repo,
            event_publisher=mock_event_publisher,
        )

    @pytest.mark.asyncio
    async def test_sync_balances_returns_portfolio(
        self, portfolio_use_case, mock_exchange_gateway
    ):
        """sync_balances は Portfolio を返す."""
        result = await portfolio_use_case.sync_balances()
        assert isinstance(result, Portfolio)

    @pytest.mark.asyncio
    async def test_sync_balances_calls_exchange(
        self, portfolio_use_case, mock_exchange_gateway
    ):
        """sync_balances は取引所 API から残高を取得する."""
        await portfolio_use_case.sync_balances()
        mock_exchange_gateway.fetch_balances.assert_called_once()

    @pytest.mark.asyncio
    async def test_sync_balances_saves_portfolio(
        self, portfolio_use_case, mock_portfolio_repo
    ):
        """sync_balances はポートフォリオをリポジトリに保存する."""
        await portfolio_use_case.sync_balances()
        mock_portfolio_repo.save.assert_called()

    @pytest.mark.asyncio
    async def test_take_snapshot_daily(self, portfolio_use_case, mock_portfolio_repo):
        """take_snapshot が日次スナップショットを生成する."""
        from src.domain.entities.portfolio import PortfolioSnapshot
        snapshot = await portfolio_use_case.take_snapshot(SnapshotPeriod.DAILY)
        assert isinstance(snapshot, PortfolioSnapshot)
        assert snapshot.period == SnapshotPeriod.DAILY

    @pytest.mark.asyncio
    async def test_calculate_performance_returns_metrics(
        self, portfolio_use_case, mock_portfolio_repo
    ):
        """calculate_performance はパフォーマンス指標を返す."""
        from src.use_cases.manage_portfolio import PerformanceMetrics
        result = await portfolio_use_case.calculate_performance()
        assert isinstance(result, PerformanceMetrics)
        assert isinstance(result.roi, Decimal)
        assert isinstance(result.max_drawdown, Decimal)


# ---------------------------------------------------------------------------
# SendNotificationUseCase 統合テスト
# ---------------------------------------------------------------------------


class TestSendNotificationIntegration:
    """SendNotificationUseCase の統合テスト (要件: 7)."""

    @pytest.mark.asyncio
    async def test_trade_executed_notification(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """注文約定通知がエンドツーエンドで動作する."""
        await send_notification_use_case.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="BTC/JPY を 5,000,000 円で 0.01 BTC 購入しました",
            details={"order_id": "ord-001", "price": "5000000"},
            severity=Severity.WARNING,
        )

        mock_notification_gateway.send.assert_called_once()
        mock_notification_repo.save.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.TRADE_EXECUTED
        assert saved.is_sent is True

    @pytest.mark.asyncio
    async def test_pnl_threshold_notification(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """PnL 閾値超過通知が正しく送信される."""
        await send_notification_use_case.notify(
            event_type=NotificationEventType.PNL_THRESHOLD,
            message="本日の損益が閾値を超えました: +50,000 円",
            details={"daily_pnl": "50000", "threshold": "30000"},
            severity=Severity.WARNING,
        )

        mock_notification_gateway.send.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.PNL_THRESHOLD

    @pytest.mark.asyncio
    async def test_system_error_notification(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """システムエラー通知が正しく送信される."""
        await send_notification_use_case.notify(
            event_type=NotificationEventType.SYSTEM_ERROR,
            message="データベース接続エラーが発生しました",
            details={"component": "database", "error": "connection refused"},
            severity=Severity.CRITICAL,
        )

        mock_notification_gateway.send.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.severity == Severity.CRITICAL

    @pytest.mark.asyncio
    async def test_connection_lost_sends_via_notify_connection_lost(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """notify_connection_lost が正しく動作する."""
        await send_notification_use_case.notify_connection_lost("coincheck")

        mock_notification_gateway.send.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.CONNECTION_LOST
        assert "coincheck" in saved.message

    @pytest.mark.asyncio
    async def test_notification_failure_is_recorded(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """通知送信失敗でも履歴は保存される."""
        mock_notification_gateway.send.return_value = False

        await send_notification_use_case.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message="テスト",
            details={},
            severity=Severity.WARNING,
        )

        # 失敗でも履歴は保存される
        mock_notification_repo.save.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.is_sent is False

    @pytest.mark.asyncio
    async def test_risk_halt_notification(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
    ):
        """リスク停止通知が正しく動作する."""
        await send_notification_use_case.notify(
            event_type=NotificationEventType.RISK_HALT,
            message="日次損失上限に達しました。新規取引を停止します。",
            details={"daily_pnl": "-150000", "limit": "100000"},
            severity=Severity.CRITICAL,
        )

        mock_notification_gateway.send.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.RISK_HALT
        assert saved.severity == Severity.CRITICAL


# ---------------------------------------------------------------------------
# MonitorSystemUseCase 統合テスト
# ---------------------------------------------------------------------------


class TestMonitorSystemIntegration:
    """MonitorSystemUseCase の統合テスト (要件: 8)."""

    @pytest.fixture
    def mock_db_connection(self) -> AsyncMock:
        conn = AsyncMock()
        conn.health_check = AsyncMock(return_value=True)
        return conn

    @pytest.fixture
    def mock_redis_connection(self) -> AsyncMock:
        conn = AsyncMock()
        conn.health_check = AsyncMock(return_value=True)
        return conn

    @pytest.fixture
    def mock_exchange_gateway(self) -> AsyncMock:
        gw = AsyncMock(spec=ExchangeGateway)
        gw.is_connected.return_value = True
        gw.cancel_order = AsyncMock(return_value=True)
        return gw

    @pytest.fixture
    def mock_order_repo(self) -> AsyncMock:
        repo = AsyncMock(spec=OrderRepository)
        repo.get_pending_orders.return_value = []
        return repo

    @pytest.fixture
    def mock_backup_service(self, now) -> AsyncMock:
        svc = AsyncMock()
        svc.run_backup = AsyncMock(
            return_value=BackupResult(
                success=True,
                backup_path="/var/backups/backup_20260222_120000.sql.gz",
                size_bytes=1024 * 512,
                duration_seconds=Decimal("4.8"),
                timestamp=now,
                error_message=None,
            )
        )
        return svc

    @pytest.fixture
    def monitor_use_case(
        self,
        mock_db_connection,
        mock_redis_connection,
        mock_exchange_gateway,
        mock_order_repo,
        mock_event_publisher,
        mock_notification_gateway,
        mock_backup_service,
    ) -> MonitorSystemUseCase:
        return MonitorSystemUseCase(
            db_connection=mock_db_connection,
            redis_connection=mock_redis_connection,
            exchange_gateway=mock_exchange_gateway,
            order_repository=mock_order_repo,
            event_publisher=mock_event_publisher,
            notification_gateway=mock_notification_gateway,
            backup_service=mock_backup_service,
        )

    @pytest.mark.asyncio
    async def test_health_checks_all_healthy(self, monitor_use_case):
        """全コンポーネントが正常な場合はすべて healthy を返す."""
        result = await monitor_use_case.run_health_checks()
        assert result["database"].is_healthy is True
        assert result["redis"].is_healthy is True
        assert result["exchange"].is_healthy is True

    @pytest.mark.asyncio
    async def test_health_check_sends_alert_on_failure(
        self, monitor_use_case, mock_db_connection, mock_notification_gateway
    ):
        """異常検知時にアラートが送信される."""
        mock_db_connection.health_check.return_value = False
        await monitor_use_case.run_health_checks()
        mock_notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_collect_metrics_returns_timestamp(self, monitor_use_case):
        """メトリクス収集にタイムスタンプが含まれる."""
        from src.use_cases.monitor_system import SystemMetrics
        result = await monitor_use_case.collect_metrics()
        assert isinstance(result, SystemMetrics)
        assert result.timestamp is not None

    @pytest.mark.asyncio
    async def test_manual_stop_publishes_event(
        self, monitor_use_case, mock_event_publisher
    ):
        """手動停止で TradingHalted イベントが発行される."""
        await monitor_use_case.handle_manual_stop(cancel_pending=False)
        mock_event_publisher.publish.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_backup_returns_success(
        self, monitor_use_case, mock_backup_service
    ):
        """バックアップ実行が成功する."""
        result = await monitor_use_case.execute_backup()
        assert result.success is True
        assert result.backup_path is not None

    @pytest.mark.asyncio
    async def test_execute_backup_calls_backup_service(
        self, monitor_use_case, mock_backup_service
    ):
        """execute_backup がバックアップサービスを呼び出す."""
        await monitor_use_case.execute_backup()
        mock_backup_service.run_backup.assert_called_once()


# ---------------------------------------------------------------------------
# Phase 2 クロスユースケース統合テスト
# ---------------------------------------------------------------------------


class TestPhase2CrossUseCaseIntegration:
    """Phase 2 全体のクロスユースケース統合テスト.

    複数のユースケースが連携して動作するシナリオを検証する。
    """

    @pytest.mark.asyncio
    async def test_backtest_then_notify_result(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
        backtest_config,
        currency_pair,
        now,
    ):
        """バックテスト完了後に通知を送信するシナリオ."""
        # バックテストを実行する
        mock_market_repo = AsyncMock(spec=MarketDataRepository)
        mock_market_repo.get_ohlcv.return_value = [
            make_ohlcv(currency_pair, now - timedelta(days=i), Decimal("5000000"))
            for i in range(10)
        ]
        mock_indicator_calc = AsyncMock(spec=IndicatorCalculator)
        mock_indicator_calc.calculate.return_value = {}
        mock_strategy_registry = AsyncMock(spec=StrategyRegistry)
        mock_result_repo = AsyncMock(spec=BacktestResultRepository)

        backtest_uc = RunBacktestUseCase(
            market_data_repository=mock_market_repo,
            indicator_calculator=mock_indicator_calc,
            strategy_registry=mock_strategy_registry,
            backtest_result_repository=mock_result_repo,
        )
        result = await backtest_uc.run(backtest_config)

        # バックテスト完了通知を送信する
        await send_notification_use_case.notify(
            event_type=NotificationEventType.TRADE_EXECUTED,
            message=f"バックテスト完了: total_pnl={result.total_pnl}, win_rate={result.win_rate:.1%}",
            details={
                "result_id": result.result_id,
                "total_pnl": str(result.total_pnl),
                "win_rate": str(result.win_rate),
            },
            severity=Severity.WARNING,
        )

        # 通知が送信されたことを確認する
        mock_notification_gateway.send.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert result.result_id in saved.details.get("result_id", "")

    @pytest.mark.asyncio
    async def test_monitor_health_check_then_notify_on_unhealthy(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
        mock_event_publisher,
    ):
        """ヘルスチェック異常を検知して通知するシナリオ."""
        # 異常な DB 接続をシミュレートする
        mock_db = AsyncMock()
        mock_db.health_check = AsyncMock(return_value=False)
        mock_redis = AsyncMock()
        mock_redis.health_check = AsyncMock(return_value=True)
        mock_exchange = AsyncMock(spec=ExchangeGateway)
        mock_exchange.is_connected.return_value = True
        mock_order_repo = AsyncMock(spec=OrderRepository)
        mock_order_repo.get_pending_orders.return_value = []
        mock_backup_svc = AsyncMock()

        # MonitorSystemUseCase が独自の NotificationGateway を持つ場合の統合テスト
        # ヘルスチェック失敗 → アラート通知の流れを検証する
        internal_notification_gw = AsyncMock(spec=NotificationGateway)
        internal_notification_gw.send.return_value = True

        monitor_uc = MonitorSystemUseCase(
            db_connection=mock_db,
            redis_connection=mock_redis,
            exchange_gateway=mock_exchange,
            order_repository=mock_order_repo,
            event_publisher=mock_event_publisher,
            notification_gateway=internal_notification_gw,
            backup_service=mock_backup_svc,
        )

        health_results = await monitor_uc.run_health_checks()

        # DB が異常であることを確認する
        assert health_results["database"].is_healthy is False

        # アラートが送信されたことを確認する
        internal_notification_gw.send.assert_called_once()

        # SendNotificationUseCase で追加の通知を送信する
        await send_notification_use_case.notify(
            event_type=NotificationEventType.SYSTEM_ERROR,
            message="データベース接続に異常を検知しました",
            details={"component": "database"},
            severity=Severity.CRITICAL,
        )

        # SendNotificationUseCase の通知も送信されたことを確認する
        mock_notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_portfolio_sync_then_pnl_threshold_notification(
        self,
        send_notification_use_case,
        mock_notification_gateway,
        mock_notification_repo,
        mock_event_publisher,
        now,
        currency_pair,
    ):
        """ポートフォリオ同期後に PnL 閾値通知を送信するシナリオ."""
        # ManagePortfolioUseCase でポートフォリオを同期する
        mock_exchange = AsyncMock(spec=ExchangeGateway)
        mock_exchange.fetch_balances.return_value = {
            "JPY": Balance(
                exchange_id="coincheck",
                currency="JPY",
                free=Decimal("1050000"),  # 初期資本 1,000,000 から +50,000 増加
                used=Decimal("0"),
                total=Decimal("1050000"),
                updated_at=now,
            ),
        }

        portfolio = make_portfolio()
        mock_portfolio_repo = AsyncMock(spec=PortfolioRepository)
        mock_portfolio_repo.get_current.return_value = portfolio
        mock_portfolio_repo.save.return_value = portfolio
        mock_position_repo = AsyncMock(spec=PositionRepository)
        mock_position_repo.get_open_positions.return_value = []
        mock_market_repo = AsyncMock(spec=MarketDataRepository)
        mock_market_repo.get_latest_tick.return_value = None

        from src.use_cases.manage_portfolio import ManagePortfolioUseCase
        portfolio_uc = ManagePortfolioUseCase(
            exchange_gateway=mock_exchange,
            portfolio_repository=mock_portfolio_repo,
            position_repository=mock_position_repo,
            market_data_repository=mock_market_repo,
            event_publisher=mock_event_publisher,
        )

        synced_portfolio = await portfolio_uc.sync_balances()
        assert isinstance(synced_portfolio, Portfolio)

        # PnL 閾値超過通知を送信する (仮: 50,000 円超過)
        daily_pnl = Decimal("50000")
        threshold = Decimal("30000")
        if daily_pnl >= threshold:
            await send_notification_use_case.notify(
                event_type=NotificationEventType.PNL_THRESHOLD,
                message=f"本日の損益が閾値を超えました: +{daily_pnl:,} 円",
                details={
                    "daily_pnl": str(daily_pnl),
                    "threshold": str(threshold),
                },
                severity=Severity.WARNING,
            )

        # 通知が送信されたことを確認する
        mock_notification_gateway.send.assert_called_once()
        saved = mock_notification_repo.save.call_args[0][0]
        assert saved.event_type == NotificationEventType.PNL_THRESHOLD

    @pytest.mark.asyncio
    async def test_backup_execution_on_schedule(
        self,
        mock_event_publisher,
        mock_notification_gateway,
        now,
    ):
        """定期バックアップが実行されるシナリオ."""
        import tempfile
        import os
        from pathlib import Path
        from src.frameworks.backup.postgres_backup import PostgresBackupService
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp_dir:
            backup_svc = PostgresBackupService(
                database_url="postgresql://user:pass@localhost:5432/testdb",
                backup_dir=tmp_dir,
                retention_days=7,
            )

            mock_order_repo = AsyncMock(spec=OrderRepository)
            mock_order_repo.get_pending_orders.return_value = []
            mock_db = AsyncMock()
            mock_db.health_check = AsyncMock(return_value=True)
            mock_redis = AsyncMock()
            mock_redis.health_check = AsyncMock(return_value=True)
            mock_exchange = AsyncMock(spec=ExchangeGateway)
            mock_exchange.is_connected.return_value = True

            monitor_uc = MonitorSystemUseCase(
                db_connection=mock_db,
                redis_connection=mock_redis,
                exchange_gateway=mock_exchange,
                order_repository=mock_order_repo,
                event_publisher=mock_event_publisher,
                notification_gateway=mock_notification_gateway,
                backup_service=backup_svc,
            )

            # pg_dump をモックしてバックアップを実行する
            with patch("asyncio.create_subprocess_exec") as mock_proc:
                mock_process = AsyncMock()
                mock_process.communicate.return_value = (b"-- SQL dump", b"")
                mock_process.returncode = 0
                mock_proc.return_value = mock_process

                result = await monitor_uc.execute_backup()

            # バックアップ結果を確認する
            assert isinstance(result, BackupResult)
            assert result.success is True
