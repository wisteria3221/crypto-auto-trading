"""
タスク 18.4: 戦略管理APIエンドポイントのテスト。

GET  /api/v1/strategies
POST /api/v1/strategies
PUT  /api/v1/strategies/{id}/parameters
PUT  /api/v1/strategies/{id}/toggle
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def sample_strategy():
    """サンプル戦略エンティティ。"""
    from src.domain.entities.market_data import CurrencyPair
    from src.domain.entities.strategy import StrategyParameter, TradingStrategy
    from src.domain.value_objects.timeframe import Timeframe

    pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    return TradingStrategy(
        strategy_id="sma-001",
        name="SMA Crossover",
        description="Simple moving average crossover strategy",
        parameters={
            "short_period": StrategyParameter(
                name="short_period", value=10, description="Short period", min_value=2, max_value=50
            ),
            "long_period": StrategyParameter(
                name="long_period", value=30, description="Long period", min_value=10, max_value=200
            ),
        },
        target_pairs=[pair],
        target_timeframes=[Timeframe.H1],
        is_active=True,
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
    )


@pytest.fixture
def mock_strategy_registry(sample_strategy):
    """モック戦略レジストリ。"""
    registry = AsyncMock()
    registry.get_all_strategies = AsyncMock(return_value=[sample_strategy])
    registry.get = AsyncMock(return_value=sample_strategy)
    registry.register = AsyncMock()
    registry.update_parameters = AsyncMock()
    registry.toggle = AsyncMock()
    return registry


@pytest.fixture
def mock_execute_strategy_use_case(sample_strategy):
    """モック戦略実行ユースケース。"""
    uc = AsyncMock()
    uc.register_strategy = AsyncMock()
    uc.update_strategy_parameters = AsyncMock()
    uc.toggle_strategy = AsyncMock()
    return uc


@pytest.fixture
def app_with_strategy(mock_strategy_registry, mock_execute_strategy_use_case):
    """戦略コントローラーを持つ FastAPI アプリケーション。"""
    from src.adapters.controllers.strategy_controller import create_strategy_router

    app = FastAPI()
    router = create_strategy_router(
        strategy_registry=mock_strategy_registry,
        execute_strategy_use_case=mock_execute_strategy_use_case,
    )
    app.include_router(router, prefix="/api/v1")
    return app


@pytest.fixture
def client(app_with_strategy):
    """テストクライアント。"""
    return TestClient(app_with_strategy)


class TestGetStrategiesEndpoint:
    """GET /api/v1/strategies のテスト。"""

    def test_get_strategies_returns_200(self, client):
        """戦略一覧取得で 200 を返す。"""
        response = client.get("/api/v1/strategies")
        assert response.status_code == 200

    def test_get_strategies_returns_list(self, client):
        """戦略がリスト形式で返る。"""
        response = client.get("/api/v1/strategies")
        data = response.json()
        assert isinstance(data, list)

    def test_get_strategies_contains_strategy_data(self, client):
        """戦略データのフィールドが含まれる。"""
        response = client.get("/api/v1/strategies")
        data = response.json()
        assert len(data) > 0
        assert "strategy_id" in data[0]
        assert "name" in data[0]
        assert "is_active" in data[0]


class TestPostStrategyEndpoint:
    """POST /api/v1/strategies のテスト。"""

    def test_register_strategy_returns_201(self, client):
        """戦略登録で 201 を返す。"""
        response = client.post(
            "/api/v1/strategies",
            json={
                "name": "New Strategy",
                "description": "A test strategy",
                "parameters": {"period": 20},
                "target_pairs": ["BTC/JPY"],
                "target_timeframes": ["1h"],
            },
        )
        assert response.status_code == 201

    def test_register_strategy_calls_use_case(self, client, mock_execute_strategy_use_case):
        """戦略登録がユースケースを呼び出す。"""
        client.post(
            "/api/v1/strategies",
            json={
                "name": "New Strategy",
                "description": "A test strategy",
                "parameters": {"period": 20},
                "target_pairs": ["BTC/JPY"],
                "target_timeframes": ["1h"],
            },
        )
        mock_execute_strategy_use_case.register_strategy.assert_called_once()


class TestUpdateStrategyParametersEndpoint:
    """PUT /api/v1/strategies/{id}/parameters のテスト。"""

    def test_update_parameters_returns_200(self, client):
        """パラメータ更新で 200 を返す。"""
        response = client.put(
            "/api/v1/strategies/sma-001/parameters",
            json={"short_period": 15, "long_period": 50},
        )
        assert response.status_code == 200

    def test_update_parameters_calls_use_case(self, client, mock_execute_strategy_use_case):
        """パラメータ更新がユースケースを呼び出す。"""
        client.put(
            "/api/v1/strategies/sma-001/parameters",
            json={"short_period": 15},
        )
        mock_execute_strategy_use_case.update_strategy_parameters.assert_called_once()

    def test_update_parameters_not_found_returns_404(
        self, client, mock_strategy_registry, mock_execute_strategy_use_case
    ):
        """存在しない戦略のパラメータ更新で 404 を返す。"""
        mock_strategy_registry.get.return_value = None
        response = client.put(
            "/api/v1/strategies/nonexistent/parameters",
            json={"short_period": 15},
        )
        assert response.status_code == 404


class TestToggleStrategyEndpoint:
    """PUT /api/v1/strategies/{id}/toggle のテスト。"""

    def test_toggle_strategy_returns_200(self, client):
        """戦略切替で 200 を返す。"""
        response = client.put(
            "/api/v1/strategies/sma-001/toggle",
            json={"is_active": False},
        )
        assert response.status_code == 200

    def test_toggle_strategy_calls_use_case(self, client, mock_execute_strategy_use_case):
        """戦略切替がユースケースを呼び出す。"""
        client.put(
            "/api/v1/strategies/sma-001/toggle",
            json={"is_active": False},
        )
        mock_execute_strategy_use_case.toggle_strategy.assert_called_once_with(
            strategy_id="sma-001", is_active=False
        )

    def test_toggle_strategy_not_found_returns_404(
        self, client, mock_strategy_registry, mock_execute_strategy_use_case
    ):
        """存在しない戦略の切替で 404 を返す。"""
        mock_strategy_registry.get.return_value = None
        response = client.put(
            "/api/v1/strategies/nonexistent/toggle",
            json={"is_active": True},
        )
        assert response.status_code == 404
