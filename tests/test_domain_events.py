"""
Tests for domain events.
TDD Phase: RED -> GREEN for Task 2.7.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest


class TestDomainEventBase:
    """Test DomainEvent base class."""

    def test_base_class_exists(self):
        from src.domain.events.domain_events import DomainEvent

        assert DomainEvent is not None

    def test_base_has_event_id(self):
        from src.domain.events.domain_events import DomainEvent

        event = DomainEvent()
        assert hasattr(event, "event_id")
        assert event.event_id is not None

    def test_base_has_occurred_at(self):
        from src.domain.events.domain_events import DomainEvent

        event = DomainEvent()
        assert hasattr(event, "occurred_at")
        assert isinstance(event.occurred_at, datetime)

    def test_each_event_gets_unique_id(self):
        from src.domain.events.domain_events import DomainEvent

        e1 = DomainEvent()
        e2 = DomainEvent()
        assert e1.event_id != e2.event_id


class TestAllEventSubclasses:
    """Test all 13 domain event subclasses exist and inherit from DomainEvent."""

    EVENT_NAMES = [
        "MarketDataUpdated",
        "SignalGenerated",
        "OrderPlaced",
        "OrderFilled",
        "OrderCancelled",
        "OrderFailed",
        "StopLossTriggered",
        "DailyLossLimitReached",
        "AnomalyDetected",
        "TradingHalted",
        "ConfigUpdated",
        "ConnectionLost",
        "HealthCheckFailed",
    ]

    def test_all_events_importable(self):
        import src.domain.events.domain_events as mod

        for name in self.EVENT_NAMES:
            assert hasattr(mod, name), f"{name} must be defined in domain_events"

    def test_all_events_inherit_domain_event(self):
        import src.domain.events.domain_events as mod
        from src.domain.events.domain_events import DomainEvent

        for name in self.EVENT_NAMES:
            cls = getattr(mod, name)
            assert issubclass(cls, DomainEvent), f"{name} must inherit DomainEvent"


class TestMarketDataUpdated:
    """Test MarketDataUpdated event."""

    def test_creation(self):
        from src.domain.entities.market_data import CurrencyPair
        from src.domain.events.domain_events import MarketDataUpdated
        from src.domain.value_objects.timeframe import Timeframe

        pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        event = MarketDataUpdated(
            pair=pair,
            timeframe=Timeframe.H1,
            timestamp=datetime.now(timezone.utc),
        )
        assert event.pair == pair
        assert event.timeframe == Timeframe.H1
        assert event.event_id is not None


class TestOrderEvents:
    """Test order-related events."""

    def test_order_placed(self):
        from src.domain.events.domain_events import OrderPlaced

        event = OrderPlaced(order=None)
        assert hasattr(event, "order")

    def test_order_filled(self):
        from src.domain.events.domain_events import OrderFilled

        event = OrderFilled(order=None, trade=None)
        assert hasattr(event, "order")
        assert hasattr(event, "trade")

    def test_order_cancelled(self):
        from src.domain.events.domain_events import OrderCancelled

        event = OrderCancelled(order=None, reason="timeout")
        assert event.reason == "timeout"

    def test_order_failed(self):
        from src.domain.events.domain_events import OrderFailed

        event = OrderFailed(order=None, error="insufficient funds")
        assert event.error == "insufficient funds"


class TestRiskEvents:
    """Test risk-related events."""

    def test_stop_loss_triggered(self):
        from src.domain.events.domain_events import StopLossTriggered

        event = StopLossTriggered(position=None, order=None)
        assert hasattr(event, "position")

    def test_daily_loss_limit_reached(self):
        from src.domain.events.domain_events import DailyLossLimitReached

        event = DailyLossLimitReached(
            daily_pnl=Decimal("-15000"),
            limit=Decimal("10000"),
        )
        assert event.daily_pnl == Decimal("-15000")

    def test_anomaly_detected(self):
        from src.domain.events.domain_events import AnomalyDetected

        event = AnomalyDetected(anomaly=None)
        assert hasattr(event, "anomaly")

    def test_trading_halted(self):
        from src.domain.events.domain_events import TradingHalted

        event = TradingHalted(reason="flash crash detected")
        assert event.reason == "flash crash detected"


class TestSystemEvents:
    """Test system events."""

    def test_config_updated(self):
        from src.domain.events.domain_events import ConfigUpdated

        event = ConfigUpdated(
            field_path="risk.max_daily_loss",
            old_value="10000",
            new_value="15000",
        )
        assert event.field_path == "risk.max_daily_loss"

    def test_connection_lost(self):
        from src.domain.events.domain_events import ConnectionLost

        event = ConnectionLost(
            exchange_id="coincheck",
            timestamp=datetime.now(timezone.utc),
        )
        assert event.exchange_id == "coincheck"

    def test_health_check_failed(self):
        from src.domain.events.domain_events import HealthCheckFailed

        event = HealthCheckFailed(
            component="database",
            details="Connection timeout",
        )
        assert event.component == "database"
