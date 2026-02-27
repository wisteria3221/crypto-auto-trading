"""
タスク 18.5: 注文管理APIエンドポイントのテスト。

GET  /api/v1/orders
GET  /api/v1/orders/{id}
POST /api/v1/orders/{id}/cancel
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def sample_order():
    """サンプル注文エンティティ。"""
    from src.domain.entities.market_data import CurrencyPair
    from src.domain.entities.order import Order
    from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

    pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    return Order(
        order_id="ord-001",
        exchange_order_id="ex-001",
        currency_pair=pair,
        order_type=OrderType.MARKET,
        side=OrderSide.BUY,
        quantity=Decimal("0.001"),
        price=None,
        stop_price=None,
        status=OrderStatus.SUBMITTED,
        filled_quantity=Decimal("0"),
        average_fill_price=None,
        signal_id="sig-001",
        exchange_id="coincheck",
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        error_message=None,
        cancel_condition=None,
    )


@pytest.fixture
def mock_order_repository(sample_order):
    """モック注文リポジトリ。"""
    repo = AsyncMock()
    repo.get_pending_orders = AsyncMock(return_value=[sample_order])
    repo.get_by_id = AsyncMock(return_value=sample_order)
    repo.get_all_orders = AsyncMock(return_value=[sample_order])
    return repo


@pytest.fixture
def mock_manage_orders_use_case(sample_order):
    """モック注文管理ユースケース。"""
    uc = AsyncMock()

    from src.domain.entities.market_data import CurrencyPair
    from src.domain.entities.order import Order
    from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

    pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
    cancelled_order = Order(
        order_id="ord-001",
        exchange_order_id="ex-001",
        currency_pair=pair,
        order_type=OrderType.MARKET,
        side=OrderSide.BUY,
        quantity=Decimal("0.001"),
        price=None,
        stop_price=None,
        status=OrderStatus.CANCELLED,
        filled_quantity=Decimal("0"),
        average_fill_price=None,
        signal_id="sig-001",
        exchange_id="coincheck",
        created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        error_message=None,
        cancel_condition=None,
    )
    uc.cancel_order_by_id = AsyncMock(return_value=cancelled_order)
    return uc


@pytest.fixture
def app_with_orders(mock_order_repository, mock_manage_orders_use_case):
    """注文コントローラーを持つ FastAPI アプリケーション。"""
    from src.adapters.controllers.order_controller import create_order_router

    app = FastAPI()
    router = create_order_router(
        order_repository=mock_order_repository,
        manage_orders_use_case=mock_manage_orders_use_case,
    )
    app.include_router(router, prefix="/api/v1")
    return app


@pytest.fixture
def client(app_with_orders):
    """テストクライアント。"""
    return TestClient(app_with_orders)


class TestGetOrdersEndpoint:
    """GET /api/v1/orders のテスト。"""

    def test_get_orders_returns_200(self, client):
        """注文一覧取得で 200 を返す。"""
        response = client.get("/api/v1/orders")
        assert response.status_code == 200

    def test_get_orders_returns_list(self, client):
        """注文がリスト形式で返る。"""
        response = client.get("/api/v1/orders")
        data = response.json()
        assert isinstance(data, list)

    def test_get_orders_contains_order_data(self, client):
        """注文データのフィールドが含まれる。"""
        response = client.get("/api/v1/orders")
        data = response.json()
        assert len(data) > 0
        assert "order_id" in data[0]
        assert "status" in data[0]


class TestGetOrderByIdEndpoint:
    """GET /api/v1/orders/{id} のテスト。"""

    def test_get_order_by_id_returns_200(self, client):
        """注文詳細取得で 200 を返す。"""
        response = client.get("/api/v1/orders/ord-001")
        assert response.status_code == 200

    def test_get_order_by_id_returns_order_data(self, client):
        """注文のフィールドが含まれる。"""
        response = client.get("/api/v1/orders/ord-001")
        data = response.json()
        assert data["order_id"] == "ord-001"
        assert "status" in data

    def test_get_order_not_found_returns_404(self, client, mock_order_repository):
        """存在しない注文で 404 を返す。"""
        mock_order_repository.get_by_id.return_value = None
        response = client.get("/api/v1/orders/nonexistent")
        assert response.status_code == 404

    def test_get_order_calls_repository(self, client, mock_order_repository):
        """リポジトリの get_by_id が呼ばれる。"""
        client.get("/api/v1/orders/ord-001")
        mock_order_repository.get_by_id.assert_called_once_with("ord-001")


class TestCancelOrderEndpoint:
    """POST /api/v1/orders/{id}/cancel のテスト。"""

    def test_cancel_order_returns_200(self, client):
        """注文キャンセルで 200 を返す。"""
        response = client.post("/api/v1/orders/ord-001/cancel")
        assert response.status_code == 200

    def test_cancel_order_returns_cancelled_status(self, client):
        """キャンセル後に CANCELLED ステータスが返る。"""
        response = client.post("/api/v1/orders/ord-001/cancel")
        data = response.json()
        assert data["status"] == "cancelled"

    def test_cancel_order_not_found_returns_404(
        self, client, mock_order_repository, mock_manage_orders_use_case
    ):
        """存在しない注文のキャンセルで 404 を返す。"""
        mock_order_repository.get_by_id.return_value = None
        response = client.post("/api/v1/orders/nonexistent/cancel")
        assert response.status_code == 404

    def test_cancel_order_calls_use_case(self, client, mock_manage_orders_use_case):
        """注文キャンセルがユースケースを呼び出す。"""
        client.post("/api/v1/orders/ord-001/cancel")
        mock_manage_orders_use_case.cancel_order_by_id.assert_called_once_with("ord-001")
