"""EvaluateRiskUseCase - リスク管理ユースケース (タスク 13.1).

このユースケースは以下の責務を持つ:
- 注文実行前のリスクルール評価と注文拒否
- ストップロス価格監視と決済注文の自動生成
- 急激な価格変動 (フラッシュクラッシュ等) の異常検知
- 日次損失上限チェックと新規取引の自動停止
"""
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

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
from src.domain.value_objects.risk_types import AnomalyType, RiskRuleType, Severity
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import (
    OrderRepository,
    PortfolioRepository,
    PositionRepository,
    RiskRuleRepository,
)

logger = logging.getLogger(__name__)

# 異常検知の閾値
_ANOMALY_WARNING_THRESHOLD = Decimal("0.05")   # 5% 以上の変動で WARNING
_ANOMALY_CRITICAL_THRESHOLD = Decimal("0.10")  # 10% 以上の変動で CRITICAL


class EvaluateRiskUseCase:
    """リスク管理ユースケース.

    注文実行前のリスク評価、ストップロス監視、異常検知を担う。
    """

    def __init__(
        self,
        risk_rule_repository: RiskRuleRepository,
        position_repository: PositionRepository,
        order_repository: OrderRepository,
        portfolio_repository: PortfolioRepository,
        event_publisher: EventPublisher,
        notification_gateway: NotificationGateway,
    ) -> None:
        """ユースケースを初期化する.

        Args:
            risk_rule_repository: リスクルールの参照リポジトリ
            position_repository: ポジションの参照リポジトリ
            order_repository: 注文の参照リポジトリ
            portfolio_repository: ポートフォリオの参照リポジトリ
            event_publisher: ドメインイベントのパブリッシャー
            notification_gateway: アラート通知ゲートウェイ
        """
        self._risk_rule_repo = risk_rule_repository
        self._position_repo = position_repository
        self._order_repo = order_repository
        self._portfolio_repo = portfolio_repository
        self._event_publisher = event_publisher
        self._notification_gateway = notification_gateway

    # ------------------------------------------------------------------
    # evaluate: 注文実行前のリスクルール評価
    # ------------------------------------------------------------------

    async def evaluate(
        self,
        proposed_order: Order,
        daily_pnl: Decimal = Decimal("0"),
    ) -> RiskEvaluationResult:
        """提案された注文に対してリスクルールを評価する.

        処理フロー:
        1. RiskRuleRepository からアクティブなルールを取得する
        2. RiskContext を構築する (現在ポジション、保留注文、日次PnL、総資産等)
        3. 各ルールに対して rule.evaluate(context) を実行する
        4. 一つでも違反があれば is_approved = False とする
        5. 違反ルール・拒否理由を集約して返す

        Args:
            proposed_order: 評価対象の提案注文
            daily_pnl: 当日の累積損益 (デフォルト 0)

        Returns:
            RiskEvaluationResult: 評価結果
        """
        # 1. アクティブなルールを取得する
        active_rules = await self._risk_rule_repo.get_active_rules()

        # 2. RiskContext を構築する
        positions = await self._position_repo.get_open_positions()
        pending_orders = await self._order_repo.get_pending_orders()
        portfolio = await self._portfolio_repo.get_current()
        total_equity = portfolio.total_equity()

        current_prices: dict[CurrencyPair, Decimal] = {}
        for position in positions:
            current_prices[position.currency_pair] = position.current_price

        context = RiskContext(
            current_positions=positions,
            pending_orders=pending_orders,
            daily_pnl=daily_pnl,
            total_equity=total_equity,
            proposed_order=proposed_order,
            current_prices=current_prices,
        )

        # 3. 各ルールを評価する
        all_violated_rules: list[RiskRule] = []
        all_rejection_reasons: list[str] = []
        all_warnings: list[str] = []

        for rule in active_rules:
            result = rule.evaluate(context)
            if not result.is_approved:
                all_violated_rules.extend(result.violated_rules)
                all_rejection_reasons.extend(result.rejection_reasons)
            all_warnings.extend(result.warnings)

        # 4. 最終的な評価結果を構築して返す
        is_approved = len(all_violated_rules) == 0

        if not is_approved:
            logger.warning(
                f"注文 '{proposed_order.order_id}' がリスクチェックで拒否されました。"
                f" 違反ルール数: {len(all_violated_rules)},"
                f" 理由: {all_rejection_reasons}"
            )

        return RiskEvaluationResult(
            is_approved=is_approved,
            violated_rules=all_violated_rules,
            rejection_reasons=all_rejection_reasons,
            warnings=all_warnings,
        )

    # ------------------------------------------------------------------
    # monitor_stop_loss: ストップロス監視と決済注文生成
    # ------------------------------------------------------------------

    async def monitor_stop_loss(
        self,
        positions: list[Position],
        prices: dict[CurrencyPair, Decimal],
    ) -> list[Order]:
        """ポジションのストップロスを監視し、条件達成時に決済注文を生成する.

        処理フロー:
        1. 各ポジションの現在価格を確認する
        2. ストップロス価格への到達を判定する
        3. 到達したポジションに対して決済注文 (SELL) を生成する
        4. StopLossTriggered イベントを発行する

        Args:
            positions: 監視対象のポジションリスト
            prices: 通貨ペアごとの現在価格マッピング

        Returns:
            生成された決済注文のリスト
        """
        triggered_orders: list[Order] = []
        now = datetime.now(timezone.utc)

        for position in positions:
            # ストップロス価格が未設定のポジションはスキップする
            if position.stop_loss_price is None:
                continue

            # 価格情報が存在しないポジションはスキップする
            current_price = prices.get(position.currency_pair)
            if current_price is None:
                logger.debug(
                    f"ポジション '{position.position_id}' の価格情報が存在しません。スキップします。"
                )
                continue

            # ストップロス条件を判定する (LONGポジション: 現在価格がストップロス価格を下回る)
            if current_price <= position.stop_loss_price:
                logger.info(
                    f"ストップロスが発動しました: position={position.position_id},"
                    f" stop_loss={position.stop_loss_price},"
                    f" current_price={current_price}"
                )

                # 決済注文を生成する
                close_order = Order(
                    order_id=str(uuid.uuid4()),
                    exchange_order_id=None,
                    currency_pair=position.currency_pair,
                    order_type=OrderType.MARKET,
                    side=OrderSide.SELL,
                    quantity=position.quantity,
                    price=None,
                    stop_price=None,
                    status=OrderStatus.PENDING,
                    filled_quantity=Decimal("0"),
                    average_fill_price=None,
                    signal_id=None,
                    exchange_id=position.exchange_id,
                    created_at=now,
                    updated_at=now,
                    error_message=None,
                    cancel_condition=None,
                )
                triggered_orders.append(close_order)

                # StopLossTriggered イベントを発行する
                event = StopLossTriggered(
                    position=position,
                    order=close_order,
                )
                await self._event_publisher.publish(event)

        return triggered_orders

    # ------------------------------------------------------------------
    # detect_anomaly: 異常検知
    # ------------------------------------------------------------------

    async def detect_anomaly(
        self,
        market_data: list[Tick],
    ) -> Optional[AnomalyDetection]:
        """市場データから異常を検知する.

        処理フロー:
        1. ティックが2件未満の場合は None を返す
        2. 直近ティックの価格変動率を算出する
        3. 閾値超過を判定する:
           - 10% 以上: CRITICAL (フラッシュクラッシュ)
           - 5% 以上 10% 未満: WARNING
        4. 異常検知時: AnomalyDetection エンティティを生成する
        5. AnomalyDetected イベントを発行する
        6. CRITICAL の場合: TradingHalted イベントも発行する
        7. 通知を送信する

        Args:
            market_data: 分析対象のティックリスト (時系列順推奨)

        Returns:
            AnomalyDetection: 異常が検知された場合、None の場合は正常
        """
        if len(market_data) < 2:
            return None

        # 最初と最後のティックで価格変動率を算出する
        first_tick = market_data[0]
        last_tick = market_data[-1]

        if first_tick.price == Decimal("0"):
            return None

        price_change_rate = abs(last_tick.price - first_tick.price) / first_tick.price

        # 閾値未満なら正常
        if price_change_rate < _ANOMALY_WARNING_THRESHOLD:
            return None

        # 重大度を判定する
        if price_change_rate >= _ANOMALY_CRITICAL_THRESHOLD:
            severity = Severity.CRITICAL
        else:
            severity = Severity.WARNING

        detected_at = datetime.now(timezone.utc)
        anomaly = AnomalyDetection(
            detection_type=AnomalyType.FLASH_CRASH,
            currency_pair=last_tick.currency_pair,
            detected_at=detected_at,
            severity=severity,
            details={
                "price_change_rate": float(price_change_rate),
                "first_price": float(first_tick.price),
                "last_price": float(last_tick.price),
            },
        )

        logger.warning(
            f"市場異常を検知しました: type={anomaly.detection_type.value},"
            f" pair={anomaly.currency_pair.symbol},"
            f" severity={severity.value},"
            f" price_change={price_change_rate:.2%}"
        )

        # AnomalyDetected イベントを発行する
        await self._event_publisher.publish(AnomalyDetected(anomaly=anomaly))

        # CRITICAL の場合は取引を停止する
        if anomaly.should_halt_trading():
            halt_reason = (
                f"市場異常検知 (フラッシュクラッシュ): 価格変動率 {price_change_rate:.2%}"
            )
            await self._event_publisher.publish(TradingHalted(reason=halt_reason))
            logger.critical(
                f"全自動取引を一時停止します: {halt_reason}"
            )

        # アラートを送信する
        alert_message = (
            f"[{severity.value.upper()}] 市場異常検知:"
            f" {anomaly.currency_pair.symbol}"
            f" 価格変動 {price_change_rate:.2%}"
        )
        await self._notification_gateway.send(
            channel="alert",
            message=alert_message,
            details=anomaly.details,
        )

        return anomaly

    # ------------------------------------------------------------------
    # check_daily_loss_limit: 日次損失上限チェック
    # ------------------------------------------------------------------

    async def check_daily_loss_limit(self, daily_pnl: Decimal) -> bool:
        """日次損失が上限に達しているか確認する.

        処理フロー:
        1. DAILY_LOSS_LIMIT タイプのアクティブなルールを取得する
        2. 当日の累積損益と比較する
        3. 上限到達時: DailyLossLimitReached イベントを発行し、通知を送信する
        4. True (取引可能) / False (停止) を返す

        Args:
            daily_pnl: 当日の累積損益 (マイナス値が損失)

        Returns:
            True: 取引継続可能, False: 上限到達により取引停止
        """
        active_rules = await self._risk_rule_repo.get_active_rules()

        # DAILY_LOSS_LIMIT ルールを抽出する
        daily_loss_rules = [
            rule for rule in active_rules
            if rule.rule_type == RiskRuleType.DAILY_LOSS_LIMIT
        ]

        if not daily_loss_rules:
            logger.debug("日次損失上限ルールが存在しません。取引を継続します。")
            return True

        # 各ルールと比較する
        for rule in daily_loss_rules:
            # 損失が上限に達しているか判定 (daily_pnl が負かつ絶対値が threshold 以上)
            if daily_pnl < Decimal("0") and abs(daily_pnl) >= rule.threshold:
                logger.warning(
                    f"日次損失上限に達しました: daily_pnl={daily_pnl},"
                    f" limit={rule.threshold}"
                )

                # DailyLossLimitReached イベントを発行する
                event = DailyLossLimitReached(
                    daily_pnl=daily_pnl,
                    limit=rule.threshold,
                )
                await self._event_publisher.publish(event)

                # 通知を送信する
                message = (
                    f"日次損失上限に達しました。新規取引を停止します。"
                    f" 損失額: {daily_pnl}, 上限: {rule.threshold}"
                )
                await self._notification_gateway.send(
                    channel="alert",
                    message=message,
                    details={"daily_pnl": float(daily_pnl), "limit": float(rule.threshold)},
                )

                return False

        return True
