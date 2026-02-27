"""ManageOrdersUseCase - 注文管理ユースケース (タスク 14.1〜14.4).

このユースケースは以下の責務を持つ:
- シグナルから注文を生成し、リスクチェック後に取引所へ送信する (べき等性保証)
- 注文ステータスを同期し、期限切れ注文をキャンセルし、並行シグナルを制御する
- 注文約定時にポジションと残高を排他的に更新する
- ネットワークタイムアウト時に注文ステータスを照会・同期する
"""
import asyncio
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Protocol

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.order import Order, Trade
from src.domain.entities.portfolio import Position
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

logger = logging.getLogger(__name__)


class RiskEvaluator(Protocol):
    """リスク評価インターフェース (UseCase間の依存を避けるためのProtocol)."""

    async def evaluate(self, proposed_order: Order, daily_pnl: Decimal = Decimal("0")) -> object:
        """注文に対してリスク評価を行う."""
        ...


class ManageOrdersUseCase:
    """注文管理ユースケース.

    シグナルに基づく注文の発行・管理を、べき等性・排他制御を含めて担う。
    """

    #: 同時処理可能なシグナルの最大数
    MAX_CONCURRENT_ORDERS: int = 5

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
        # ポジション・残高更新の排他制御用ロック
        self._position_lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # place_order: シグナルから注文を生成し、リスクチェック後に送信する
    # ------------------------------------------------------------------

    async def place_order(self, signal: Signal) -> Order:
        """シグナルから注文を生成し、リスクチェック後に取引所へ送信する.

        べき等性を保証するため、同じシグナルIDの注文が既に存在する場合は
        既存の注文を返す。FAILEDステータスの注文は再試行対象とする。

        処理フロー:
        1. Signal から Order エンティティを構築する
        2. 同一シグナルIDの注文が既に存在するか確認する (べき等性)
        3. RiskEvaluator.evaluate(order) でリスクチェックを行う
        4. リスク違反時: 注文を FAILED ステータスで返す
        5. 承認時: ExchangeGateway.place_order(order) で注文を送信する
        6. OrderRepository.save(order) で保存する
        7. EventPublisher.publish(OrderPlaced) でイベントを発行する
        8. エラー時: ログ記録、注文を FAILED ステータスで保存する

        Args:
            signal: 処理対象のシグナル

        Returns:
            生成・送信された注文エンティティ
        """
        now = datetime.now(timezone.utc)

        # 2. べき等性チェック: 同一シグナルIDの非FAILED注文が既に存在するか確認する
        existing_orders = await self._order_repo.get_orders_by_signal(signal.signal_id)
        non_failed_orders = [
            o for o in existing_orders
            if o.status != OrderStatus.FAILED
        ]
        if non_failed_orders:
            logger.info(
                f"シグナル '{signal.signal_id}' の注文が既に存在します。"
                f" 既存注文 '{non_failed_orders[0].order_id}' を返します。"
            )
            return non_failed_orders[0]

        # 1. Signal から Order エンティティを構築する
        order = self._build_order_from_signal(signal, now)

        # 3. リスクチェックを行う
        risk_result = await self._risk_evaluator.evaluate(order)

        # 4. リスク違反時は注文を拒否する
        if not risk_result.is_approved:
            reasons = ", ".join(risk_result.rejection_reasons)
            logger.warning(
                f"注文 '{order.order_id}' がリスクチェックで拒否されました。理由: {reasons}"
            )
            order.status = OrderStatus.FAILED
            order.error_message = f"リスクチェック拒否: {reasons}"
            return order

        # 5. 取引所へ注文を送信する
        try:
            placed_order = await self._exchange.place_order(order)
        except Exception as exc:
            logger.error(
                f"注文 '{order.order_id}' の送信中にエラーが発生しました: {exc}"
            )
            order.status = OrderStatus.FAILED
            order.error_message = str(exc)
            order.updated_at = datetime.now(timezone.utc)

            # 保存してからエラーイベントを発行する
            await self._order_repo.save(order)
            await self._event_publisher.publish(OrderFailed(order=order, error=str(exc)))
            return order

        # 6. リポジトリに保存する
        await self._order_repo.save(placed_order)

        # 7. OrderPlaced イベントを発行する
        await self._event_publisher.publish(OrderPlaced(order=placed_order))

        logger.info(
            f"注文 '{placed_order.order_id}' を取引所へ送信しました。"
            f" シグナルID: {signal.signal_id},"
            f" ステータス: {placed_order.status.value}"
        )

        return placed_order

    def _build_order_from_signal(self, signal: Signal, now: datetime) -> Order:
        """シグナルから注文エンティティを構築する.

        Args:
            signal: 元となるシグナル
            now: 現在日時

        Returns:
            構築された注文エンティティ
        """
        side = (
            OrderSide.BUY if signal.signal_type == SignalType.BUY
            else OrderSide.SELL
        )
        return Order(
            order_id=str(uuid.uuid4()),
            exchange_order_id=None,
            currency_pair=signal.currency_pair,
            order_type=OrderType.MARKET,
            side=side,
            quantity=signal.recommended_quantity,
            price=None,
            stop_price=None,
            status=OrderStatus.PENDING,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=signal.signal_id,
            exchange_id=signal.currency_pair.exchange_id,
            created_at=now,
            updated_at=now,
            error_message=None,
            cancel_condition=None,
        )

    # ------------------------------------------------------------------
    # sync_order_status: 注文ステータスを同期する
    # ------------------------------------------------------------------

    async def sync_order_status(self, order_id: str) -> Order:
        """取引所から注文ステータスを取得し、ローカルと同期する.

        処理フロー:
        1. OrderRepository から注文を取得する
        2. ExchangeGateway.get_order_status() でステータスを照会する
        3. ステータスが変更された場合のみ OrderRepository.update() で更新する
        4. 約定時: OrderFilled イベントを発行する
        5. 更新された Order を返す

        Args:
            order_id: 照会対象の注文ID

        Returns:
            同期後の注文エンティティ

        Raises:
            ValueError: 注文IDが見つからない場合
        """
        order = await self._order_repo.get_by_id(order_id)
        if order is None:
            raise ValueError(f"注文 '{order_id}' が見つかりません。")

        # exchange_order_id がない場合は照会できない (送信前にタイムアウトした可能性)
        if order.exchange_order_id is None:
            logger.debug(
                f"注文 '{order_id}' には exchange_order_id がありません。照会をスキップします。"
            )
            return order

        # 取引所からステータスを取得する
        new_status = await self._exchange.get_order_status(order.exchange_order_id)

        # ステータスに変更がない場合はそのまま返す
        if new_status == order.status:
            return order

        # ステータスを更新する
        old_status = order.status
        order.status = new_status
        order.updated_at = datetime.now(timezone.utc)
        await self._order_repo.update(order)

        logger.info(
            f"注文 '{order_id}' のステータスを更新しました:"
            f" {old_status.value} -> {new_status.value}"
        )

        # 約定時は OrderFilled イベントを発行する
        if new_status == OrderStatus.FILLED:
            await self._event_publisher.publish(OrderFilled(order=order))

        return order

    # ------------------------------------------------------------------
    # cancel_expired_orders: 期限切れ注文をキャンセルする
    # ------------------------------------------------------------------

    async def cancel_expired_orders(self) -> list[Order]:
        """期限切れ条件を満たす未約定注文をキャンセルする.

        処理フロー:
        1. OrderRepository.get_pending_orders() で未約定注文を取得する
        2. 各注文の CancelCondition を評価する
        3. 条件を満たす注文を ExchangeGateway.cancel_order() でキャンセルする
        4. ステータスを CANCELLED に更新し、OrderCancelled イベントを発行する

        Returns:
            キャンセルされた注文のリスト
        """
        now = datetime.now(timezone.utc)
        pending_orders = await self._order_repo.get_pending_orders()
        cancelled_orders: list[Order] = []

        for order in pending_orders:
            # キャンセル条件が設定されていない注文はスキップする
            if order.cancel_condition is None:
                continue

            # キャンセル条件を評価する
            elapsed = now - order.created_at
            # 現在価格は reference_price を利用 (取得コストを省くため)
            current_price = (
                order.cancel_condition.reference_price
                if order.cancel_condition.reference_price is not None
                else (order.price if order.price is not None else Decimal("0"))
            )

            if not order.cancel_condition.is_met(current_price, elapsed):
                continue

            # exchange_order_id がない場合はローカルのみキャンセルする
            if order.exchange_order_id is not None:
                try:
                    await self._exchange.cancel_order(order.exchange_order_id)
                except Exception as exc:
                    logger.error(
                        f"注文 '{order.order_id}' のキャンセル中にエラーが発生しました: {exc}"
                    )
                    continue

            # ステータスを CANCELLED に更新する
            order.status = OrderStatus.CANCELLED
            order.updated_at = datetime.now(timezone.utc)
            await self._order_repo.update(order)

            # OrderCancelled イベントを発行する
            await self._event_publisher.publish(
                OrderCancelled(order=order, reason="キャンセル条件を充足しました。")
            )

            cancelled_orders.append(order)
            logger.info(f"注文 '{order.order_id}' をキャンセルしました。")

        return cancelled_orders

    # ------------------------------------------------------------------
    # process_concurrent_signals: 並行シグナルを制御する
    # ------------------------------------------------------------------

    async def process_concurrent_signals(self, signals: list[Signal]) -> list[Order]:
        """複数のシグナルを優先度順に、同時処理上限を守りながら処理する.

        処理フロー:
        1. シグナルを信頼度 (confidence) の降順でソートする
        2. MAX_CONCURRENT_ORDERS の上限内でシグナルを選択する
        3. 各シグナルに対して place_order() を順次実行する

        Args:
            signals: 処理対象のシグナルリスト

        Returns:
            処理された注文のリスト
        """
        # 信頼度の降順でソートする
        sorted_signals = sorted(signals, key=lambda s: s.confidence, reverse=True)

        # 上限内に絞る
        limited_signals = sorted_signals[:self.MAX_CONCURRENT_ORDERS]

        orders: list[Order] = []
        for signal in limited_signals:
            order = await self.place_order(signal)
            orders.append(order)

        return orders

    # ------------------------------------------------------------------
    # handle_order_filled: 約定時にポジションと残高を排他的に更新する
    # ------------------------------------------------------------------

    async def handle_order_filled(self, order: Order, trade: Trade) -> None:
        """注文約定時にポジションと残高を排他的に更新する.

        asyncio.Lock を使用して、並行する約定処理が競合しないよう制御する。

        処理フロー:
        1. _position_lock を取得する (排他制御)
        2. 既存のポジションを取得する
        3. ポジションが存在する場合は更新、存在しない場合は新規作成する
        4. ポートフォリオの残高を更新する
        5. ロックを解放する

        Args:
            order: 約定した注文
            trade: 約定情報
        """
        async with self._position_lock:
            await self._update_position(order, trade)
            await self._update_portfolio(order, trade)

    async def _update_position(self, order: Order, trade: Trade) -> None:
        """ポジションを更新する.

        Args:
            order: 約定した注文
            trade: 約定情報
        """
        existing_positions = await self._position_repo.get_by_pair(order.currency_pair)

        # 同じ取引所の既存ポジションを検索する
        matching_positions = [
            p for p in existing_positions
            if p.exchange_id == order.exchange_id
        ]

        if matching_positions:
            # 既存ポジションを更新する
            position = matching_positions[0]
            position.quantity += trade.quantity
            # 加重平均取得価格を算出する
            total_cost = (
                position.entry_price * (position.quantity - trade.quantity)
                + trade.price * trade.quantity
            )
            if position.quantity > 0:
                position.entry_price = total_cost / position.quantity
            position.current_price = trade.price
            position.unrealized_pnl = position.calculate_pnl(trade.price)
            await self._position_repo.update(position)

            logger.debug(
                f"ポジション '{position.position_id}' を更新しました:"
                f" 数量={position.quantity}, 取得価格={position.entry_price}"
            )
        else:
            # 新規ポジションを作成する
            side = "LONG" if order.side == OrderSide.BUY else "SHORT"
            now = datetime.now(timezone.utc)
            new_position = Position(
                position_id=str(uuid.uuid4()),
                currency_pair=order.currency_pair,
                exchange_id=order.exchange_id,
                side=side,
                quantity=trade.quantity,
                entry_price=trade.price,
                current_price=trade.price,
                unrealized_pnl=Decimal("0"),
                stop_loss_price=None,
                opened_at=now,
            )
            await self._position_repo.save(new_position)

            logger.debug(
                f"新規ポジション '{new_position.position_id}' を作成しました:"
                f" 通貨ペア={order.currency_pair.symbol},"
                f" 数量={trade.quantity},"
                f" 取得価格={trade.price}"
            )

    async def _update_portfolio(self, order: Order, trade: Trade) -> None:
        """ポートフォリオの残高を更新する.

        Args:
            order: 約定した注文
            trade: 約定情報
        """
        try:
            portfolio = await self._portfolio_repo.get_current()
            await self._portfolio_repo.save(portfolio)
        except Exception as exc:
            logger.error(f"ポートフォリオ更新中にエラーが発生しました: {exc}")

    # ------------------------------------------------------------------
    # recover_from_timeout: ネットワークタイムアウト時のリカバリ
    # ------------------------------------------------------------------

    async def recover_from_timeout(self) -> list[Order]:
        """ネットワークタイムアウト後に未決の注文ステータスを照会・同期する.

        処理フロー:
        1. OrderRepository.get_pending_orders() で未決注文を取得する
        2. exchange_order_id を持つ注文のみ照会対象とする
        3. 各注文に対して ExchangeGateway.get_order_status() でステータスを照会する
        4. ステータスが変更された場合は OrderRepository.update() で更新する
        5. 照会エラーは個別にログ記録し、処理を継続する

        Returns:
            ステータスが更新された注文のリスト
        """
        pending_orders = await self._order_repo.get_pending_orders()
        recovered_orders: list[Order] = []

        for order in pending_orders:
            # exchange_order_id がない注文は照会できないためスキップする
            if order.exchange_order_id is None:
                logger.debug(
                    f"注文 '{order.order_id}' には exchange_order_id がありません。"
                    f" リカバリをスキップします。"
                )
                continue

            try:
                new_status = await self._exchange.get_order_status(order.exchange_order_id)

                if new_status != order.status:
                    old_status = order.status
                    order.status = new_status
                    order.updated_at = datetime.now(timezone.utc)
                    await self._order_repo.update(order)

                    logger.info(
                        f"リカバリ: 注文 '{order.order_id}' のステータスを更新しました:"
                        f" {old_status.value} -> {new_status.value}"
                    )
                    recovered_orders.append(order)

                    # 約定していた場合は OrderFilled イベントを発行する
                    if new_status == OrderStatus.FILLED:
                        await self._event_publisher.publish(OrderFilled(order=order))

            except Exception as exc:
                logger.error(
                    f"注文 '{order.order_id}' のリカバリ照会中にエラーが発生しました: {exc}"
                )
                # 個別エラーは記録するが、処理は継続する

        return recovered_orders
