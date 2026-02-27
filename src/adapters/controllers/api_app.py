"""
FastAPI アプリケーション統合 (タスク 18.8)。

全コントローラーを統合し、JWT 認証ミドルウェアと例外ハンドラーを適用した
FastAPI アプリケーションを生成する。

API バージョン: v1
ベースパス: /api/v1
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.adapters.controllers.auth_controller import create_auth_router
from src.adapters.controllers.market_data_controller import create_market_data_router
from src.adapters.controllers.order_controller import create_order_router
from src.adapters.controllers.portfolio_controller import create_portfolio_router
from src.adapters.controllers.risk_config_controller import create_risk_config_router
from src.adapters.controllers.strategy_controller import create_strategy_router
from src.adapters.controllers.system_controller import create_system_router
from src.domain.exceptions.domain_exceptions import DomainException
from src.frameworks.security.middleware import JWTAuthMiddleware

logger = logging.getLogger(__name__)

_API_PREFIX = "/api/v1"


def create_api_app(container: Any) -> FastAPI:
    """
    全コントローラーを統合した FastAPI アプリケーションを生成する。

    以下のコンポーネントを含む:
    - 全 API ルーター (/api/v1 以下)
    - JWT 認証ミドルウェア (/api/v1/auth/login を除く全エンドポイント)
    - ドメイン例外ハンドラー

    Args:
        container: ApplicationContainer インスタンス。
                   全コンポーネントへのアクセスを提供する。

    Returns:
        設定済みの FastAPI インスタンス。
    """
    app = FastAPI(
        title="Crypto Auto Trading API",
        description="仮想通貨自動取引システム REST API",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # ------------------------------------------------------------------
    # 例外ハンドラーの登録
    # ------------------------------------------------------------------

    @app.exception_handler(DomainException)
    async def domain_exception_handler(request: Request, exc: DomainException) -> JSONResponse:
        """
        ドメイン例外を 400 Bad Request に変換する。
        """
        logger.warning(f"ドメイン例外: {exc}")
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc)},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """
        未処理の例外を 500 Internal Server Error に変換する。
        """
        logger.error(f"未処理の例外: {exc}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"detail": "内部サーバーエラーが発生しました。"},
        )

    # ------------------------------------------------------------------
    # ルーターの登録
    # ------------------------------------------------------------------

    # 認証ルーター
    auth_router = create_auth_router(
        auth_service=container.jwt_auth_service,
        security_use_case=container.manage_security_use_case,
    )
    app.include_router(auth_router, prefix=_API_PREFIX)

    # マーケットデータルーター
    market_router = create_market_data_router(
        market_data_repository=container.market_data_repository,
    )
    app.include_router(market_router, prefix=_API_PREFIX)

    # 戦略管理ルーター
    strategy_router = create_strategy_router(
        strategy_registry=container.strategy_registry,
        execute_strategy_use_case=container.execute_strategy_use_case,
    )
    app.include_router(strategy_router, prefix=_API_PREFIX)

    # 注文管理ルーター
    order_router = create_order_router(
        order_repository=container.order_repository,
        manage_orders_use_case=container.manage_orders_use_case,
    )
    app.include_router(order_router, prefix=_API_PREFIX)

    # ポートフォリオ管理ルーター
    portfolio_router = create_portfolio_router(
        manage_portfolio_use_case=container.manage_portfolio_use_case,
        portfolio_repository=container.portfolio_repository,
        position_repository=container.position_repository,
    )
    app.include_router(portfolio_router, prefix=_API_PREFIX)

    # リスク管理・設定管理ルーター
    risk_config_router = create_risk_config_router(
        risk_rule_repository=container.risk_rule_repository,
        evaluate_risk_use_case=container.evaluate_risk_use_case,
        config_repository=container.config_repository,
        manage_config_use_case=container.manage_config_use_case,
    )
    app.include_router(risk_config_router, prefix=_API_PREFIX)

    # システム管理ルーター
    system_router = create_system_router(
        application_runner=container.application_runner,
        db_connection=container.db_connection_manager,
        redis_connection=container.redis_connection_manager,
    )
    app.include_router(system_router, prefix=_API_PREFIX)

    # ------------------------------------------------------------------
    # JWT 認証ミドルウェアの適用
    # 注意: ミドルウェアはルーター登録後に追加する
    # ------------------------------------------------------------------
    app.add_middleware(
        JWTAuthMiddleware,
        auth_service=container.jwt_auth_service,
        excluded_paths=[f"{_API_PREFIX}/auth/login"],
    )

    logger.info("FastAPI アプリケーションの初期化が完了しました。")
    return app
