"""MonitorSystemUseCase のテスト (タスク 23.1).

ヘルスチェック、メトリクス収集、手動停止、バックアップを実行する
ユースケースの正常系と異常系をテストする。

設計書 4.8 MonitorSystemUseCase に準拠する。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.use_cases.monitor_system import (
    BackupResult,
    HealthStatus,
    MonitorSystemUseCase,
    SystemMetrics,
)


# ---------------------------------------------------------------------------
# テスト用スタブ / フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 2, 22, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def mock_db_connection():
    conn = AsyncMock()
    conn.health_check = AsyncMock(return_value=True)
    conn.is_healthy = AsyncMock(return_value=True)
    return conn


@pytest.fixture
def mock_redis_connection():
    conn = AsyncMock()
    conn.health_check = AsyncMock(return_value=True)
    conn.is_healthy = AsyncMock(return_value=True)
    return conn


@pytest.fixture
def mock_exchange_gateway():
    from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

    gw = AsyncMock(spec=ExchangeGateway)
    gw.is_connected.return_value = True
    return gw


@pytest.fixture
def mock_order_repository():
    from src.use_cases.interfaces.repositories import OrderRepository

    repo = AsyncMock(spec=OrderRepository)
    repo.get_pending_orders.return_value = []
    return repo


@pytest.fixture
def mock_event_publisher():
    from src.use_cases.interfaces.event_publisher import EventPublisher

    pub = AsyncMock(spec=EventPublisher)
    return pub


@pytest.fixture
def mock_notification_gateway():
    from src.use_cases.interfaces.notification_gateway import NotificationGateway

    gw = AsyncMock(spec=NotificationGateway)
    gw.send.return_value = True
    return gw


@pytest.fixture
def mock_backup_service():
    svc = AsyncMock()
    svc.run_backup = AsyncMock(
        return_value=BackupResult(
            success=True,
            backup_path="/var/backups/crypto-trading/backup_20260222.sql.gz",
            size_bytes=1024 * 1024,
            duration_seconds=Decimal("5.2"),
            timestamp=datetime(2026, 2, 22, 12, 0, 0, tzinfo=timezone.utc),
            error_message=None,
        )
    )
    return svc


@pytest.fixture
def use_case(
    mock_db_connection,
    mock_redis_connection,
    mock_exchange_gateway,
    mock_order_repository,
    mock_event_publisher,
    mock_notification_gateway,
    mock_backup_service,
) -> MonitorSystemUseCase:
    return MonitorSystemUseCase(
        db_connection=mock_db_connection,
        redis_connection=mock_redis_connection,
        exchange_gateway=mock_exchange_gateway,
        order_repository=mock_order_repository,
        event_publisher=mock_event_publisher,
        notification_gateway=mock_notification_gateway,
        backup_service=mock_backup_service,
    )


# ---------------------------------------------------------------------------
# HealthStatus 値オブジェクトのテスト
# ---------------------------------------------------------------------------


class TestHealthStatus:
    """HealthStatus 値オブジェクトの構造を確認する."""

    def test_healthy_status_has_ok_value(self):
        """正常なヘルスステータスは ok を返す."""
        status = HealthStatus(is_healthy=True, message="正常")
        assert status.is_healthy is True

    def test_unhealthy_status_returns_false(self):
        """異常なヘルスステータスは is_healthy=False を返す."""
        status = HealthStatus(is_healthy=False, message="接続失敗")
        assert status.is_healthy is False

    def test_status_has_message(self):
        """ステータスにメッセージが含まれる."""
        status = HealthStatus(is_healthy=True, message="DB接続確認済み")
        assert status.message == "DB接続確認済み"

    def test_status_optional_details(self):
        """ステータスに詳細情報を含められる."""
        details = {"latency_ms": 5.0, "pool_size": 10}
        status = HealthStatus(is_healthy=True, message="正常", details=details)
        assert status.details["latency_ms"] == 5.0


# ---------------------------------------------------------------------------
# SystemMetrics 値オブジェクトのテスト
# ---------------------------------------------------------------------------


class TestSystemMetrics:
    """SystemMetrics 値オブジェクトの構造を確認する."""

    def test_metrics_has_timestamp(self, now):
        """メトリクスにタイムスタンプが含まれる."""
        metrics = SystemMetrics(
            api_response_time_ms=None,
            order_latency_ms=None,
            data_collection_rate_per_min=None,
            timestamp=now,
        )
        assert metrics.timestamp == now

    def test_metrics_api_response_time(self, now):
        """メトリクスにAPI応答時間が含まれる."""
        metrics = SystemMetrics(
            api_response_time_ms=Decimal("120.5"),
            order_latency_ms=None,
            data_collection_rate_per_min=None,
            timestamp=now,
        )
        assert metrics.api_response_time_ms == Decimal("120.5")

    def test_metrics_order_latency(self, now):
        """メトリクスに注文遅延が含まれる."""
        metrics = SystemMetrics(
            api_response_time_ms=None,
            order_latency_ms=Decimal("350.0"),
            data_collection_rate_per_min=None,
            timestamp=now,
        )
        assert metrics.order_latency_ms == Decimal("350.0")

    def test_metrics_data_collection_rate(self, now):
        """メトリクスにデータ取得頻度が含まれる."""
        metrics = SystemMetrics(
            api_response_time_ms=None,
            order_latency_ms=None,
            data_collection_rate_per_min=Decimal("60"),
            timestamp=now,
        )
        assert metrics.data_collection_rate_per_min == Decimal("60")


# ---------------------------------------------------------------------------
# BackupResult 値オブジェクトのテスト
# ---------------------------------------------------------------------------


class TestBackupResult:
    """BackupResult 値オブジェクトの構造を確認する."""

    def test_backup_result_success(self, now):
        """成功したバックアップ結果を返す."""
        result = BackupResult(
            success=True,
            backup_path="/var/backups/backup.sql.gz",
            size_bytes=1024,
            duration_seconds=Decimal("3.5"),
            timestamp=now,
            error_message=None,
        )
        assert result.success is True
        assert result.backup_path == "/var/backups/backup.sql.gz"

    def test_backup_result_failure(self, now):
        """失敗したバックアップ結果を返す."""
        result = BackupResult(
            success=False,
            backup_path=None,
            size_bytes=0,
            duration_seconds=Decimal("0"),
            timestamp=now,
            error_message="pg_dump コマンドが失敗しました",
        )
        assert result.success is False
        assert result.error_message is not None


# ---------------------------------------------------------------------------
# MonitorSystemUseCase.run_health_checks のテスト
# ---------------------------------------------------------------------------


class TestRunHealthChecks:
    """run_health_checks メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_health_checks_returns_dict(self, use_case):
        """ヘルスチェック結果は辞書を返す."""
        result = await use_case.run_health_checks()
        assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_health_checks_includes_database(self, use_case):
        """ヘルスチェック結果にデータベースが含まれる."""
        result = await use_case.run_health_checks()
        assert "database" in result

    @pytest.mark.asyncio
    async def test_health_checks_includes_redis(self, use_case):
        """ヘルスチェック結果に Redis が含まれる."""
        result = await use_case.run_health_checks()
        assert "redis" in result

    @pytest.mark.asyncio
    async def test_health_checks_includes_exchange(self, use_case):
        """ヘルスチェック結果に取引所が含まれる."""
        result = await use_case.run_health_checks()
        assert "exchange" in result

    @pytest.mark.asyncio
    async def test_health_checks_all_healthy(
        self, use_case, mock_db_connection, mock_redis_connection, mock_exchange_gateway
    ):
        """全コンポーネントが正常な場合はすべて is_healthy=True を返す."""
        mock_db_connection.health_check.return_value = True
        mock_redis_connection.health_check.return_value = True
        mock_exchange_gateway.is_connected.return_value = True

        result = await use_case.run_health_checks()
        assert result["database"].is_healthy is True
        assert result["redis"].is_healthy is True
        assert result["exchange"].is_healthy is True

    @pytest.mark.asyncio
    async def test_health_checks_db_unhealthy(
        self, use_case, mock_db_connection
    ):
        """データベースが異常な場合は is_healthy=False を返す."""
        mock_db_connection.health_check.return_value = False
        result = await use_case.run_health_checks()
        assert result["database"].is_healthy is False

    @pytest.mark.asyncio
    async def test_health_checks_redis_unhealthy(
        self, use_case, mock_redis_connection
    ):
        """Redis が異常な場合は is_healthy=False を返す."""
        mock_redis_connection.health_check.return_value = False
        result = await use_case.run_health_checks()
        assert result["redis"].is_healthy is False

    @pytest.mark.asyncio
    async def test_health_checks_exchange_disconnected(
        self, use_case, mock_exchange_gateway
    ):
        """取引所が切断されている場合は is_healthy=False を返す."""
        mock_exchange_gateway.is_connected.return_value = False
        result = await use_case.run_health_checks()
        assert result["exchange"].is_healthy is False

    @pytest.mark.asyncio
    async def test_health_checks_sends_alert_when_unhealthy(
        self, use_case, mock_db_connection, mock_notification_gateway
    ):
        """異常検知時にアラート通知が送信される."""
        mock_db_connection.health_check.return_value = False
        await use_case.run_health_checks()
        mock_notification_gateway.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_health_checks_no_alert_when_all_healthy(
        self, use_case, mock_notification_gateway
    ):
        """全コンポーネントが正常な場合はアラートを送信しない."""
        await use_case.run_health_checks()
        mock_notification_gateway.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_health_checks_handles_db_exception(self, use_case, mock_db_connection):
        """DB接続チェック中の例外を適切に処理する."""
        mock_db_connection.health_check.side_effect = Exception("接続タイムアウト")
        result = await use_case.run_health_checks()
        assert result["database"].is_healthy is False

    @pytest.mark.asyncio
    async def test_health_checks_returns_health_status_objects(self, use_case):
        """ヘルスチェック結果が HealthStatus インスタンスである."""
        result = await use_case.run_health_checks()
        for key, status in result.items():
            assert isinstance(status, HealthStatus), f"{key} が HealthStatus ではない"


