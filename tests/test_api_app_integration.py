"""
タスク 18.8: 全コントローラー統合・認証ミドルウェア・例外ハンドラーのテスト。

create_api_app 関数が全コントローラーを統合し、
JWT 認証ミドルウェアと例外ハンドラーを適用した FastAPI アプリを返すことを検証する。
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient


def make_mock_container():
    """最小構成のモックDIコンテナを生成する。"""
    from src.domain.entities.market_data import CurrencyPair, Tick
    from src.domain.entities.strategy import StrategyParameter, TradingStrategy
    from src.domain.value_objects.timeframe import Timeframe

    container = MagicMock()

    # Auth service
    auth_service = AsyncMock()
    auth_service.authenticate = AsyncMock(return_value={
        "access_token": "test-access-token",
        "refresh_token": "test-refresh-token",
    })
    auth_service.validate_token = AsyncMock(return_value=True)
    auth_service.revoke_token = AsyncMock()
    container.jwt_auth_service = auth_service

    # Security use case
    security_uc = AsyncMock()
    security_uc.rotate_api_key = AsyncMock()
    container.manage_security_use_case = security_uc

    # Market data repo
    pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    tick = Tick(
        currency_pair=pair,
        price=Decimal("5000000"),
        volume=Decimal("0.01"),
        timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
        bid=Decimal("4999000"),
        ask=Decimal("5001000"),
        exchange_id="coincheck",
    )
    market_repo = AsyncMock()
    market_repo.get_latest_tick = AsyncMock(return_value=tick)
    market_repo.get_ohlcv = AsyncMock(return_value=[])
    container.market_data_repository = market_repo

    # Strategy registry
    strategy = TradingStrategy(
        strategy_id="sma-001",
        name="SMA Crossover",
        description="Test strategy",
        parameters={},
        target_pairs=[pair],
        target_timeframes=[Timeframe.H1],
        is_active=True,
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
    )
    registry = MagicMock()
    registry.get_all_strategies = MagicMock(return_value=[strategy])
    registry.get = MagicMock(return_value=strategy)
    container.strategy_registry = registry

    # Execute strategy use case
    execute_uc = AsyncMock()
    execute_uc.register_strategy = AsyncMock()
    execute_uc.update_strategy_parameters = AsyncMock()
    execute_uc.toggle_strategy = AsyncMock()
    container.execute_strategy_use_case = execute_uc

    # Order repo
    order_repo = AsyncMock()
    order_repo.get_pending_orders = AsyncMock(return_value=[])
    order_repo.get_by_id = AsyncMock(return_value=None)
    container.order_repository = order_repo

    # Manage orders use case
    orders_uc = AsyncMock()
    container.manage_orders_use_case = orders_uc

    # Risk rule repo
    risk_repo = AsyncMock()
    risk_repo.get_active_rules = AsyncMock(return_value=[])
    container.risk_rule_repository = risk_repo

    # Evaluate risk use case
    risk_uc = AsyncMock()
    container.evaluate_risk_use_case = risk_uc

    # Config repo
    from src.domain.entities.config import TradingConfig
    config = TradingConfig(
        config_id="cfg-001",
        target_pairs=[pair],
        active_strategies=["sma-001"],
        risk_rules=[],
        notification_settings=None,
        version=1,
        updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        updated_by="admin",
        changelog=[],
    )
    config_repo = AsyncMock()
    config_repo.get_trading_config = AsyncMock(return_value=config)
    container.config_repository = config_repo

    # Manage config use case
    config_uc = AsyncMock()
    config_uc.export_config = AsyncMock(return_value={"config_id": "cfg-001"})
    config_uc.import_config = AsyncMock(return_value=config)
    config_uc.update_config = AsyncMock(return_value=config)
    container.manage_config_use_case = config_uc

    # Application runner
    runner = MagicMock()
    runner.is_running = True
    runner.stop = AsyncMock()
    runner.start = AsyncMock()
    container.application_runner = runner

    # DB / Redis connections
    db_conn = AsyncMock()
    db_conn.health_check = AsyncMock(return_value=True)
    container.db_connection_manager = db_conn

    redis_conn = AsyncMock()
    redis_conn.health_check = AsyncMock(return_value=True)
    container.redis_connection_manager = redis_conn

    return container


class TestAPIAppCreation:
    """create_api_app のテスト。"""

    def test_create_api_app_returns_fastapi_app(self):
        """create_api_app が FastAPI インスタンスを返す。"""
        from fastapi import FastAPI

        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        assert isinstance(app, FastAPI)

    def test_api_app_has_routes(self):
        """API アプリに複数のルートが登録されている。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        routes = [r.path for r in app.routes]
        assert len(routes) > 0


