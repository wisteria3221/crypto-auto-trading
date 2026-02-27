"""
戦略管理 API コントローラー (タスク 18.4)。

FastAPI ルーターとして戦略管理エンドポイントを実装する。

エンドポイント:
- GET  /strategies                    -> list[StrategyResponse]
- POST /strategies                    -> StrategyResponse (201)
- PUT  /strategies/{id}/parameters    -> StrategyResponse
- PUT  /strategies/{id}/toggle        -> StrategyResponse
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from src.adapters.controllers.response_models import StrategyResponse


# ---------------------------------------------------------------------------
# リクエストモデル
# ---------------------------------------------------------------------------


class RegisterStrategyRequest(BaseModel):
    """戦略登録リクエストモデル。"""

    name: str
    description: str = ""
    parameters: dict[str, Any] = {}
    target_pairs: list[str] = []
    target_timeframes: list[str] = []


class UpdateParametersRequest(BaseModel):
    """戦略パラメータ更新リクエストモデル。"""

    parameters: dict[str, Any] = {}

    # フラットなキー-バリューを受け付けるため、追加フィールドを許可
    model_config = {"extra": "allow"}

    def get_params(self) -> dict[str, Any]:
        """パラメータ辞書を返す。"""
        data = dict(self.model_dump())
        data.pop("parameters", None)
        return {**self.parameters, **data}


class ToggleStrategyRequest(BaseModel):
    """戦略切替リクエストモデル。"""

    is_active: bool


# ---------------------------------------------------------------------------
# ルーターファクトリ
# ---------------------------------------------------------------------------


def create_strategy_router(
    strategy_registry: Any,
    execute_strategy_use_case: Any,
) -> APIRouter:
    """
    戦略管理ルーターを生成する。

    Args:
        strategy_registry: StrategyRegistry インスタンス。
        execute_strategy_use_case: ExecuteStrategyUseCase インスタンス。

    Returns:
        戦略管理エンドポイントを持つ APIRouter。
    """
    router = APIRouter(prefix="/strategies", tags=["戦略管理"])

    @router.get("", response_model=list[StrategyResponse])
    async def list_strategies() -> list[StrategyResponse]:
        """
        登録されている全戦略の一覧を返す。

        Returns:
            戦略レスポンスのリスト。
        """
        # StrategyRegistry は同期/非同期どちらの可能性もあるため両方に対応
        result = strategy_registry.get_all_strategies()
        if hasattr(result, "__await__"):
            strategies = await result
        else:
            strategies = result
        return [StrategyResponse.from_domain(s) for s in strategies]

    @router.post("", response_model=StrategyResponse, status_code=status.HTTP_201_CREATED)
    async def register_strategy(request: RegisterStrategyRequest) -> StrategyResponse:
        """
        新しい戦略を登録する。

        Args:
            request: 戦略登録リクエスト。

        Returns:
            登録された戦略のレスポンス。
        """
        from src.domain.entities.market_data import CurrencyPair
        from src.domain.entities.strategy import StrategyParameter, TradingStrategy
        from src.domain.value_objects.timeframe import Timeframe

        now = datetime.now(timezone.utc)
        tf_map = {
            "1m": Timeframe.M1, "5m": Timeframe.M5, "15m": Timeframe.M15,
            "1h": Timeframe.H1, "4h": Timeframe.H4, "1d": Timeframe.D1,
        }

        target_pairs = []
        for pair_str in request.target_pairs:
            parts = pair_str.split("/")
            if len(parts) == 2:
                target_pairs.append(CurrencyPair(base=parts[0], quote=parts[1], exchange_id=""))

        target_timeframes = [tf_map.get(tf, Timeframe.H1) for tf in request.target_timeframes]

        params = {
            k: StrategyParameter(name=k, value=v, description="")
            for k, v in request.parameters.items()
        }

        strategy = TradingStrategy(
            strategy_id=str(uuid.uuid4()),
            name=request.name,
            description=request.description,
            parameters=params,
            target_pairs=target_pairs,
            target_timeframes=target_timeframes,
            is_active=False,
            created_at=now,
            updated_at=now,
        )

        await execute_strategy_use_case.register_strategy(strategy)
        return StrategyResponse.from_domain(strategy)

    @router.put("/{strategy_id}/parameters", response_model=StrategyResponse)
    async def update_strategy_parameters(
        strategy_id: str,
        request: UpdateParametersRequest,
    ) -> StrategyResponse:
        """
        戦略パラメータを更新する。

        Args:
            strategy_id: 更新対象の戦略 ID。
            request: 新しいパラメータを含むリクエスト。

        Returns:
            更新後の戦略レスポンス。

        Raises:
            HTTPException 404: 戦略が見つからない場合。
        """
        # 戦略の存在確認
        result = strategy_registry.get(strategy_id)
        if hasattr(result, "__await__"):
            strategy = await result
        else:
            strategy = result

        if strategy is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"戦略 '{strategy_id}' が見つかりません。",
            )

        # フラットなパラメータを取得（extra フィールド含む）
        extra = {k: v for k, v in request.model_extra.items()} if request.model_extra else {}
        params = {**request.parameters, **extra}

        await execute_strategy_use_case.update_strategy_parameters(
            strategy_id=strategy_id, params=params
        )

        # 更新後の戦略を再取得
        result = strategy_registry.get(strategy_id)
        if hasattr(result, "__await__"):
            updated = await result
        else:
            updated = result

        if updated is None:
            updated = strategy

        return StrategyResponse.from_domain(updated)

    @router.put("/{strategy_id}/toggle", response_model=StrategyResponse)
    async def toggle_strategy(
        strategy_id: str,
        request: ToggleStrategyRequest,
    ) -> StrategyResponse:
        """
        戦略の有効/無効を切り替える。

        Args:
            strategy_id: 切替対象の戦略 ID。
            request: 有効/無効フラグを含むリクエスト。

        Returns:
            切替後の戦略レスポンス。

        Raises:
            HTTPException 404: 戦略が見つからない場合。
        """
        # 戦略の存在確認
        result = strategy_registry.get(strategy_id)
        if hasattr(result, "__await__"):
            strategy = await result
        else:
            strategy = result

        if strategy is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"戦略 '{strategy_id}' が見つかりません。",
            )

        await execute_strategy_use_case.toggle_strategy(
            strategy_id=strategy_id, is_active=request.is_active
        )

        # 更新後の戦略を再取得
        result = strategy_registry.get(strategy_id)
        if hasattr(result, "__await__"):
            updated = await result
        else:
            updated = result

        if updated is None:
            updated = strategy

        return StrategyResponse.from_domain(updated)

    return router
