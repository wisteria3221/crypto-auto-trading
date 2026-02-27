"""
リスク管理・設定管理 API コントローラー (タスク 18.6)。

FastAPI ルーターとしてリスク管理・設定管理エンドポイントを実装する。

エンドポイント:
- GET  /risk/rules          -> list[RiskRuleResponse]
- PUT  /risk/rules/{id}     -> RiskRuleResponse
- GET  /risk/status         -> RiskStatusResponse
- GET  /config              -> ConfigResponse
- PUT  /config              -> ConfigResponse
- POST /config/export       -> dict
- POST /config/import       -> ConfigResponse
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from src.adapters.controllers.response_models import (
    ConfigResponse,
    RiskRuleResponse,
    RiskStatusResponse,
)


# ---------------------------------------------------------------------------
# リクエストモデル
# ---------------------------------------------------------------------------


class UpdateRiskRuleRequest(BaseModel):
    """リスクルール更新リクエストモデル。"""

    threshold: Decimal | None = None
    is_active: bool | None = None


class UpdateConfigRequest(BaseModel):
    """設定更新リクエストモデル。任意のフィールドを許可する。"""

    model_config = {"extra": "allow"}


# ---------------------------------------------------------------------------
# ルーターファクトリ
# ---------------------------------------------------------------------------


def create_risk_config_router(
    risk_rule_repository: Any,
    evaluate_risk_use_case: Any,
    config_repository: Any,
    manage_config_use_case: Any,
) -> APIRouter:
    """
    リスク管理・設定管理ルーターを生成する。

    Args:
        risk_rule_repository: RiskRuleRepository インスタンス。
        evaluate_risk_use_case: EvaluateRiskUseCase インスタンス。
        config_repository: ConfigRepository インスタンス。
        manage_config_use_case: ManageConfigUseCase インスタンス。

    Returns:
        リスク管理・設定管理エンドポイントを持つ APIRouter。
    """
    router = APIRouter(tags=["リスク管理・設定管理"])

    # ------------------------------------------------------------------
    # リスク管理エンドポイント
    # ------------------------------------------------------------------

    @router.get("/risk/rules", response_model=list[RiskRuleResponse])
    async def list_risk_rules() -> list[RiskRuleResponse]:
        """
        アクティブなリスクルール一覧を取得する。

        Returns:
            リスクルールレスポンスのリスト。
        """
        rules = await risk_rule_repository.get_active_rules()
        return [RiskRuleResponse.from_domain(r) for r in rules]

    @router.put("/risk/rules/{rule_id}", response_model=RiskRuleResponse)
    async def update_risk_rule(
        rule_id: str, request: UpdateRiskRuleRequest
    ) -> RiskRuleResponse:
        """
        リスクルールを更新する。

        Args:
            rule_id: 更新対象のルール ID。
            request: 更新内容を含むリクエスト。

        Returns:
            更新後のリスクルールレスポンス。

        Raises:
            HTTPException 404: ルールが見つからない場合。
        """
        # ルールの存在確認
        get_fn = getattr(risk_rule_repository, "get_by_id", None)
        if get_fn is not None:
            rule = await get_fn(rule_id)
        else:
            # get_by_id がない場合は get_active_rules から検索
            rules = await risk_rule_repository.get_active_rules()
            rule = next((r for r in rules if r.rule_id == rule_id), None)

        if rule is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"リスクルール '{rule_id}' が見つかりません。",
            )

        # 更新値を適用
        if request.threshold is not None:
            rule.threshold = request.threshold
        if request.is_active is not None:
            rule.is_active = request.is_active

        await risk_rule_repository.update(rule)
        return RiskRuleResponse.from_domain(rule)

    @router.get("/risk/status", response_model=RiskStatusResponse)
    async def get_risk_status() -> RiskStatusResponse:
        """
        現在のリスク管理ステータスを取得する。

        Returns:
            リスクステータスレスポンス。
        """
        # get_risk_status がある場合はそれを使う
        get_status_fn = getattr(evaluate_risk_use_case, "get_risk_status", None)
        if get_status_fn is not None:
            status_data = await get_status_fn()
            return RiskStatusResponse(
                is_trading_halted=status_data.get("is_trading_halted", False),
                daily_pnl=Decimal(str(status_data.get("daily_pnl", "0"))),
                active_rules_count=status_data.get("active_rules_count", 0),
                violations=status_data.get("violations", []),
            )

        # フォールバック: アクティブルール数のみ返す
        rules = await risk_rule_repository.get_active_rules()
        return RiskStatusResponse(
            is_trading_halted=False,
            daily_pnl=Decimal("0"),
            active_rules_count=len(rules),
            violations=[],
        )

    # ------------------------------------------------------------------
    # 設定管理エンドポイント
    # ------------------------------------------------------------------

    @router.get("/config", response_model=ConfigResponse)
    async def get_config() -> ConfigResponse:
        """
        現在の取引設定を取得する。

        Returns:
            設定レスポンス。
        """
        config = await config_repository.get_trading_config()
        return ConfigResponse.from_domain(config)

    @router.put("/config", response_model=ConfigResponse)
    async def update_config(request: UpdateConfigRequest) -> ConfigResponse:
        """
        取引設定を更新する。

        フラットなキー-バリュー形式で複数フィールドを一括更新する。

        Args:
            request: 更新フィールドを含むリクエスト。

        Returns:
            更新後の設定レスポンス。
        """
        update_data = {}
        if request.model_extra:
            update_data.update(request.model_extra)

        last_config = None
        for field_path, new_value in update_data.items():
            try:
                last_config = await manage_config_use_case.update_config(
                    field_path=field_path,
                    new_value=new_value,
                    changed_by="api",
                )
            except ValueError:
                # 不明フィールドはスキップ
                pass

        if last_config is None:
            last_config = await config_repository.get_trading_config()

        return ConfigResponse.from_domain(last_config)

    @router.post("/config/export")
    async def export_config() -> dict:
        """
        現在の設定を機密情報除外形式でエクスポートする。

        Returns:
            設定内容の辞書（機密情報除外済み）。
        """
        return await manage_config_use_case.export_config()

    @router.post("/config/import", response_model=ConfigResponse)
    async def import_config(data: dict) -> ConfigResponse:
        """
        設定をインポートする。

        Args:
            data: インポートする設定データの辞書。

        Returns:
            インポート後の設定レスポンス。
        """
        config = await manage_config_use_case.import_config(data)
        return ConfigResponse.from_domain(config)

    return router