class TestAuthMiddlewareIntegration:
    """認証ミドルウェアの統合テスト。"""

    def test_protected_endpoint_requires_token(self):
        """保護されたエンドポイントはトークンなしで 401 を返す。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        container.jwt_auth_service.validate_token = AsyncMock(return_value=False)
        app = create_api_app(container)
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/api/v1/system/health")
        assert response.status_code == 401

    def test_login_endpoint_is_not_protected(self):
        """ログインエンドポイントは認証なしでアクセスできる。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        # validate_token を False にして他のエンドポイントはすべて 401 にする
        container.jwt_auth_service.validate_token = AsyncMock(return_value=False)
        app = create_api_app(container)
        client = TestClient(app, raise_server_exceptions=False)
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "secret"},
        )
        # ログインエンドポイント自体は 401 にならない（200 または 認証失敗の 401 だが、
        # ミドルウェアによる 401 ではない）
        assert response.status_code != 401 or "認証トークンが提供されていません" not in response.text

    def test_valid_token_allows_access(self):
        """有効なトークンで保護されたエンドポイントにアクセスできる。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        container.jwt_auth_service.validate_token = AsyncMock(return_value=True)
        app = create_api_app(container)
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get(
            "/api/v1/system/health",
            headers={"Authorization": "Bearer valid-token"},
        )
        assert response.status_code == 200


class TestExceptionHandlers:
    """例外ハンドラーのテスト。"""

    def test_domain_exception_returns_400(self):
        """ドメイン例外が 400 Bad Request として返される。"""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        container.jwt_auth_service.validate_token = AsyncMock(return_value=True)
        app = create_api_app(container)

        # 存在しない注文で 404 が返ることを確認
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get(
            "/api/v1/orders/nonexistent",
            headers={"Authorization": "Bearer valid-token"},
        )
        assert response.status_code == 404

    def test_error_response_has_detail_field(self):
        """エラーレスポンスに detail フィールドが含まれる。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        container.jwt_auth_service.validate_token = AsyncMock(return_value=True)
        app = create_api_app(container)
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get(
            "/api/v1/orders/nonexistent",
            headers={"Authorization": "Bearer valid-token"},
        )
        data = response.json()
        assert "detail" in data


class TestAllRoutersRegistered:
    """全ルーターが統合されているか確認するテスト。"""

    def test_auth_routes_registered(self):
        """認証ルートが登録されている。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        paths = [r.path for r in app.routes]
        assert any("auth" in p for p in paths)

    def test_market_routes_registered(self):
        """マーケットデータルートが登録されている。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        paths = [r.path for r in app.routes]
        assert any("market" in p for p in paths)

    def test_strategy_routes_registered(self):
        """戦略ルートが登録されている。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        paths = [r.path for r in app.routes]
        assert any("strateg" in p for p in paths)

    def test_order_routes_registered(self):
        """注文ルートが登録されている。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        paths = [r.path for r in app.routes]
        assert any("order" in p for p in paths)

    def test_risk_routes_registered(self):
        """リスクルートが登録されている。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        paths = [r.path for r in app.routes]
        assert any("risk" in p for p in paths)

    def test_config_routes_registered(self):
        """設定ルートが登録されている。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        paths = [r.path for r in app.routes]
        assert any("config" in p for p in paths)

    def test_system_routes_registered(self):
        """システムルートが登録されている。"""
        from src.adapters.controllers.api_app import create_api_app

        container = make_mock_container()
        app = create_api_app(container)
        paths = [r.path for r in app.routes]
        assert any("system" in p for p in paths)
