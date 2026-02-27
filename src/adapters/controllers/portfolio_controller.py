"""
ポートフォリオ管理 API コントローラー (タスク 21.3)。

FastAPI ルーターとしてポートフォリオ管理エンドポイントを実装する。

エンドポイント:
- GET  /portfolio                -> PortfolioResponse
- POST /portfolio/sync           -> PortfolioResponse
- POST /portfolio/snapshot       -> PortfolioSnapshotResponse
- GET  /portfolio/performance    -> PerformanceResponse
- GET  /portfolio/positions      -> list[PositionResponse]
- GET  /portfolio/pnl            -> list[PnLResponse]
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from src.adapters.controllers.response_models import (
    PerformanceResponse,
    PortfolioResponse,
    PortfolioSnapshotResponse,
    PositionResponse,
    PnLResponse,
)
from src.domain.entities.portfolio import SnapshotPeriod


_VALID_PERIODS = {
    "daily": SnapshotPeriod.DAILY,
    "weekly": SnapshotPeriod.WEEKLY,
    "monthly": SnapshotPeriod.MONTHLY,
}


def create_portfolio_router(
    manage_portfolio_use_case: Any,
    portfolio_repository: Any,
    position_repository: Any,
) -> APIRouter:
    """
    ポートフォリオ管理ルーターを生成する。

    Args:
        manage_portfolio_use_case: ManagePortfolioUseCase インスタンス。
        portfolio_repository: PortfolioRepository インスタンス。
        position_repository: PositionRepository インスタンス。

    Returns:
        ポートフォリオ管理エンドポイントを持つ APIRouter。
    """
    router = APIRouter(prefix="/portfolio", tags=["ポートフォリオ管理"])

    @router.get("", response_model=PortfolioResponse)
    async def get_portfolio() -> PortfolioResponse:
        """
        現在のポートフォリオを取得する。

        Returns:
            現在のポートフォリオ情報。
        """
        portfolio = await portfolio_repository.get_current()
        return PortfolioResponse.from_domain(portfolio)

    @router.post("/sync", response_model=PortfolioResponse)
    async def sync_balances() -> PortfolioResponse:
        """
        取引所から残高を同期してポートフォリオを更新する。

        各取引所から最新の残高を取得し、ポートフォリオ情報を更新する。

        Returns:
            更新されたポートフォリオ情報。
        """
        portfolio = await manage_portfolio_use_case.sync_balances()
        return PortfolioResponse.from_domain(portfolio)

    @router.post("/snapshot", response_model=PortfolioSnapshotResponse)
    async def take_snapshot(
        period: str = Query(
            default="daily",
            description="スナップショット期間 (daily / weekly / monthly)",
        ),
    ) -> PortfolioSnapshotResponse:
        """
        現在のポートフォリオスナップショットを生成して保存する。

        Args:
            period: スナップショット期間 (daily / weekly / monthly)。

        Returns:
            生成されたポートフォリオスナップショット。

        Raises:
            HTTPException 400: period が不正な場合。
        """
        snapshot_period = _VALID_PERIODS.get(period.lower())
        if snapshot_period is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"不正な期間です: '{period}'。"
                    f" 有効な値: {list(_VALID_PERIODS.keys())}"
                ),
            )
        snapshot = await manage_portfolio_use_case.take_snapshot(snapshot_period)
        return PortfolioSnapshotResponse.from_domain(snapshot)

    @router.get("/performance", response_model=PerformanceResponse)
    async def get_performance() -> PerformanceResponse:
        """
        ポートフォリオのパフォーマンス指標を取得する。

        ROI・年率換算リターン・最大ドローダウンを算出して返す。

        Returns:
            パフォーマンス指標。
        """
        metrics = await manage_portfolio_use_case.calculate_performance()
        return PerformanceResponse.from_domain(metrics)

    @router.get("/positions", response_model=list[PositionResponse])
    async def get_positions() -> list[PositionResponse]:
        """
        オープンポジション一覧を取得する。

        Returns:
            オープンポジションのリスト。
        """
        positions = await position_repository.get_open_positions()
        return [PositionResponse.from_domain(p) for p in positions]

    @router.get("/pnl", response_model=list[PnLResponse])
    async def get_pnl() -> list[PnLResponse]:
        """
        損益記録一覧を取得する。

        PnLRecord の一覧を返す。
        リポジトリに get_pnl_records がある場合はそれを使用する。

        Returns:
            損益記録のリスト。
        """
        get_fn = getattr(portfolio_repository, "get_pnl_records", None)
        if get_fn is not None:
            records = await get_fn()
        else:
            records = []
        return [PnLResponse.from_domain(r) for r in records]

    return router
