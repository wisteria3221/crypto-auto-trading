"""ManagePortfolioUseCase - ポートフォリオ管理ユースケース (タスク 21.1).

このユースケースは以下の責務を持つ:
- 各取引所から残高を取得してポートフォリオを更新する (sync_balances)
- 約定情報に基づきポジション・残高・PnLRecord を更新する (update_on_trade)
- ポートフォリオのスナップショットを生成・保存する (take_snapshot)
- ROI・年率換算リターン・最大ドローダウンなどのパフォーマンス指標を算出する (calculate_performance)

設計書 4.6 ManagePortfolioUseCase に準拠する。
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.order import Trade
from src.domain.entities.portfolio import (
    PnLRecord,
    Portfolio,
    PortfolioSnapshot,
    Position,
    SnapshotPeriod,
)
from src.domain.value_objects.order_types import OrderSide
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.exchange_gateway import ExchangeGateway
from src.use_cases.interfaces.repositories import (
    MarketDataRepository,
    PortfolioRepository,
    PositionRepository,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# PerformanceMetrics 値オブジェクト
# ---------------------------------------------------------------------------


@dataclass
class PerformanceMetrics:
    """ポートフォリオのパフォーマンス指標.

    Attributes:
        roi: 投資収益率 (Return on Investment)
        annualized_return: 年率換算リターン
        max_drawdown: 最大ドローダウン (ピークからの最大下落率)
        pair_pnl_breakdown: 通貨ペア別の損益内訳 {symbol: pnl}
        period: 集計期間 (DAILY / WEEKLY / MONTHLY)
    """

    roi: Decimal
    annualized_return: Decimal
    max_drawdown: Decimal
    pair_pnl_breakdown: dict[str, Decimal]
    period: SnapshotPeriod


# ---------------------------------------------------------------------------
# ManagePortfolioUseCase
# ---------------------------------------------------------------------------


class ManagePortfolioUseCase:
    """ポートフォリオ管理ユースケース.

    保有資産の追跡とパフォーマンス可視化を行う。

    処理フロー (sync_balances):
    1. 各取引所から ExchangeGateway.fetch_balances() で残高を取得する
    2. PortfolioRepository からポートフォリオを取得する
    3. 残高を更新し、オープンポジションを取得して未実現損益を反映する
    4. 更新されたポートフォリオを保存して返す

    処理フロー (update_on_trade):
    1. 約定情報 (Trade) からポジションを更新する
    2. PnLRecord を生成して保存する

    処理フロー (take_snapshot):
    1. 現在のポートフォリオ状態を取得する
    2. PortfolioSnapshot を生成・保存する

    処理フロー (calculate_performance):
    1. PortfolioSnapshot 履歴から ROI・年率換算リターンを算出する
    2. 最大ドローダウンを算出する
    3. 通貨ペア別損益内訳を集計する
    """

    def __init__(
        self,
        exchange_gateway: ExchangeGateway,
        portfolio_repository: PortfolioRepository,
        position_repository: PositionRepository,
        market_data_repository: MarketDataRepository,
        event_publisher: EventPublisher,
    ) -> None:
        """ユースケースを初期化する.

        Args:
            exchange_gateway: 取引所API抽象インターフェース
            portfolio_repository: ポートフォリオ永続化リポジトリ
            position_repository: ポジション管理リポジトリ
            market_data_repository: 現在価格参照リポジトリ
            event_publisher: ドメインイベント発行インターフェース
        """
        self._exchange_gateway = exchange_gateway
        self._portfolio_repo = portfolio_repository
        self._position_repo = position_repository
        self._market_data_repo = market_data_repository
        self._event_publisher = event_publisher

    # ------------------------------------------------------------------
    # sync_balances
    # ------------------------------------------------------------------

    async def sync_balances(self) -> Portfolio:
        """各取引所から残高を取得してポートフォリオを更新する.

        取引所API から残高を取得して PortfolioRepository に保存する。
        取得に失敗した場合は既存のポートフォリオをそのまま返す。

        Returns:
            更新されたポートフォリオ
        """
        portfolio = await self._portfolio_repo.get_current()
        open_positions = await self._position_repo.get_open_positions()

        try:
            balances = await self._exchange_gateway.fetch_balances()
            logger.info(f"残高を取得しました: {len(balances)} 取引所")
        except Exception as exc:
            logger.error(f"残高の取得に失敗しました: {exc}", exc_info=True)
            # 失敗した場合は既存ポートフォリオを返す (保存しない)
            portfolio.positions = open_positions
            return portfolio

        # ポートフォリオを更新する
        portfolio.balances = balances
        portfolio.positions = open_positions

        # 基準通貨建て評価額をログ出力
        total = portfolio.total_equity()
        logger.info(f"ポートフォリオ評価額: {total} {portfolio.base_currency}")

        # 永続化する
        await self._portfolio_repo.save(portfolio)

        return portfolio

    # ------------------------------------------------------------------
    # update_on_trade
    # ------------------------------------------------------------------

    async def update_on_trade(self, trade: Trade) -> None:
        """約定情報に基づきポジション・残高・PnLRecord を更新する.

        BUY 約定時: 新規ポジションを生成 (または既存ポジションに加算) する。
        SELL 約定時: 既存ポジションを決済 (減算) する。
        いずれの場合も PnLRecord を保存する。

        Args:
            trade: 約定情報
        """
        portfolio = await self._portfolio_repo.get_current()
        open_positions = await self._position_repo.get_open_positions()

        realized_pnl = Decimal("0")

        if trade.side == OrderSide.BUY:
            # 同一ペア・取引所のポジションを検索する
            existing = self._find_position(
                open_positions, trade.currency_pair, trade.exchange_id
            )
            if existing is not None:
                # 加重平均エントリー価格で数量を加算する
                total_qty = existing.quantity + trade.quantity
                avg_price = (
                    existing.entry_price * existing.quantity + trade.price * trade.quantity
                ) / total_qty
                existing.quantity = total_qty
                existing.entry_price = avg_price
                existing.current_price = trade.price
                existing.unrealized_pnl = existing.calculate_pnl(trade.price)
                await self._position_repo.update(existing)
                logger.debug(
                    f"既存ポジションに数量を加算しました: position_id={existing.position_id}"
                )
            else:
                # 新規ポジションを生成する
                position = Position(
                    position_id=str(uuid.uuid4()),
                    currency_pair=trade.currency_pair,
                    exchange_id=trade.exchange_id,
                    side="LONG",
                    quantity=trade.quantity,
                    entry_price=trade.price,
                    current_price=trade.price,
                    unrealized_pnl=Decimal("0"),
                    stop_loss_price=None,
                    opened_at=trade.executed_at,
                )
                await self._position_repo.save(position)
                logger.info(
                    f"新規ポジションを記録しました: pair={trade.currency_pair.symbol},"
                    f" qty={trade.quantity}, price={trade.price}"
                )

        elif trade.side == OrderSide.SELL:
            # 同一ペア・取引所のオープンポジションを決済する
            existing = self._find_position(
                open_positions, trade.currency_pair, trade.exchange_id
            )
            if existing is not None:
                realized_pnl = existing.calculate_pnl(trade.price) - trade.fee
                remaining_qty = existing.quantity - trade.quantity

                if remaining_qty <= Decimal("0"):
                    # ポジションを全決済 (quantity = 0 にして更新)
                    existing.quantity = Decimal("0")
                    existing.current_price = trade.price
                    existing.unrealized_pnl = Decimal("0")
                    await self._position_repo.update(existing)
                    logger.info(
                        f"ポジションを全決済しました: position_id={existing.position_id},"
                        f" pnl={realized_pnl}"
                    )
                else:
                    # 部分決済
                    existing.quantity = remaining_qty
                    existing.current_price = trade.price
                    existing.unrealized_pnl = existing.calculate_pnl(trade.price)
                    await self._position_repo.update(existing)
                    logger.info(
                        f"ポジションを部分決済しました: position_id={existing.position_id},"
                        f" remaining_qty={remaining_qty}"
                    )

        # PnLRecord を保存する
        pnl_record = PnLRecord(
            record_id=str(uuid.uuid4()),
            currency_pair=trade.currency_pair,
            realized_pnl=realized_pnl,
            unrealized_pnl=Decimal("0"),
            period=SnapshotPeriod.DAILY,
            start_date=trade.executed_at,
            end_date=trade.executed_at,
        )
        await self._portfolio_repo.save_pnl_record(pnl_record)
        logger.debug(f"PnLRecord を保存しました: record_id={pnl_record.record_id}")

    # ------------------------------------------------------------------
    # take_snapshot
    # ------------------------------------------------------------------

    async def take_snapshot(self, period: SnapshotPeriod) -> PortfolioSnapshot:
        """現在のポートフォリオ状態からスナップショットを生成・保存する.

        Args:
            period: スナップショット期間 (DAILY / WEEKLY / MONTHLY)

        Returns:
            生成されたポートフォリオスナップショット
        """
        portfolio = await self._portfolio_repo.get_current()
        open_positions = await self._position_repo.get_open_positions()
        portfolio.positions = open_positions

        total_equity = portfolio.total_equity()

        # ポジションサマリーを生成する (symbol -> 数量)
        positions_summary: dict[str, Decimal] = {}
        for pos in open_positions:
            symbol = pos.currency_pair.symbol
            positions_summary[symbol] = (
                positions_summary.get(symbol, Decimal("0")) + pos.quantity
            )

        snapshot = PortfolioSnapshot(
            snapshot_id=str(uuid.uuid4()),
            portfolio_id=portfolio.portfolio_id,
            total_equity=total_equity,
            positions_summary=positions_summary,
            timestamp=datetime.now(timezone.utc),
            period=period,
        )

        await self._portfolio_repo.save_snapshot(snapshot)
        logger.info(
            f"スナップショットを保存しました: snapshot_id={snapshot.snapshot_id},"
            f" period={period.value}, total_equity={total_equity}"
        )

        return snapshot

    # ------------------------------------------------------------------
    # calculate_performance
    # ------------------------------------------------------------------

    async def calculate_performance(self) -> PerformanceMetrics:
        """ポートフォリオのパフォーマンス指標を算出する.

        PortfolioSnapshot 履歴から以下を算出する:
        - ROI (投資収益率)
        - 年率換算リターン
        - 最大ドローダウン
        - 通貨ペア別損益内訳

        Returns:
            PerformanceMetrics 値オブジェクト
        """
        portfolio = await self._portfolio_repo.get_current()
        open_positions = await self._position_repo.get_open_positions()
        portfolio.positions = open_positions

        # スナップショット履歴を取得する (DAILY, 過去90日間)
        now = datetime.now(timezone.utc)
        from datetime import timedelta
        start = now - timedelta(days=90)
        snapshots = await self._portfolio_repo.get_snapshots(
            period=SnapshotPeriod.DAILY,
            start=start,
            end=now,
        )

        # ROI を算出する
        roi = portfolio.roi()

        # 年率換算リターンを算出する (スナップショット履歴の開始日から計算)
        if snapshots:
            start_date = snapshots[0].timestamp
        else:
            start_date = now
        annualized = portfolio.annualized_return(start_date)

        # 最大ドローダウンを算出する
        max_dd = portfolio.max_drawdown(snapshots)

        # 通貨ペア別損益内訳を集計する (未実現損益)
        pair_pnl: dict[str, Decimal] = {}
        for pos in open_positions:
            symbol = pos.currency_pair.symbol
            pair_pnl[symbol] = pair_pnl.get(symbol, Decimal("0")) + pos.unrealized_pnl

        metrics = PerformanceMetrics(
            roi=roi,
            annualized_return=annualized,
            max_drawdown=max_dd,
            pair_pnl_breakdown=pair_pnl,
            period=SnapshotPeriod.DAILY,
        )

        logger.info(
            f"パフォーマンス指標を算出しました:"
            f" roi={roi}, annualized={annualized}, max_drawdown={max_dd}"
        )

        return metrics

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _find_position(
        positions: list[Position],
        currency_pair: CurrencyPair,
        exchange_id: str,
    ) -> Optional[Position]:
        """指定した通貨ペア・取引所のオープンポジションを検索する."""
        for pos in positions:
            if (
                pos.currency_pair.symbol == currency_pair.symbol
                and pos.exchange_id == exchange_id
                and pos.quantity > Decimal("0")
            ):
                return pos
        return None
