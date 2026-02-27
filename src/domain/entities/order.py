"""Order and trade entities: Order, Trade, CancelCondition."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from src.domain.entities.market_data import CurrencyPair
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType

_TERMINAL_STATUSES = frozenset({OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.FAILED})


@dataclass
class CancelCondition:
    """Conditions under which a pending order should be automatically cancelled."""

    max_age_seconds: Optional[int] = None
    max_price_deviation_percent: Optional[float] = None
    reference_price: Optional[Decimal] = None

    def is_met(self, current_price: Decimal, elapsed: timedelta) -> bool:
        """Check if any cancel condition is met."""
        if self.max_age_seconds is not None and elapsed.total_seconds() >= self.max_age_seconds:
            return True
        if (
            self.max_price_deviation_percent is not None
            and self.reference_price is not None
            and self.reference_price > 0
        ):
            deviation = abs(current_price - self.reference_price) / self.reference_price
            if float(deviation) >= self.max_price_deviation_percent:
                return True
        return False


@dataclass
class Order:
    """An order placed on an exchange."""

    order_id: str
    exchange_order_id: Optional[str]
    currency_pair: CurrencyPair
    order_type: OrderType
    side: OrderSide
    quantity: Decimal
    price: Optional[Decimal]
    stop_price: Optional[Decimal]
    status: OrderStatus
    filled_quantity: Decimal
    average_fill_price: Optional[Decimal]
    signal_id: Optional[str]
    exchange_id: str
    created_at: datetime
    updated_at: datetime
    error_message: Optional[str]
    cancel_condition: Optional[CancelCondition]

    def is_terminal(self) -> bool:
        """Whether the order is in a final state."""
        return self.status in _TERMINAL_STATUSES

    def remaining_quantity(self) -> Decimal:
        """Quantity yet to be filled."""
        return self.quantity - self.filled_quantity


@dataclass
class Trade:
    """A single trade execution (fill)."""

    trade_id: str
    order_id: str
    currency_pair: CurrencyPair
    side: OrderSide
    quantity: Decimal
    price: Decimal
    fee: Decimal
    fee_currency: str
    executed_at: datetime
    exchange_id: str
