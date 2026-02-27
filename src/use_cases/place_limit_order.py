"""PlaceLimitOrderUseCase - 指値注文・逆指値注文生成ユースケース (タスク 26.2).

このユースケースは以下の責務を持つ:
- 指値注文（LIMIT order）を生成し、リスクチェック後に取引所へ送信する
- 逆指値注文（STOP_LIMIT order）を生成し、リスクチェック後に取引所へ送信する
- 自動キャンセル条件（CancelCondition）を注文に付与する
"""
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Protocol

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.order import CancelCondition, Order
from src.domain.events.domain_events import OrderFailed, OrderPlaced
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.notification_gateway import NotificationGateway
from src.use_cases.interfaces.repositories import (
    OrderRepository,
    PortfolioRepository,
    PositionRepository,
)

logger = logging.getLogger(__name__)


class RiskEvaluator(Protocol):
    """リスク評価インターフェース."""

    async def evaluate(self, proposed_order: Order, daily_pnl: Decimal = Decimal("0")) -> object:
        """注文に対してリスク評価を行う."""
        ...


class PlaceLimitOrderUseCase:
    """指値注文・逆指値注文を生成して取引所へ送信するユースケース.

    ManageOrdersUseCase が成行注文（MARKET）を専門に扱うのに対し、
    本ユースケースは指値注文（LIMIT）および逆指値注文（STOP_LIMIT）を専門に扱う。
    """

    def __init__(
        self,
        exchange_gateway: ExchangeGateway,
        order_repository: OrderRepository,
        risk_evaluator: RiskEvaluator,
        event_publisher: EventPublisher,
        notification_gateway: NotificationGateway,
        position_repository: PositionRepository,
        portfolio_repository: PortfolioRepository,
    ) -> None:
        """ユースケースを初期化する.

        Args:
            exchange_gateway: 取引所APIアダプター
            order_repository: 注文永続化リポジトリ
            risk_evaluator: リスク評価インターフェース
            event_publisher: ドメインイベントのパブリッシャー
            notification_gateway: 通知ゲートウェイ
            position_repository: ポジション永続化リポジトリ
            portfolio_repository: ポートフォリオ永続化リポジトリ
        """
        self._exchange = exchange_gateway
        self._order_repo = order_repository
        self._risk_evaluator = risk_evaluator
        self._event_publisher = event_publisher
        self._notification = notification_gateway
        self._position_repo = position_repository
        self._portfolio_repo = portfolio_repository

    # ------------------------------------------------------------------
    # place_limit_order: 指値注文を生成して送信する
    # ------------------------------------------------------------------

    async def place_limit_order(
        self,
        currency_pair: CurrencyPair,
        side: OrderSide,
        quantity: Decimal,
        limit_price: Decimal,
        cancel_condition: Optional[CancelCondition] = None,
        signal_id: Optional[str] = None,
    ) -> Order:
        """指値注文（LIMIT）を生成し、リスクチェック後に取引所へ送信する.

        処理フロー:
        1. Order エンティティを構築する（order_type=LIMIT）
        2. RiskEvaluator でリスクチェックを行う
        3. リスク違反時: FAILED ステータスの注文を返す
        4. 承認時: ExchangeGateway.place_order() で送信する
        5. OrderRepository.save() で保存する
        6. OrderPlaced イベントを発行する

        Args:
            currency_pair: 取引対象の通貨ペア
            side: 売買方向（BUY / SELL）
            quantity: 注文数量
            limit_price: 指値価格
            cancel_condition: 自動キャンセル条件（省略可）
            signal_id: 元シグナルのID（省略可）

        Returns:
            生成・送信された注文エンティティ
        """
        now = datetime.now(timezone.utc)

        order = Order(
            order_id=str(uuid.uuid4()),
            exchange_order_id=None,
            currency_pair=currency_pair,
            order_type=OrderType.LIMIT,
            side=side,
            quantity=quantity,
            price=limit_price,
            stop_price=None,
            status=OrderStatus.PENDING,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=signal_id,
            exchange_id=currency_pair.exchange_id,
            created_at=now,
            updated_at=now,
            error_message=None,
            cancel_condition=cancel_condition,
        )

        return await self._submit_order(order)

    # ------------------------------------------------------------------
    # place_stop_limit_order: 逆指値注文を生成して送信する
    # ------------------------------------------------------------------

    async def place_stop_limit_order(
        self,
        currency_pair: CurrencyPair,
        side: OrderSide,
        quantity: Decimal,
        stop_price: Decimal,
        limit_price: Decimal,
        cancel_condition: Optional[CancelCondition] = None,
        signal_id: Optional[str] = None,
    ) -> Order:
        """逆指値注文（STOP_LIMIT）を生成し、リスクチェック後に取引所へ送信する.

        処理フロー:
        1. Order エンティティを構築する（order_type=STOP_LIMIT）
        2. RiskEvaluator でリスクチェックを行う
        3. リスク違反時: FAILED ステータスの注文を返す
        4. 承認時: ExchangeGateway.place_order() で送信する
        5. OrderRepository.save() で保存する
        6. OrderPlaced イベントを発行する

        Args:
            currency_pair: 取引対象の通貨ペア
            side: 売買方向（BUY / SELL）
            quantity: 注文数量
            stop_price: トリガー価格（逆指値価格）
            limit_price: 指値価格（トリガー後の執行価格上限/下限）
            cancel_condition: 自動キャンセル条件（省略可）
            signal_id: 元シグナルのID（省略可）

        Returns:
            生成・送信された注文エンティティ
        """
        now = datetime.now(timezone.utc)

        order = Order(
            order_id=str(uuid.uuid4()),
            exchange_order_id=None,
            currency_pair=currency_pair,
            order_type=OrderType.STOP_LIMIT,
            side=side,
            quantity=quantity,
            price=limit_price,
            stop_price=stop_price,
            status=OrderStatus.PENDING,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=signal_id,
            exchange_id=currency_pair.exchange_id,
            created_at=now,
            updated_at=now,
            error_message=None,
            cancel_condition=cancel_condition,
        )

        return await self._submit_order(order)

    # ------------------------------------------------------------------
    # 内部メソッド
    # ------------------------------------------------------------------

    async def _submit_order(self, order: Order) -> Order:
        """注文のリスクチェックと取引所への送信を共通処理する.

        Args:
            order: 送信対象の注文エンティティ

        Returns:
            送信された注文エンティティ（リスク違反時は FAILED）
        """
        # リスクチェックを行う
        risk_result = await self._risk_evaluator.evaluate(order)

        if not risk_result.is_approved:
            reasons = ", ".join(risk_result.rejection_reasons)
            logger.warning(
                f"注文 '{order.order_id}' がリスクチェックで拒否されました。理由: {reasons}"
            )
            order.status = OrderStatus.FAILED
            order.error_message = f"リスクチェック拒否: {reasons}"
            return order

        # 取引所へ注文を送信する
        try:
            placed_order = await self._exchange.place_order(order)
        except Exception as exc:
            logger.error(
                f"注文 '{order.order_id}' の送信中にエラーが発生しました: {exc}"
            )
            order.status = OrderStatus.FAILED
            order.error_message = str(exc)
            order.updated_at = datetime.now(timezone.utc)
            await self._order_repo.save(order)
            await self._event_publisher.publish(OrderFailed(order=order, error=str(exc)))
            return order

        # リポジトリに保存する
        await self._order_repo.save(placed_order)

        # OrderPlaced イベントを発行する
        await self._event_publisher.publish(OrderPlaced(order=placed_order))

        logger.info(
            f"注文 '{placed_order.order_id}' を取引所へ送信しました。"
            f" タイプ: {placed_order.order_type.value},"
            f" サイド: {placed_order.side.value},"
            f" 価格: {placed_order.price},"
            f" ステータス: {placed_order.status.value}"
        )

        return placed_order