# ---------------------------------------------------------------------------
# MonitorSystemUseCase.collect_metrics のテスト
# ---------------------------------------------------------------------------


class TestCollectMetrics:
    """collect_metrics メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_collect_metrics_returns_system_metrics(self, use_case):
        """collect_metrics は SystemMetrics を返す."""
        result = await use_case.collect_metrics()
        assert isinstance(result, SystemMetrics)

    @pytest.mark.asyncio
    async def test_collect_metrics_has_timestamp(self, use_case):
        """メトリクスにタイムスタンプが含まれる."""
        result = await use_case.collect_metrics()
        assert result.timestamp is not None
        assert isinstance(result.timestamp, datetime)

    @pytest.mark.asyncio
    async def test_collect_metrics_fields_are_optional(self, use_case):
        """メトリクスフィールドは None 許容 (外部データが取得できない場合)."""
        result = await use_case.collect_metrics()
        # 初期状態では外部測定データがないため None でも可
        # timestamp だけは必須
        assert result.timestamp is not None


# ---------------------------------------------------------------------------
# MonitorSystemUseCase.handle_manual_stop のテスト
# ---------------------------------------------------------------------------


class TestHandleManualStop:
    """handle_manual_stop メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_manual_stop_publishes_trading_halted_event(
        self, use_case, mock_event_publisher
    ):
        """手動停止時に TradingHalted イベントが発行される."""
        await use_case.handle_manual_stop(cancel_pending=False)
        mock_event_publisher.publish.assert_called_once()

    @pytest.mark.asyncio
    async def test_manual_stop_with_cancel_pending_true_cancels_orders(
        self, use_case, mock_order_repository, mock_exchange_gateway
    ):
        """cancel_pending=True のとき未約定注文がキャンセルされる."""
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
        from src.domain.entities.market_data import CurrencyPair

        pending_order = Order(
            order_id="ord-001",
            exchange_order_id="ex-001",
            currency_pair=CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck"),
            order_type=OrderType.LIMIT,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=Decimal("5000000"),
            stop_price=None,
            status=OrderStatus.SUBMITTED,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime(2026, 2, 22, 11, 0, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 2, 22, 11, 0, 0, tzinfo=timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        mock_order_repository.get_pending_orders.return_value = [pending_order]
        mock_exchange_gateway.cancel_order.return_value = True

        await use_case.handle_manual_stop(cancel_pending=True)

        mock_exchange_gateway.cancel_order.assert_called_once_with("ex-001")

    @pytest.mark.asyncio
    async def test_manual_stop_with_cancel_pending_false_keeps_orders(
        self, use_case, mock_order_repository, mock_exchange_gateway
    ):
        """cancel_pending=False のとき未約定注文はキャンセルされない."""
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
        from src.domain.entities.market_data import CurrencyPair

        pending_order = Order(
            order_id="ord-001",
            exchange_order_id="ex-001",
            currency_pair=CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck"),
            order_type=OrderType.LIMIT,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=Decimal("5000000"),
            stop_price=None,
            status=OrderStatus.SUBMITTED,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime(2026, 2, 22, 11, 0, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 2, 22, 11, 0, 0, tzinfo=timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        mock_order_repository.get_pending_orders.return_value = [pending_order]

        await use_case.handle_manual_stop(cancel_pending=False)

        mock_exchange_gateway.cancel_order.assert_not_called()

    @pytest.mark.asyncio
    async def test_manual_stop_without_exchange_order_id_skips_cancel(
        self, use_case, mock_order_repository, mock_exchange_gateway
    ):
        """exchange_order_id がない注文はキャンセルをスキップする."""
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
        from src.domain.entities.market_data import CurrencyPair

        pending_order = Order(
            order_id="ord-002",
            exchange_order_id=None,  # exchange_order_id なし
            currency_pair=CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck"),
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
            created_at=datetime(2026, 2, 22, 11, 0, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 2, 22, 11, 0, 0, tzinfo=timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        mock_order_repository.get_pending_orders.return_value = [pending_order]

        await use_case.handle_manual_stop(cancel_pending=True)

        mock_exchange_gateway.cancel_order.assert_not_called()


# ---------------------------------------------------------------------------
# MonitorSystemUseCase.execute_backup のテスト
# ---------------------------------------------------------------------------


class TestExecuteBackup:
    """execute_backup メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_execute_backup_returns_backup_result(self, use_case):
        """execute_backup は BackupResult を返す."""
        result = await use_case.execute_backup()
        assert isinstance(result, BackupResult)

    @pytest.mark.asyncio
    async def test_execute_backup_calls_backup_service(
        self, use_case, mock_backup_service
    ):
        """execute_backup はバックアップサービスを呼び出す."""
        await use_case.execute_backup()
        mock_backup_service.run_backup.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_backup_returns_success_on_ok(
        self, use_case, mock_backup_service, now
    ):
        """バックアップサービスが成功を返す場合、success=True が返る."""
        mock_backup_service.run_backup.return_value = BackupResult(
            success=True,
            backup_path="/var/backups/backup.sql.gz",
            size_bytes=1024,
            duration_seconds=Decimal("3.5"),
            timestamp=now,
            error_message=None,
        )
        result = await use_case.execute_backup()
        assert result.success is True

    @pytest.mark.asyncio
    async def test_execute_backup_returns_failure_on_error(
        self, use_case, mock_backup_service, now
    ):
        """バックアップサービスが失敗を返す場合、success=False が返る."""
        mock_backup_service.run_backup.return_value = BackupResult(
            success=False,
            backup_path=None,
            size_bytes=0,
            duration_seconds=Decimal("0"),
            timestamp=now,
            error_message="ディスク容量不足",
        )
        result = await use_case.execute_backup()
        assert result.success is False

    @pytest.mark.asyncio
    async def test_execute_backup_handles_exception(
        self, use_case, mock_backup_service
    ):
        """バックアップサービス例外時も BackupResult を返す (success=False)."""
        mock_backup_service.run_backup.side_effect = Exception("バックアップサービス接続失敗")
        result = await use_case.execute_backup()
        assert result.success is False
        assert result.error_message is not None
