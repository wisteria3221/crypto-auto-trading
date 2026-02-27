"""
注文管理 API コントローラー (タスク 18.5)。

FastAPI ルーターとして注文管理エンドポイントを実装する。

エンドポイント:
- GET  /orders         -> list[OrderResponse]
- GET  /orders/{id}    -> OrderResponse
- POST /orders/{id}/cancel -> OrderResponse
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status

from src.adapters.controllers.response_models import OrderResponse


def create_order_router(
    order_repository: Any,
    manage_orders_use_case: Any,
) -> APIRouter:
    """
    注文管理ルーターを生成する。

    Args:
        order_repository: OrderRepository インスタンス。
        manage_orders_use_case: ManageOrdersUseCase インスタンス。

    Returns:
        注文管理エンドポイントを持つ APIRouter。
    """
    router = APIRouter(prefix="/orders", tags=["注文管理"])

    @router.get("", response_model=list[OrderResponse])
    async def list_orders() -> list[OrderResponse]:
        """
        注文一覧を取得する。

        pending 以外の注文も含む全注文を返す。
        リポジトリに get_all_orders がある場合はそれを使い、
        ない場合は get_pending_orders を使用する。

        Returns:
            注文レスポンスのリスト。
        """
        get_fn = getattr(order_repository, "get_all_orders", None)
        if get_fn is not None:
            orders = await get_fn()
        else:
            orders = await order_repository.get_pending_orders()
        return [OrderResponse.from_domain(o) for o in orders]

    @router.get("/{order_id}", response_model=OrderResponse)
    async def get_order(order_id: str) -> OrderResponse:
        """
        指定した注文を取得する。

        Args:
            order_id: 取得対象の注文 ID。

        Returns:
            注文レスポンス。

        Raises:
            HTTPException 404: 注文が見つからない場合。
        """
        order = await order_repository.get_by_id(order_id)
        if order is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"注文 '{order_id}' が見つかりません。",
            )
        return OrderResponse.from_domain(order)

    @router.post("/{order_id}/cancel", response_model=OrderResponse)
    async def cancel_order(order_id: str) -> OrderResponse:
        """
        指定した注文をキャンセルする。

        Args:
            order_id: キャンセル対象の注文 ID。

        Returns:
            キャンセル後の注文レスポンス。

        Raises:
            HTTPException 404: 注文が見つからない場合。
        """
        # 注文の存在確認
        order = await order_repository.get_by_id(order_id)
        if order is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"注文 '{order_id}' が見つかりません。",
            )

        # cancel_order_by_id がある場合はそれを使う
        cancel_fn = getattr(manage_orders_use_case, "cancel_order_by_id", None)
        if cancel_fn is not None:
            cancelled_order = await cancel_fn(order_id)
        else:
            # フォールバック: キャンセル済みステータスを直接設定
            from src.domain.value_objects.order_types import OrderStatus
            order.status = OrderStatus.CANCELLED
            await order_repository.update(order)
            cancelled_order = order

        return OrderResponse.from_domain(cancelled_order)

    return router
