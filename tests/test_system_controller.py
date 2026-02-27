"""
タスク 18.7: システム管理APIエンドポイントのテスト。

GET  /api/v1/system/health
GET  /api/v1/system/metrics
POST /api/v1/system/stop
POST /api/v1/system/start
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def mock_application_runner():
    """モックアプリケーションランナー。"""
    runner = MagicMock()
    runner.is_running = True
    runner.stop = AsyncMock()
    runner.start = AsyncMock()
    return runner


@pytest.fixture
def mock_db_connection():
    """モックデータベース接続。"""
    conn = AsyncMock()
    conn.health_check = AsyncMock(return_value=True)
    return conn


@pytest.fixture
def mock_redis_connection():
    """モックRedis接続。"""
    conn = AsyncMock()
    conn.health_check = AsyncMock(return_value=True)
    return conn


@pytest.fixture
def app_with_system(
    mock_application_runner,
    mock_db_connection,
    mock_redis_connection,
):
    """システムコントローラーを持つ FastAPI アプリケーション。"""
    from src.adapters.controllers.system_controller import create_system_router

    app = FastAPI()
    router = create_system_router(
        application_runner=mock_application_runner,
        db_connection=mock_db_connection,
        redis_connection=mock_redis_connection,
    )
    app.include_router(router, prefix="/api/v1")
    return app


@pytest.fixture
def client(app_with_system):
    """テストクライアント。"""
    return TestClient(app_with_system)


class TestHealthEndpoint:
    """GET /api/v1/system/health のテスト。"""

    def test_health_returns_200(self, client):
        """ヘルスチェックで 200 を返す。"""
        response = client.get("/api/v1/system/health")
        assert response.status_code == 200

    def test_health_returns_status(self, client):
        """ヘルスステータスが含まれる。"""
        response = client.get("/api/v1/system/health")
        data = response.json()
        assert "status" in data

    def test_health_returns_components(self, client):
        """コンポーネントのヘルス情報が含まれる。"""
        response = client.get("/api/v1/system/health")
        data = response.json()
        assert "components" in data
        assert isinstance(data["components"], dict)

    def test_health_has_timestamp(self, client):
        """タイムスタンプが含まれる。"""
        response = client.get("/api/v1/system/health")
        data = response.json()
        assert "timestamp" in data

    def test_health_checks_database(self, client, mock_db_connection):
        """データベースのヘルスチェックが呼ばれる。"""
        client.get("/api/v1/system/health")
        mock_db_connection.health_check.assert_called_once()

    def test_health_checks_redis(self, client, mock_redis_connection):
        """Redis のヘルスチェックが呼ばれる。"""
        client.get("/api/v1/system/health")
        mock_redis_connection.health_check.assert_called_once()

    def test_health_status_degraded_when_db_down(self, client, mock_db_connection):
        """データベースが停止している場合に degraded ステータスを返す。"""
        mock_db_connection.health_check.return_value = False
        response = client.get("/api/v1/system/health")
        data = response.json()
        assert data["status"] in ("degraded", "unhealthy")


class TestMetricsEndpoint:
    """GET /api/v1/system/metrics のテスト。"""

    def test_metrics_returns_200(self, client):
        """メトリクス取得で 200 を返す。"""
        response = client.get("/api/v1/system/metrics")
        assert response.status_code == 200

    def test_metrics_has_timestamp(self, client):
        """タイムスタンプが含まれる。"""
        response = client.get("/api/v1/system/metrics")
        data = response.json()
        assert "timestamp" in data


class TestStopEndpoint:
    """POST /api/v1/system/stop のテスト。"""

    def test_stop_returns_200(self, client):
        """システム停止で 200 を返す。"""
        response = client.post("/api/v1/system/stop")
        assert response.status_code == 200

    def test_stop_returns_status(self, client):
        """停止ステータスが含まれる。"""
        response = client.post("/api/v1/system/stop")
        data = response.json()
        assert "is_running" in data

    def test_stop_calls_runner(self, client, mock_application_runner):
        """アプリケーションランナーの stop が呼ばれる。"""
        client.post("/api/v1/system/stop")
        mock_application_runner.stop.assert_called_once()


class TestStartEndpoint:
    """POST /api/v1/system/start のテスト。"""

    def test_start_returns_200(self, client):
        """システム起動で 200 を返す。"""
        response = client.post("/api/v1/system/start")
        assert response.status_code == 200

    def test_start_returns_status(self, client):
        """起動ステータスが含まれる。"""
        response = client.post("/api/v1/system/start")
        data = response.json()
        assert "is_running" in data

    def test_start_calls_runner(self, client, mock_application_runner):
        """アプリケーションランナーの start が呼ばれる。"""
        client.post("/api/v1/system/start")
        mock_application_runner.start.assert_called_once()
