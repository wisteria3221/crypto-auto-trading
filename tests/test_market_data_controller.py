"""
タスク 18.3: マーケットデータAPIエンドポイントのテスト。

GET /api/v1/market/ticks/{pair}
GET /api/v1/market/ohlcv/{pair}
GET /api/v1/market/orderbook/{pair}
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def mock_market_data_repository():
    """モックマーケットデータリポジトリ。"""
    from src.domain.entities.market_data import CurrencyPair, OHLCV, OrderBook, OrderBookEntry, Tick
    from src.domain.value_objects.timeframe import Timeframe

    repo = AsyncMock()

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
    repo.get_latest_tick = AsyncMock(return_value=tick)

    ohlcv = OHLCV(
        currency_pair=pair,
        timeframe=Timeframe.H1,
        open=Decimal("5000000"),
        high=Decimal("5100000"),
        low=Decimal("4900000"),
        close=Decimal("5050000"),
        volume=Decimal("10.5"),
        timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
        is_closed=True,
    )
    repo.get_ohlcv = AsyncMock(return_value=[ohlcv])

    orderbook = OrderBook(
        currency_pair=pair,
        bids=[OrderBookEntry(price=Decimal("4999000"), amount=Decimal("0.5"))],
        asks=[OrderBookEntry(price=Decimal("5001000"), amount=Decimal("0.3"))],
        timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
        exchange_id="coincheck",
    )
    repo.get_latest_orderbook = AsyncMock(return_value=orderbook)

    return repo


@pytest.fixture
def app_with_market(mock_market_data_repository):
    """マーケットデータコントローラーを持つ FastAPI アプリケーション。"""
    from src.adapters.controllers.market_data_controller import create_market_data_router

    app = FastAPI()
    router = create_market_data_router(
        market_data_repository=mock_market_data_repository,
    )
    app.include_router(router, prefix="/api/v1")
    return app


@pytest.fixture
def client(app_with_market):
    """テストクライアント。"""
    return TestClient(app_with_market)


class TestTickEndpoint:
    """GET /api/v1/market/ticks/{pair} のテスト。"""

    def test_get_tick_returns_200(self, client):
        """ティックデータ取得で 200 を返す。"""
        response = client.get("/api/v1/market/ticks/BTC-JPY")
        assert response.status_code == 200

    def test_get_tick_returns_tick_data(self, client):
        """ティックデータのフィールドが含まれる。"""
        response = client.get("/api/v1/market/ticks/BTC-JPY")
        data = response.json()
        assert "price" in data
        assert "symbol" in data
        assert "exchange_id" in data

    def test_get_tick_not_found_returns_404(self, client, mock_market_data_repository):
        """ティックデータが見つからない場合に 404 を返す。"""
        mock_market_data_repository.get_latest_tick.return_value = None
        response = client.get("/api/v1/market/ticks/UNKNOWN-JPY")
        assert response.status_code == 404

    def test_get_tick_calls_repository(self, client, mock_market_data_repository):
        """リポジトリの get_latest_tick が呼ばれる。"""
        client.get("/api/v1/market/ticks/BTC-JPY")
        mock_market_data_repository.get_latest_tick.assert_called_once()


class TestOHLCVEndpoint:
    """GET /api/v1/market/ohlcv/{pair} のテスト。"""

    def test_get_ohlcv_returns_200(self, client):
        """OHLCV データ取得で 200 を返す。"""
        response = client.get("/api/v1/market/ohlcv/BTC-JPY")
        assert response.status_code == 200

    def test_get_ohlcv_returns_list(self, client):
        """OHLCV データがリスト形式で返る。"""
        response = client.get("/api/v1/market/ohlcv/BTC-JPY")
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

    def test_get_ohlcv_accepts_timeframe_param(self, client, mock_market_data_repository):
        """timeframe クエリパラメータを受け付ける。"""
        response = client.get("/api/v1/market/ohlcv/BTC-JPY?timeframe=1h")
        assert response.status_code == 200

    def test_get_ohlcv_calls_repository(self, client, mock_market_data_repository):
        """リポジトリの get_ohlcv が呼ばれる。"""
        client.get("/api/v1/market/ohlcv/BTC-JPY")
        mock_market_data_repository.get_ohlcv.assert_called_once()


class TestOrderBookEndpoint:
    """GET /api/v1/market/orderbook/{pair} のテスト。"""

    def test_get_orderbook_returns_200(self, client):
        """板情報取得で 200 を返す。"""
        response = client.get("/api/v1/market/orderbook/BTC-JPY")
        assert response.status_code == 200

    def test_get_orderbook_has_bids_and_asks(self, client):
        """板情報に bids と asks が含まれる。"""
        response = client.get("/api/v1/market/orderbook/BTC-JPY")
        data = response.json()
        assert "bids" in data
        assert "asks" in data

    def test_get_orderbook_not_found_returns_404(self, client, mock_market_data_repository):
        """板情報が見つからない場合に 404 を返す。"""
        mock_market_data_repository.get_latest_orderbook.return_value = None
        response = client.get("/api/v1/market/orderbook/UNKNOWN-JPY")
        assert response.status_code == 404
