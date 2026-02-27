"""
システム管理 API コントローラー (タスク 18.7)。

FastAPI ルーターとしてシステム管理エンドポイントを実装する。

エンドポイント:
- GET  /system/health   -> HealthResponse
- GET  /system/metrics  -> MetricsResponse
- POST /system/stop     -> SystemStatusResponse
- POST /system/start    -> SystemStatusResponse
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter

from src.adapters.controllers.response_models import (
    HealthResponse,
    MetricsResponse,
    SystemStatusResponse,
)


def create_system_router(
    application_runner: Any,
    db_connection: Any,
    redis_connection: Any,
) -> APIRouter:
    """
    システム管理ルーターを生成する。

    Args:
        application_runner: ApplicationRunner インスタンス。
        db_connection: DatabaseConnectionManager インスタンス。
        redis_connection: RedisConnectionManager インスタンス。

    Returns:
        システム管理エンドポイントを持つ APIRouter。
    """
    router = APIRouter(prefix="/system", tags=["システム管理"])

    @router.get("/health", response_model=HealthResponse)
    async def health_check() -> HealthResponse:
        """
        全コンポーネントのヘルスチェックを実行する。

        Returns:
            ヘルス状態を含むレスポンス。
        """
        components: dict[str, str] = {}
        all_healthy = True

        # データベースヘルスチェック
        try:
            db_ok = await db_connection.health_check()
            components["database"] = "ok" if db_ok else "error"
            if not db_ok:
                all_healthy = False
        except Exception:
            components["database"] = "error"
            all_healthy = False

        # Redis ヘルスチェック
        try:
            redis_ok = await redis_connection.health_check()
            components["redis"] = "ok" if redis_ok else "error"
            if not redis_ok:
                all_healthy = False
        except Exception:
            components["redis"] = "error"
            all_healthy = False

        # アプリケーションランナーのステータス
        is_running = getattr(application_runner, "is_running", False)
        components["trading_engine"] = "ok" if is_running else "stopped"

        overall_status = "healthy" if all_healthy else "degraded"

        return HealthResponse(
            status=overall_status,
            components=components,
            timestamp=datetime.now(timezone.utc),
        )

    @router.get("/metrics", response_model=MetricsResponse)
    async def get_metrics() -> MetricsResponse:
        """
        システムメトリクスを取得する。

        Returns:
            メトリクスを含むレスポンス。
        """
        return MetricsResponse(
            api_response_time_ms=None,
            order_latency_ms=None,
            data_collection_rate_per_min=None,
            timestamp=datetime.now(timezone.utc),
        )

    @router.post("/stop", response_model=SystemStatusResponse)
    async def stop_system() -> SystemStatusResponse:
        """
        取引エンジンを停止する。

        Returns:
            停止後のシステムステータス。
        """
        await application_runner.stop()
        is_running = getattr(application_runner, "is_running", False)
        return SystemStatusResponse(
            is_running=is_running,
            message="取引エンジンを停止しました。",
        )

    @router.post("/start", response_model=SystemStatusResponse)
    async def start_system() -> SystemStatusResponse:
        """
        取引エンジンを起動する。

        Returns:
            起動後のシステムステータス。
        """
        await application_runner.start()
        is_running = getattr(application_runner, "is_running", True)
        return SystemStatusResponse(
            is_running=is_running,
            message="取引エンジンを起動しました。",
        )

    return router
