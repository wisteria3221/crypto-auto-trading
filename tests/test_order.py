"""
Tests for order/trade entities and order type value objects.
TDD Phase: RED -> GREEN for Task 2.3.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest


class TestOrderTypeEnums:
    """Test OrderType, OrderSide, OrderStatus enums."""

    def test_order_type_members(self):
        from src.domain.value_objects.order_types import OrderType

        assert hasattr(OrderType, "MARKET")
        assert hasattr(OrderType, "LIMIT")
        assert hasattr(OrderType, "STOP_LIMIT")

    def test_order_side_members(self):
        from src.domain.value_objects.order_types import OrderSide

        assert hasattr(OrderSide, "BUY")
        assert hasattr(OrderSide, "SELL")

    def test_order_status_members(self):
        from src.domain.value_objects.order_types import OrderStatus

        for name in ["PENDING", "SUBMITTED", "PARTIAL", "FILLED", "CANCELLED", "FAILED"]:
            assert hasattr(OrderStatus, name), f"OrderStatus must have {name}"


class TestCancelCondition:
    """Test CancelCondition value object."""

    def test_creation_with_max_age(self):
        from src.domain.entities.order import CancelCondition

        cond = CancelCondition(max_age_seconds=300)
        assert cond.max_age_seconds == 300
        assert cond.max_price_deviation_percent is None

    def test_creation_with_price_deviation(self):
        from src.domain.entities.order import CancelCondition

        cond = CancelCondition(max_price_deviation_percent=0.05)
        assert cond.max_price_deviation_percent == 0.05

    def test_is_met_age_exceeded(self):
        from src.domain.entities.order import CancelCondition

        cond = CancelCondition(max_age_seconds=60)
        elapsed = timedelta(seconds=120)
        assert cond.is_met(current_price=Decimal("5000000"), elapsed=elapsed) is True

    def test_is_met_age_not_exceeded(self):
        from src.domain.entities.order import CancelCondition

        cond = CancelCondition(max_age_seconds=300)
        elapsed = timedelta(seconds=60)
        assert cond.is_met(current_price=Decimal("5000000"), elapsed=elapsed) is False

    def test_is_met_price_deviation_exceeded(self):
        from src.domain.entities.order import CancelCondition

        cond = CancelCondition(
            max_price_deviation_percent=0.05,
            reference_price=Decimal("5000000"),
        )
        # 10% deviation
        current_price = Decimal("5500000")
        elapsed = timedelta(seconds=0)
        assert cond.is_met(current_price=current_price, elapsed=elapsed) is True

    def test_is_met_price_deviation_not_exceeded(self):
        from src.domain.entities.order import CancelCondition

        cond = CancelCondition(
            max_price_deviation_percent=0.05,
            reference_price=Decimal("5000000"),
        )
        # 1% deviation
        current_price = Decimal("5050000")
        elapsed = timedelta(seconds=0)
        assert cond.is_met(current_price=current_price, elapsed=elapsed) is False

    def test_is_met_no_conditions(self):
        from src.domain.entities.order import CancelCondition

        cond = CancelCondition()
        elapsed = timedelta(seconds=9999)
        assert cond.is_met(current_price=Decimal("5000000"), elapsed=elapsed) is False


class TestOrder:
    """Test Order entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        order = Order(
            order_id="ord-001",
            exchange_order_id=None,
            currency_pair=pair,
            order_type=OrderType.MARKET,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=None,
            stop_price=None,
            status=OrderStatus.PENDING,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id="sig-001",
            exchange_id="coincheck",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        assert order.order_id == "ord-001"
        assert order.status == OrderStatus.PENDING

    def test_is_terminal_filled(self, pair):
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        order = Order(
            order_id="ord-002",
            exchange_order_id="exch-002",
            currency_pair=pair,
            order_type=OrderType.LIMIT,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=Decimal("5000000"),
            stop_price=None,
            status=OrderStatus.FILLED,
            filled_quantity=Decimal("0.01"),
            average_fill_price=Decimal("5000000"),
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        assert order.is_terminal() is True

    def test_is_terminal_pending(self, pair):
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        order = Order(
            order_id="ord-003",
            exchange_order_id=None,
            currency_pair=pair,
            order_type=OrderType.MARKET,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=None,
            stop_price=None,
            status=OrderStatus.PENDING,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        assert order.is_terminal() is False

    def test_is_terminal_cancelled(self, pair):
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        order = Order(
            order_id="ord-004",
            exchange_order_id=None,
            currency_pair=pair,
            order_type=OrderType.MARKET,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=None,
            stop_price=None,
            status=OrderStatus.CANCELLED,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        assert order.is_terminal() is True

    def test_remaining_quantity_none_filled(self, pair):
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        order = Order(
            order_id="ord-005",
            exchange_order_id=None,
            currency_pair=pair,
            order_type=OrderType.LIMIT,
            side=OrderSide.BUY,
            quantity=Decimal("1.0"),
            price=Decimal("5000000"),
            stop_price=None,
            status=OrderStatus.SUBMITTED,
            filled_quantity=Decimal("0"),
            average_fill_price=None,
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        assert order.remaining_quantity() == Decimal("1.0")

    def test_remaining_quantity_partial(self, pair):
        from src.domain.entities.order import Order
        from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

        order = Order(
            order_id="ord-006",
            exchange_order_id="exch-006",
            currency_pair=pair,
            order_type=OrderType.LIMIT,
            side=OrderSide.SELL,
            quantity=Decimal("1.0"),
            price=Decimal("5000000"),
            stop_price=None,
            status=OrderStatus.PARTIAL,
            filled_quantity=Decimal("0.3"),
            average_fill_price=Decimal("5000000"),
            signal_id=None,
            exchange_id="coincheck",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            error_message=None,
            cancel_condition=None,
        )
        assert order.remaining_quantity() == Decimal("0.7")


class TestTrade:
    """Test Trade entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.order import Trade
        from src.domain.value_objects.order_types import OrderSide

        trade = Trade(
            trade_id="trd-001",
            order_id="ord-001",
            currency_pair=pair,
            side=OrderSide.BUY,
            quantity=Decimal("0.01"),
            price=Decimal("5000000"),
            fee=Decimal("50"),
            fee_currency="JPY",
            executed_at=datetime.now(timezone.utc),
            exchange_id="coincheck",
        )
        assert trade.trade_id == "trd-001"
        assert isinstance(trade.fee, Decimal)
