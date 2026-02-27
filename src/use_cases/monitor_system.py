"""MonitorSystemUseCase - システム監視・運用ユースケース (タスク 23.1).

このモジュールは以下の責務を持つ:
- 全コンポーネントのヘルスチェックを定期的に実行する
- システムメトリクスを収集する
- ユーザーからの手動停止指示を処理する
- 設定・取引履歴のバックアップを実行する

設計書 4.8 MonitorSystemUseCase に準拠する。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from src.domain.events.domain_events import TradingHalted
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import OrderRepository

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 値オブジェクト / 結果データクラス
# ---------------------------------------------------------------------------


@dataclass
class HealthStatus:
    """コンポーネントのヘルスステータスを表す値オブジェクト。

    Attributes:
        is_healthy: 正常かどうか
        message: ステータスメッセージ
        details: 追加詳細情報 (任意)
    """

    is_healthy: bool
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class SystemMetrics:
    """システムメトリクスを表す値オブジェクト。

    Attributes:
        api_response_time_ms: API応答時間 (ミリ秒)
        order_latency_ms: 注文送信〜約定までの遅延 (ミリ秒)
        data_collection_rate_per_min: データ取得頻度 (件/分)
        timestamp: 計測日時
    """

    api_response_time_ms: Optional[Decimal]
    order_latency_ms: Optional[Decimal]
    data_collection_rate_per_min: Optional[Decimal]
    timestamp: datetime


@dataclass
class BackupResult:
    """バックアップ実行結果を表す値オブジェクト。

    Attributes:
        success: バックアップが成功したかどうか
        backup_path: バックアップファイルのパス (失敗時は None)
        size_bytes: バックアップファイルのサイズ (バイト)
        duration_seconds: バックアップにかかった時間 (秒)
        timestamp: バックアップ実行日時
        error_message: エラーメッセージ (成功時は None)
    """

    success: bool
    backup_path: Optional[str]
    size_bytes: int
    duration_seconds: Decimal
    timestamp: datetime
    error_message: Optional[str]


# ---------------------------------------------------------------------------
# MonitorSystemUseCase
# ---------------------------------------------------------------------------


class MonitorSystemUseCase:
    """システム監視・運用ユースケース。

    ヘルスチェック、メトリクス収集、手動停止、バックアップを管理する。

    依存インターフェース:
        db_connection: データベース接続 (health_check() を持つ)
        redis_connection: Redis 接続 (health_check() を持つ)
        exchange_gateway: 取引所 API ゲートウェイ
        order_repository: 注文リポジトリ
        event_publisher: ドメインイベントパブリッシャー
        notification_gateway: 通知ゲートウェイ
        backup_service: バックアップサービス (run_backup() を持つ)
    """

    def __init__(
        self,
        db_connection: object,
        redis_connection: object,
        exchange_gateway: ExchangeGateway,
        order_repository: OrderRepository,
        event_publisher: EventPublisher,
        notification_gateway: NotificationGateway,
        backup_service: object,
    ) -> None:
        """ユースケースを初期化する。

        Args:
            db_connection: DB接続チェッカー (health_check() を持つ)
            redis_connection: Redis接続チェッカー (health_check() を持つ)
            exchange_gateway: 取引所 API ゲートウェイ
            order_repository: 注文リポジトリ
            event_publisher: ドメインイベントパブリッシャー
            notification_gateway: 通知ゲートウェイ
            backup_service: バックアップサービス (run_backup() を持つ)
        """
        self._db_connection = db_connection
        self._redis_connection = redis_connection
        self._exchange = exchange_gateway
        self._order_repo = order_repository
        self._event_publisher = event_publisher
        self._notification = notification_gateway
        self._backup_service = backup_service

    # ------------------------------------------------------------------
    # run_health_checks
    # ------------------------------------------------------------------

    async def run_health_checks(self) -> dict[str, HealthStatus]:
        """全コンポーネントのヘルスチェックを実行する。

        処理フロー:
        1. 全コンポーネントのヘルスチェックを実行する
        2. 異常検知時: ステータスを記録し、アラートを発報する
        3. 各コンポーネントのステータスを返す

        Returns:
            コンポーネント名をキーとする HealthStatus の辞書
        """
        logger.info("ヘルスチェックを開始します。")
        results: dict[str, HealthStatus] = {}
        unhealthy_components: list[str] = []

        # データベースヘルスチェック
        db_status = await self._check_database()
        results["database"] = db_status
        if not db_status.is_healthy:
            unhealthy_components.append("database")

        # Redis ヘルスチェック
        redis_status = await self._check_redis()
        results["redis"] = redis_status
        if not redis_status.is_healthy:
            unhealthy_components.append("redis")

        # 取引所 API ヘルスチェック
        exchange_status = self._check_exchange()
        results["exchange"] = exchange_status
        if not exchange_status.is_healthy:
            unhealthy_components.append("exchange")

        # 異常コンポーネントがある場合はアラートを送信する
        if unhealthy_components:
            message = (
                f"システムヘルスチェック異常: "
                f"以下のコンポーネントに問題があります: {', '.join(unhealthy_components)}"
            )
            logger.warning(message)
            try:
                await self._notification.send(
                    channel=None,  # type: ignore[arg-type]
                    message=message,
                    details={
                        "unhealthy_components": unhealthy_components,
                        "statuses": {
                            k: {"is_healthy": v.is_healthy, "message": v.message}
                            for k, v in results.items()
                        },
                    },
                )
            except Exception as exc:
                logger.error(f"ヘルスチェックアラートの送信に失敗しました: {exc}")
        else:
            logger.info("全コンポーネントが正常です。")

        return results

    async def _check_database(self) -> HealthStatus:
        """データベースのヘルスチェックを実行する。"""
        try:
            is_ok = await self._db_connection.health_check()
            if is_ok:
                return HealthStatus(is_healthy=True, message="DB接続正常")
            else:
                return HealthStatus(is_healthy=False, message="DBヘルスチェック失敗")
        except Exception as exc:
            logger.error(f"DBヘルスチェック中に例外が発生しました: {exc}")
            return HealthStatus(is_healthy=False, message=f"DB接続エラー: {exc}")

    async def _check_redis(self) -> HealthStatus:
        """Redis のヘルスチェックを実行する。"""
        try:
            is_ok = await self._redis_connection.health_check()
            if is_ok:
                return HealthStatus(is_healthy=True, message="Redis接続正常")
            else:
                return HealthStatus(is_healthy=False, message="Redisヘルスチェック失敗")
        except Exception as exc:
            logger.error(f"Redisヘルスチェック中に例外が発生しました: {exc}")
            return HealthStatus(is_healthy=False, message=f"Redis接続エラー: {exc}")

    def _check_exchange(self) -> HealthStatus:
        """取引所 API のヘルスチェックを実行する。"""
        try:
            is_connected = self._exchange.is_connected()
            if is_connected:
                return HealthStatus(is_healthy=True, message="取引所API接続正常")
            else:
                return HealthStatus(is_healthy=False, message="取引所APIが切断されています")
        except Exception as exc:
            logger.error(f"取引所ヘルスチェック中に例外が発生しました: {exc}")
            return HealthStatus(is_healthy=False, message=f"取引所接続エラー: {exc}")

    # ------------------------------------------------------------------
    # collect_metrics
    # ------------------------------------------------------------------

    async def collect_metrics(self) -> SystemMetrics:
        """システムメトリクスを収集する。

        処理フロー:
        1. API応答時間を収集する
        2. 注文送信〜約定遅延を収集する
        3. データ取得頻度を収集する

        Returns:
            収集したシステムメトリクス
        """
        logger.info("システムメトリクスを収集します。")
        timestamp = datetime.now(timezone.utc)

        # NOTE: 実際のメトリクス収集は外部の MetricsCollector に委譲する設計だが、
        # 本タスクのスコープでは基本実装として None を返す。
        # 将来的に MetricsCollector インターフェースを追加して拡張する。
        return SystemMetrics(
            api_response_time_ms=None,
            order_latency_ms=None,
            data_collection_rate_per_min=None,
            timestamp=timestamp,
        )

    # ------------------------------------------------------------------
    # handle_manual_stop
    # ------------------------------------------------------------------

    async def handle_manual_stop(self, cancel_pending: bool) -> None:
        """手動停止指示を処理する。

        処理フロー:
        1. TradingHalted イベントを発行して新規注文を停止する
        2. cancel_pending == True の場合: 未約定注文をキャンセルする
        3. cancel_pending == False の場合: 未約定注文を維持する
        4. 停止状態をログに記録する

        Args:
            cancel_pending: 未約定注文をキャンセルするかどうか
        """
        reason = (
            "手動停止: ユーザーが取引の停止を指示しました。"
            f" 未約定注文の扱い: {'キャンセル' if cancel_pending else '維持'}"
        )
        logger.info(reason)

        # TradingHalted イベントを発行する
        await self._event_publisher.publish(TradingHalted(reason=reason))

        if cancel_pending:
            # 未約定注文をすべてキャンセルする
            await self._cancel_pending_orders()
        else:
            logger.info("未約定注文を維持します。")

    async def _cancel_pending_orders(self) -> None:
        """未約定注文をすべてキャンセルする。"""
        try:
            pending_orders = await self._order_repo.get_pending_orders()
            cancelled_count = 0
            for order in pending_orders:
                if order.exchange_order_id is None:
                    logger.debug(
                        f"注文 '{order.order_id}' には exchange_order_id がありません。スキップします。"
                    )
                    continue
                try:
                    await self._exchange.cancel_order(order.exchange_order_id)
                    cancelled_count += 1
                    logger.info(f"注文 '{order.order_id}' をキャンセルしました。")
                except Exception as exc:
                    logger.error(
                        f"注文 '{order.order_id}' のキャンセル中にエラーが発生しました: {exc}"
                    )
            logger.info(f"未約定注文のキャンセルが完了しました。キャンセル件数: {cancelled_count}")
        except Exception as exc:
            logger.error(f"未約定注文の取得中にエラーが発生しました: {exc}")

    # ------------------------------------------------------------------
    # execute_backup
    # ------------------------------------------------------------------

    async def execute_backup(self) -> BackupResult:
        """設定データと取引履歴のバックアップを実行する。

        処理フロー:
        1. バックアップサービスを呼び出す
        2. バックアップ結果を返す

        Returns:
            バックアップ実行結果
        """
        logger.info("バックアップを開始します。")
        try:
            result: BackupResult = await self._backup_service.run_backup()
            if result.success:
                logger.info(
                    f"バックアップが完了しました。"
                    f" パス: {result.backup_path},"
                    f" サイズ: {result.size_bytes} バイト,"
                    f" 所要時間: {result.duration_seconds} 秒"
                )
            else:
                logger.warning(
                    f"バックアップが失敗しました。エラー: {result.error_message}"
                )
            return result
        except Exception as exc:
            logger.error(f"バックアップ実行中に予期しないエラーが発生しました: {exc}")
            return BackupResult(
                success=False,
                backup_path=None,
                size_bytes=0,
                duration_seconds=Decimal("0"),
                timestamp=datetime.now(timezone.utc),
                error_message=str(exc),
            )
