"""Domain events for the crypto-auto-trading system."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from src.domain.entities.market_data import CurrencyPair
    from src.domain.entities.order import Order, Trade
    from src.domain.entities.portfolio import Position
    from src.domain.entities.risk import AnomalyDetection as AnomalyDetectionEntity
    from src.domain.entities.strategy import Signal
    from src.domain.value_objects.timeframe import Timeframe


def _new_id() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class DomainEvent:
    """Base class for all domain events."""

    event_id: str = field(default_factory=_new_id)
    occurred_at: datetime = field(default_factory=_now)


# --- Market data events ---


@dataclass
class MarketDataUpdated(DomainEvent):
    """Emitted when market data is updated."""

    pair: Optional[CurrencyPair] = None
    timeframe: Optional[Timeframe] = None
    timestamp: Optional[datetime] = None


# --- Signal events ---


@dataclass
class SignalGenerated(DomainEvent):
    """Emitted when a trading signal is generated."""

    signal: Optional[Signal] = None


# --- Order events ---


@dataclass
class OrderPlaced(DomainEvent):
    """Emitted when an order is placed."""

    order: Optional[Order] = None


@dataclass
class OrderFilled(DomainEvent):
    """Emitted when an order is fully filled."""

    order: Optional[Order] = None
    trade: Optional[Trade] = None


@dataclass
class OrderCancelled(DomainEvent):
    """Emitted when an order is cancelled."""

    order: Optional[Order] = None
    reason: str = ""


@dataclass
class OrderFailed(DomainEvent):
    """Emitted when an order fails."""

    order: Optional[Order] = None
    error: str = ""


# --- Risk events ---


@dataclass
class StopLossTriggered(DomainEvent):
    """Emitted when a stop-loss is triggered."""

    position: Optional[Position] = None
    order: Optional[Order] = None


@dataclass
class DailyLossLimitReached(DomainEvent):
    """Emitted when the daily loss limit is reached."""

    daily_pnl: Decimal = Decimal("0")
    limit: Decimal = Decimal("0")


@dataclass
class AnomalyDetected(DomainEvent):
    """Emitted when a market anomaly is detected."""

    anomaly: Optional[AnomalyDetectionEntity] = None


@dataclass
class TradingHalted(DomainEvent):
    """Emitted when trading is halted."""

    reason: str = ""


# --- System events ---


@dataclass
class ConfigUpdated(DomainEvent):
    """Emitted when configuration is updated."""

    field_path: str = ""
    old_value: str = ""
    new_value: str = ""


@dataclass
class ConnectionLost(DomainEvent):
    """Emitted when an exchange connection is lost."""

    exchange_id: str = ""
    timestamp: Optional[datetime] = None


@dataclass
class HealthCheckFailed(DomainEvent):
    """Emitted when a health check fails."""

    component: str = ""
    details: str = ""
