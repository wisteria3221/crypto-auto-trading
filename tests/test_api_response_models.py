"""
タスク 18.1: 全エンティティのレスポンスモデルのテスト。

FastAPI Pydantic レスポンスモデルが正しく定義・動作することを検証する。
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest


class TestTickResponseModel:
    """TickResponse モデルのテスト。"""

    def test_tick_response_has_required_fields(self):
        """TickResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import TickResponse

        response = TickResponse(
            exchange_id="coincheck",
            symbol="BTC/JPY",
            price=Decimal("5000000"),
            volume=Decimal("0.01"),
            bid=Decimal("4999000"),
            ask=Decimal("5001000"),
            timestamp=datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        )
        assert response.exchange_id == "coincheck"
        assert response.symbol == "BTC/JPY"
        assert response.price == Decimal("5000000")

    def test_tick_response_serializes_to_dict(self):
        """TickResponse が辞書にシリアライズできる。"""
        from src.adapters.controllers.response_models import TickResponse

        response = TickResponse(
            exchange_id="coincheck",
            symbol="BTC/JPY",
            price=Decimal("5000000"),
            volume=Decimal("0.01"),
            bid=Decimal("4999000"),
            ask=Decimal("5001000"),
            timestamp=datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        )
        data = response.model_dump()
        assert "price" in data
        assert "timestamp" in data


class TestOHLCVResponseModel:
    """OHLCVResponse モデルのテスト。"""

    def test_ohlcv_response_has_required_fields(self):
        """OHLCVResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import OHLCVResponse

        response = OHLCVResponse(
            exchange_id="coincheck",
            symbol="BTC/JPY",
            timeframe="1h",
            open=Decimal("5000000"),
            high=Decimal("5100000"),
            low=Decimal("4900000"),
            close=Decimal("5050000"),
            volume=Decimal("10.5"),
            timestamp=datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            is_closed=True,
        )
        assert response.timeframe == "1h"
        assert response.is_closed is True


class TestOrderBookResponseModel:
    """OrderBookResponse モデルのテスト。"""

    def test_orderbook_response_has_bids_and_asks(self):
        """OrderBookResponse に bids と asks が存在する。"""
        from src.adapters.controllers.response_models import OrderBookEntryResponse, OrderBookResponse

        entry = OrderBookEntryResponse(price=Decimal("5000000"), amount=Decimal("0.5"))
        response = OrderBookResponse(
            exchange_id="coincheck",
            symbol="BTC/JPY",
            bids=[entry],
            asks=[entry],
            timestamp=datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        )
        assert len(response.bids) == 1
        assert len(response.asks) == 1


class TestOrderResponseModel:
    """OrderResponse モデルのテスト。"""

    def test_order_response_has_required_fields(self):
        """OrderResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import OrderResponse

        response = OrderResponse(
            order_id="ord-001",
            exchange_order_id=None,
            symbol="BTC/JPY",
            order_type="market",
            side="buy",
            quantity=Decimal("0.001"),
            price=None,
            status="pending",
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            exchange_id="coincheck",
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        assert response.order_id == "ord-001"
        assert response.status == "pending"


class TestStrategyResponseModel:
    """StrategyResponse モデルのテスト。"""

    def test_strategy_response_has_required_fields(self):
        """StrategyResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import StrategyResponse

        response = StrategyResponse(
            strategy_id="sma-001",
            name="SMA Crossover",
            description="Simple moving average crossover strategy",
            parameters={"short_period": 10, "long_period": 30},
            is_active=True,
            target_pairs=["BTC/JPY"],
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        assert response.strategy_id == "sma-001"
        assert response.is_active is True


class TestRiskRuleResponseModel:
    """RiskRuleResponse モデルのテスト。"""

    def test_risk_rule_response_has_required_fields(self):
        """RiskRuleResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import RiskRuleResponse

        response = RiskRuleResponse(
            rule_id="rule-001",
            rule_type="daily_loss_limit",
            scope="global",
            threshold=Decimal("100000"),
            is_active=True,
        )
        assert response.rule_id == "rule-001"
        assert response.is_active is True


class TestRiskStatusResponseModel:
    """RiskStatusResponse モデルのテスト。"""

    def test_risk_status_response_has_required_fields(self):
        """RiskStatusResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import RiskStatusResponse

        response = RiskStatusResponse(
            is_trading_halted=False,
            daily_pnl=Decimal("-5000"),
            active_rules_count=3,
            violations=[],
        )
        assert response.is_trading_halted is False
        assert response.active_rules_count == 3


class TestConfigResponseModel:
    """ConfigResponse モデルのテスト。"""

    def test_config_response_has_required_fields(self):
        """ConfigResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import ConfigResponse

        response = ConfigResponse(
            config_id="cfg-001",
            target_pairs=["BTC/JPY"],
            active_strategies=["sma-001"],
            version=1,
            updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            updated_by="admin",
        )
        assert response.config_id == "cfg-001"
        assert response.version == 1


class TestHealthResponseModel:
    """HealthResponse モデルのテスト。"""

    def test_health_response_has_required_fields(self):
        """HealthResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import HealthResponse

        response = HealthResponse(
            status="healthy",
            components={"database": "ok", "redis": "ok"},
            timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        assert response.status == "healthy"


class TestAuthTokenResponseModel:
    """AuthTokenResponse モデルのテスト。"""

    def test_auth_token_response_has_required_fields(self):
        """AuthTokenResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import AuthTokenResponse

        response = AuthTokenResponse(
            access_token="eyJ...",
            refresh_token="eyJ...",
            token_type="bearer",
        )
        assert response.token_type == "bearer"
        assert response.access_token == "eyJ..."


class TestPortfolioResponseModel:
    """PortfolioResponse モデルのテスト。"""

    def test_portfolio_response_has_required_fields(self):
        """PortfolioResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import PortfolioResponse

        response = PortfolioResponse(
            portfolio_id="port-001",
            total_equity=Decimal("1000000"),
            positions=[],
            balances={},
            base_currency="JPY",
        )
        assert response.portfolio_id == "port-001"
        assert response.base_currency == "JPY"


class TestSystemStatusResponseModel:
    """SystemStatusResponse モデルのテスト。"""

    def test_system_status_response_has_required_fields(self):
        """SystemStatusResponse に必要なフィールドが存在する。"""
        from src.adapters.controllers.response_models import SystemStatusResponse

        response = SystemStatusResponse(
            is_running=True,
            message="System is running",
        )
        assert response.is_running is True


class TestFromDomainEntityConverters:
    """ドメインエンティティからレスポンスモデルへの変換テスト。"""

    def test_tick_response_from_domain(self):
        """Tick エンティティから TickResponse を生成できる。"""
        from src.adapters.controllers.response_models import TickResponse
        from src.domain.entities.market_data import CurrencyPair, Tick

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
        response = TickResponse.from_domain(tick)
        assert response.symbol == "BTC/JPY"
        assert response.price == Decimal("5000000")
        assert response.exchange_id == "coincheck"

    def test_order_response_from_domain(self):
        """Order エンティティから OrderResponse を生成できる。"""
        from src.adapters.controllers.response_models import OrderResponse
        from src.domain.entities.market_data import CurrencyPair
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        order = Order(
            order_id="ord-001",
            exchange_order_id=None,
            currency_pair=pair,
            order_type=OrderType.MARKET,
            side=OrderSide.BUY,
            quantity=Decimal("0.001"),
            price=None,
            stop_price=None,
            status=OrderStatus.PENDING,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            updated_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        response = OrderResponse.from_domain(order)
        assert response.order_id == "ord-001"
        assert response.side == "buy"
        assert response.status == "pending"
