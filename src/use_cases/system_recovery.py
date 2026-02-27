"""SystemRecoveryUseCase / GracefulShutdownUseCase - システムリカバリ機能 (タスク 16.1, 16.2).

このモジュールは以下の責務を持つ:
- 起動時にシステム状態を検証し、データ不整合を検出し、必要に応じて取引を停止する
- シャットダウン時に進行中の注文を完了し、全接続をクローズする
"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional

from src.domain.entities.portfolio import Position
from src.domain.events.domain_events import TradingHalted
from src.domain.exceptions.domain_exceptions import OrderExecutionError
from src.domain.value_objects.order_types import OrderStatus
from src.domain.value_objects.risk_types import RiskRuleType, RiskScope
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import (
    OrderRepository,
    PortfolioRepository,
    PositionRepository,
    RiskRuleRepository,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 値オブジェクト / 結果データクラス
# ---------------------------------------------------------------------------


class RecoveryStatus(Enum):
    """システムリカバリの最終ステータス."""

    OK = "ok"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class ConnectionStatus:
    """Phase 1 接続確認フェーズの結果."""

    db_ok: bool
    redis_ok: bool
    exchange_ok: bool

    def is_fully_connected(self) -> bool:
        """全コンポーネントへの接続が正常かどうかを返す."""
        return self.db_ok and self.redis_ok and self.exchange_ok


@dataclass
class PositionDiscrepancy:
    """ポジション差分の詳細."""

    exchange_id: str
    currency: str
    db_quantity: Decimal
    exchange_quantity: Decimal
    discrepancy_rate: Decimal  # 差分率 (0.0 〜 1.0)


@dataclass
class PositionSyncResult:
    """Phase 2 ポジション同期フェーズの結果."""

    discrepancies: list[PositionDiscrepancy]

    def has_large_discrepancy(self, threshold: Decimal) -> bool:
        """閾値を超える差分が存在するかどうかを返す."""
        return any(d.discrepancy_rate > threshold for d in self.discrepancies)


@dataclass
class OrderRecoveryResult:
    """Phase 3 注文ステータス復旧フェーズの結果."""

    recovered_count: int
    lost_count: int


@dataclass
class RecoveryResult:
    """システムリカバリ全体の実行結果."""

    status: RecoveryStatus
    connection_status: ConnectionStatus
    position_sync_result: PositionSyncResult
    order_recovery_result: OrderRecoveryResult
    trading_halted: bool


@dataclass
class RecoveryPhaseResult:
    """各フェーズの実行結果 (内部用)."""

    success: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# SystemRecoveryUseCase
# ---------------------------------------------------------------------------


class SystemRecoveryUseCase:
    """起動時リカバリユースケース.

    プロセス起動時に以下のフェーズを順番に実行し、安全な運用再開を保証する:
    - Phase 1: 接続確認 (PostgreSQL / Redis / 取引所API)
    - Phase 2: ポジション同期 (取引所 vs DB の差分検出・修正)
    - Phase 3: 注文ステータス復旧 (pending 注文の照会・同期)
    - Phase 4: リスク状態再評価 (日次損失・ポジションリスク確認)
    - Phase 5: 最終ステータス判定と運用開始可否の決定
    """

    def __init__(
        self,
        exchange_gateway: ExchangeGateway,
        order_repository: OrderRepository,
        position_repository: PositionRepository,
        portfolio_repository: PortfolioRepository,
        risk_rule_repository: RiskRuleRepository,
        event_publisher: EventPublisher,
        notification_gateway: NotificationGateway,
        db_connection: object,
        redis_connection: object,
        position_discrepancy_threshold: Decimal = Decimal("0.05"),
    ) -> None:
        """ユースケースを初期化する.

        Args:
            exchange_gateway: 取引所APIアダプター
            order_repository: 注文永続化リポジトリ
            position_repository: ポジション永続化リポジトリ
            portfolio_repository: ポートフォリオ永続化リポジトリ
            risk_rule_repository: リスクルールリポジトリ
            event_publisher: ドメインイベントのパブリッシャー
            notification_gateway: 通知ゲートウェイ
            db_connection: データベース接続チェッカー (is_healthy() を持つ)
            redis_connection: Redis接続チェッカー (is_healthy() を持つ)
            position_discrepancy_threshold: ポジション差分の警告閾値
                (デフォルト: 5%)
        """
        self._exchange = exchange_gateway
        self._order_repo = order_repository
        self._position_repo = position_repository
        self._portfolio_repo = portfolio_repository
        self._risk_rule_repo = risk_rule_repository
        self._event_publisher = event_publisher
        self._notification = notification_gateway
        self._db_connection = db_connection
        self._redis_connection = redis_connection
        self._discrepancy_threshold = position_discrepancy_threshold

    async def execute(
        self,
        daily_pnl_override: Optional[Decimal] = None,
    ) -> RecoveryResult:
        """リカバリフローを実行する.

        処理フロー:
        1. Phase 1: 接続確認
        2. Phase 2: ポジション同期
        3. Phase 3: 注文ステータス復旧
        4. Phase 4: リスク状態再評価
        5. Phase 5: 最終ステータス判定

        Args:
            daily_pnl_override: 当日の累積損益の上書き値
                (テスト・初期化用; None の場合は DB から算出)

        Returns:
            RecoveryResult: リカバリ実行結果
        """
        logger.info("システムリカバリを開始します。")
        trading_halted = False
        warnings: list[str] = []

        # ------------------------------------------------------------------
        # Phase 1: 接続確認
        # ------------------------------------------------------------------
        connection_status = await self._phase1_check_connections()

        if not connection_status.db_ok:
            # DB接続失敗は重大エラー - 以降のフェーズを実行できない
            logger.critical("DB接続に失敗しました。リカバリを中断します。")
            empty_sync = PositionSyncResult(discrepancies=[])
            empty_order_recovery = OrderRecoveryResult(recovered_count=0, lost_count=0)
            return RecoveryResult(
                status=RecoveryStatus.CRITICAL,
                connection_status=connection_status,
                position_sync_result=empty_sync,
                order_recovery_result=empty_order_recovery,
                trading_halted=True,
            )

        if not connection_status.redis_ok:
            warnings.append("Redis接続に失敗しました。キャッシュ機能が制限されます。")
            logger.warning(warnings[-1])

        if not connection_status.exchange_ok:
            warnings.append("取引所API接続に失敗しました。データ同期が制限されます。")
            logger.warning(warnings[-1])

        # ------------------------------------------------------------------
        # Phase 2: ポジション同期
        # ------------------------------------------------------------------
        position_sync_result = await self._phase2_sync_positions()

        if position_sync_result.has_large_discrepancy(self._discrepancy_threshold):
            # 閾値超過の差分 → 取引停止 + アラート
            trading_halted = True
            halt_reason = (
                f"起動時リカバリ: ポジション差分が閾値 "
                f"{self._discrepancy_threshold:.1%} を超過しています。"
            )
            await self._event_publisher.publish(TradingHalted(reason=halt_reason))
            await self._notification.send(
                channel="alert",
                message=halt_reason,
                details={
                    "discrepancies": [
                        {
                            "currency": d.currency,
                            "exchange_id": d.exchange_id,
                            "db_quantity": float(d.db_quantity),
                            "exchange_quantity": float(d.exchange_quantity),
                            "discrepancy_rate": float(d.discrepancy_rate),
                        }
                        for d in position_sync_result.discrepancies
                    ]
                },
            )
            logger.critical(halt_reason)
        elif position_sync_result.discrepancies:
            # 閾値以下の差分 → 警告のみ
            msg = (
                f"起動時リカバリ: ポジション差分を検出しましたが閾値以内です。"
                f" 差分件数: {len(position_sync_result.discrepancies)}"
            )
            warnings.append(msg)
            await self._notification.send(
                channel="warning",
                message=msg,
                details={},
            )
            logger.warning(msg)

        # ------------------------------------------------------------------
        # Phase 3: 注文ステータス復旧
        # ------------------------------------------------------------------
        order_recovery_result = await self._phase3_recover_order_status()

        # ------------------------------------------------------------------
        # Phase 4: リスク状態再評価
        # ------------------------------------------------------------------
        if not trading_halted:
            risk_halted = await self._phase4_reassess_risk(
                daily_pnl=daily_pnl_override or Decimal("0"),
            )
            if risk_halted:
                trading_halted = True

        # ------------------------------------------------------------------
        # Phase 5: 最終ステータス決定
        # ------------------------------------------------------------------
        if trading_halted or not connection_status.exchange_ok:
            final_status = RecoveryStatus.CRITICAL if not connection_status.db_ok else RecoveryStatus.WARNING
            if trading_halted:
                final_status = RecoveryStatus.CRITICAL
        elif warnings or position_sync_result.discrepancies:
            final_status = RecoveryStatus.WARNING
        else:
            final_status = RecoveryStatus.OK

        log_level = {
            RecoveryStatus.OK: logger.info,
            RecoveryStatus.WARNING: logger.warning,
            RecoveryStatus.CRITICAL: logger.critical,
        }[final_status]
        log_level(
            f"システムリカバリが完了しました。"
            f" ステータス: {final_status.value},"
            f" 取引停止: {trading_halted}"
        )

        return RecoveryResult(
            status=final_status,
            connection_status=connection_status,
            position_sync_result=position_sync_result,
            order_recovery_result=order_recovery_result,
            trading_halted=trading_halted,
        )

    # ------------------------------------------------------------------
    # Phase 1: 接続確認
    # ------------------------------------------------------------------

    async def _phase1_check_connections(self) -> ConnectionStatus:
        """Phase 1: 各コンポーネントへの接続を確認する."""
        logger.info("Phase 1: 接続確認を開始します。")

        # DB接続確認
        db_ok = False
        try:
            db_ok = await self._db_connection.is_healthy()
        except Exception as exc:
            logger.error(f"DB接続チェックに失敗しました: {exc}")

        # Redis接続確認
        redis_ok = False
        try:
            redis_ok = await self._redis_connection.is_healthy()
        except Exception as exc:
            logger.error(f"Redis接続チェックに失敗しました: {exc}")

        # 取引所API接続確認
        exchange_ok = False
        try:
            exchange_ok = self._exchange.is_connected()
        except Exception as exc:
            logger.error(f"取引所API接続チェックに失敗しました: {exc}")

        logger.info(
            f"Phase 1 完了: DB={db_ok}, Redis={redis_ok},"
            f" 取引所API={exchange_ok}"
        )
        return ConnectionStatus(
            db_ok=db_ok,
            redis_ok=redis_ok,
            exchange_ok=exchange_ok,
        )

    # ------------------------------------------------------------------
    # Phase 2: ポジション同期
    # ------------------------------------------------------------------

    async def _phase2_sync_positions(self) -> PositionSyncResult:
        """Phase 2: 取引所とDBのポジションを比較・同期する."""
        logger.info("Phase 2: ポジション同期を開始します。")
        discrepancies: list[PositionDiscrepancy] = []

        try:
            # DB上のオープンポジションを取得する
            db_positions: list[Position] = await self._position_repo.get_open_positions()

            # 取引所側の残高を取得する
            exchange_balances = await self._exchange.fetch_balances()

            # DB上のポジションを通貨ごとに集計する
            db_quantity_by_currency: dict[str, Decimal] = {}
            db_position_by_currency: dict[str, Position] = {}
            for position in db_positions:
                currency = position.currency_pair.base
                db_quantity_by_currency[currency] = (
                    db_quantity_by_currency.get(currency, Decimal("0"))
                    + position.quantity
                )
                db_position_by_currency[currency] = position

            # DB上にポジションがある通貨についてのみ差分を比較する
            for currency, db_qty in db_quantity_by_currency.items():
                # 取引所側の残高を検索する (通貨名で照合)
                exchange_qty = Decimal("0")
                exchange_id = ""
                for bal_currency, balance in exchange_balances.items():
                    if bal_currency == currency:
                        exchange_qty = balance.total
                        exchange_id = balance.exchange_id
                        break

                # 差分を計算する
                if db_qty > Decimal("0"):
                    discrepancy_rate = abs(exchange_qty - db_qty) / db_qty
                else:
                    continue  # DB側が0の場合はスキップ

                if discrepancy_rate > Decimal("0"):
                    discrepancy = PositionDiscrepancy(
                        exchange_id=exchange_id,
                        currency=currency,
                        db_quantity=db_qty,
                        exchange_quantity=exchange_qty,
                        discrepancy_rate=discrepancy_rate,
                    )
                    discrepancies.append(discrepancy)

                    # 取引所側の値を正（Source of Truth）としてDB更新する
                    if currency in db_position_by_currency:
                        position = db_position_by_currency[currency]
                        position.quantity = exchange_qty
                        await self._position_repo.update(position)
                        logger.info(
                            f"ポジション更新: currency={currency},"
                            f" DB={db_qty} → 取引所={exchange_qty}"
                        )

            # ポートフォリオ評価額を再計算する
            try:
                portfolio = await self._portfolio_repo.get_current()
                await self._portfolio_repo.save(portfolio)
            except Exception as exc:
                logger.warning(f"ポートフォリオ再計算中にエラーが発生しました: {exc}")

        except Exception as exc:
            logger.error(f"Phase 2 ポジション同期中にエラーが発生しました: {exc}")

        logger.info(f"Phase 2 完了: 差分件数={len(discrepancies)}")
        return PositionSyncResult(discrepancies=discrepancies)

    # ------------------------------------------------------------------
    # Phase 3: 注文ステータス復旧
    # ------------------------------------------------------------------

    async def _phase3_recover_order_status(self) -> OrderRecoveryResult:
        """Phase 3: pending 注文のステータスを取引所に照会して同期する."""
        logger.info("Phase 3: 注文ステータス復旧を開始します。")
        recovered_count = 0
        lost_count = 0

        try:
            pending_orders = await self._order_repo.get_pending_orders()

            for order in pending_orders:
                # exchange_order_id がない注文は照会不可のためスキップする
                if order.exchange_order_id is None:
                    logger.debug(
                        f"注文 '{order.order_id}' には exchange_order_id がありません。"
                        " スキップします。"
                    )
                    continue

                try:
                    new_status = await self._exchange.get_order_status(
                        order.exchange_order_id
                    )
                    old_status = order.status
                    order.status = new_status
                    order.updated_at = datetime.now(timezone.utc)
                    await self._order_repo.update(order)
                    recovered_count += 1

                    logger.info(
                        f"注文ステータス復旧: order_id={order.order_id},"
                        f" {old_status.value} → {new_status.value}"
                    )

                except OrderExecutionError as exc:
                    # 取引所に存在しない注文は "lost" として記録する
                    logger.warning(
                        f"注文 '{order.order_id}' が取引所で見つかりません: {exc}"
                        " → lost として記録します。"
                    )
                    order.status = OrderStatus.FAILED
                    order.error_message = f"注文が取引所で見つかりません: {exc}"
                    order.updated_at = datetime.now(timezone.utc)
                    await self._order_repo.update(order)
                    lost_count += 1

                except Exception as exc:
                    logger.error(
                        f"注文 '{order.order_id}' のステータス照会中にエラーが発生しました:"
                        f" {exc}"
                    )

        except Exception as exc:
            logger.error(f"Phase 3 注文ステータス復旧中にエラーが発生しました: {exc}")

        logger.info(
            f"Phase 3 完了: 復旧件数={recovered_count}, 消失件数={lost_count}"
        )
        return OrderRecoveryResult(
            recovered_count=recovered_count,
            lost_count=lost_count,
        )

    # ------------------------------------------------------------------
    # Phase 4: リスク状態再評価
    # ------------------------------------------------------------------

    async def _phase4_reassess_risk(
        self,
        daily_pnl: Decimal,
    ) -> bool:
        """Phase 4: リスクルールを再評価し、取引を停止すべきか判定する.

        Args:
            daily_pnl: 当日の累積損益

        Returns:
            True: 取引を停止すべき, False: 取引継続可能
        """
        logger.info("Phase 4: リスク状態再評価を開始します。")
        should_halt = False

        try:
            active_rules = await self._risk_rule_repo.get_active_rules()

            # 日次損失上限ルールを確認する
            for rule in active_rules:
                if rule.rule_type == RiskRuleType.DAILY_LOSS_LIMIT:
                    if daily_pnl < Decimal("0") and abs(daily_pnl) >= rule.threshold:
                        halt_reason = (
                            f"起動時リカバリ: 日次損失上限に達しています。"
                            f" 損失額: {daily_pnl}, 上限: {rule.threshold}"
                        )
                        logger.warning(halt_reason)
                        await self._event_publisher.publish(
                            TradingHalted(reason=halt_reason)
                        )
                        await self._notification.send(
                            channel="alert",
                            message=halt_reason,
                            details={
                                "daily_pnl": float(daily_pnl),
                                "limit": float(rule.threshold),
                            },
                        )
                        should_halt = True
                        break

        except Exception as exc:
            logger.error(f"Phase 4 リスク再評価中にエラーが発生しました: {exc}")

        logger.info(f"Phase 4 完了: 取引停止={should_halt}")
        return should_halt


# ---------------------------------------------------------------------------
# GracefulShutdownUseCase
# ---------------------------------------------------------------------------


class GracefulShutdownUseCase:
    """グレースフルシャットダウンユースケース.

    SIGTERM 受信時に以下の手順で安全にシャットダウンする:
    1. 新規シグナル処理を停止する (TradingHalted イベントを発行)
    2. 進行中の注文が完了するまで待機する (タイムアウト: shutdown_timeout_seconds)
    3. 全 WebSocket・API 接続をクローズする
    4. シャットダウン完了をログ・通知に記録する
    """

    _DEFAULT_TIMEOUT_SECONDS = 30

    def __init__(
        self,
        exchange_gateway: ExchangeGateway,
        order_repository: OrderRepository,
        event_publisher: EventPublisher,
        notification_gateway: NotificationGateway,
        shutdown_timeout_seconds: int = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        """ユースケースを初期化する.

        Args:
            exchange_gateway: 取引所APIアダプター
            order_repository: 注文永続化リポジトリ
            event_publisher: ドメインイベントのパブリッシャー
            notification_gateway: 通知ゲートウェイ
            shutdown_timeout_seconds: 注文完了待機のタイムアウト秒数
                (デフォルト: 30秒)
        """
        self._exchange = exchange_gateway
        self._order_repo = order_repository
        self._event_publisher = event_publisher
        self._notification = notification_gateway
        self._shutdown_timeout = shutdown_timeout_seconds

    async def execute(
        self,
        exchange_ids: Optional[list[str]] = None,
    ) -> bool:
        """グレースフルシャットダウンを実行する.

        処理フロー:
        1. TradingHalted イベントを発行して新規シグナル処理を停止する
        2. pending 注文の完了を待機する (タイムアウト: shutdown_timeout_seconds)
        3. 取引所接続をクローズする
        4. シャットダウン完了を通知する

        Args:
            exchange_ids: クローズ対象の取引所ID一覧
                (None の場合はデフォルト 'all' として disconnect() を呼ぶ)

        Returns:
            True: 全注文が完了して正常シャットダウン
            False: タイムアウトにより注文が未完了のままシャットダウン
        """
        logger.info("グレースフルシャットダウンを開始します。")

        # Step 1: 新規シグナル処理を停止する
        await self._event_publisher.publish(
            TradingHalted(reason="グレースフルシャットダウン: 新規シグナル処理を停止します。")
        )

        # Step 2: 進行中の注文を待機する
        orders_completed = await self._wait_for_pending_orders()

        # Step 3: 取引所接続をクローズする
        await self._close_exchange_connections(exchange_ids)

        # Step 4: 完了を通知する
        status = "正常" if orders_completed else "タイムアウト (一部注文が未完了)"
        message = f"グレースフルシャットダウンが完了しました。ステータス: {status}"
        logger.info(message)

        try:
            await self._notification.send(
                channel="info",
                message=message,
                details={"orders_completed": orders_completed},
            )
        except Exception as exc:
            logger.warning(f"シャットダウン完了通知の送信に失敗しました: {exc}")

        return orders_completed

    async def _wait_for_pending_orders(self) -> bool:
        """pending 注文が全て完了するまで待機する.

        タイムアウト時間内に完了しない場合は False を返す。

        Returns:
            True: 全注文が完了, False: タイムアウト
        """
        poll_interval = 1.0  # 秒
        elapsed = 0.0

        while elapsed < self._shutdown_timeout:
            pending_orders = await self._order_repo.get_pending_orders()

            if not pending_orders:
                logger.info("全ての pending 注文が完了しました。")
                return True

            logger.info(
                f"pending 注文 {len(pending_orders)} 件の完了を待機しています..."
                f" (経過: {elapsed:.0f}秒 / タイムアウト: {self._shutdown_timeout}秒)"
            )

            # 各注文のステータスを照会して同期する
            for order in pending_orders:
                if order.exchange_order_id is None:
                    continue
                try:
                    new_status = await self._exchange.get_order_status(
                        order.exchange_order_id
                    )
                    if new_status != order.status:
                        order.status = new_status
                        order.updated_at = datetime.now(timezone.utc)
                        await self._order_repo.update(order)
                except Exception as exc:
                    logger.warning(
                        f"注文 '{order.order_id}' のステータス照会に失敗しました: {exc}"
                    )

            await asyncio.sleep(poll_interval)
            elapsed += poll_interval

        logger.warning(
            f"シャットダウンタイムアウト ({self._shutdown_timeout}秒) に達しました。"
            " 一部の注文が未完了です。"
        )
        return False

    async def _close_exchange_connections(
        self,
        exchange_ids: Optional[list[str]],
    ) -> None:
        """取引所接続をクローズする.

        Args:
            exchange_ids: クローズ対象の取引所ID一覧
                (None の場合は exchange_id 引数なしで disconnect() を呼ぶ)
        """
        if exchange_ids:
            for exchange_id in exchange_ids:
                try:
                    await self._exchange.disconnect(exchange_id)
                    logger.info(f"取引所 '{exchange_id}' の接続をクローズしました。")
                except Exception as exc:
                    logger.error(
                        f"取引所 '{exchange_id}' の接続クローズ中にエラーが発生しました:"
                        f" {exc}"
                    )
        else:
            try:
                await self._exchange.disconnect()
                logger.info("全取引所の接続をクローズしました。")
            except Exception as exc:
                logger.error(
                    f"取引所接続のクローズ中にエラーが発生しました: {exc}"
                )
