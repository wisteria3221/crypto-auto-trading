"""Portfolio entities: Position, Portfolio, Balance, PortfolioSnapshot, PnLRecord."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from src.domain.entities.market_data import CurrencyPair


class SnapshotPeriod(Enum):
    """Period granularity for portfolio snapshots."""

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


@dataclass
class Balance:
    """Exchange account balance for a single currency."""

    exchange_id: str
    currency: str
    free: Decimal
    used: Decimal
    total: Decimal
    updated_at: datetime


@dataclass
class Position:
    """An open trading position."""

    position_id: str
    currency_pair: CurrencyPair
    exchange_id: str
    side: str  # "LONG", "SHORT", "SPOT"
    quantity: Decimal
    entry_price: Decimal
    current_price: Decimal
    unrealized_pnl: Decimal
    stop_loss_price: Optional[Decimal]
    opened_at: datetime

    def calculate_pnl(self, current_price: Decimal) -> Decimal:
        """Calculate PnL at the given price."""
        if self.side == "SHORT":
            return self.quantity * (self.entry_price - current_price)
        # LONG or SPOT
        return self.quantity * (current_price - self.entry_price)


@dataclass
class PortfolioSnapshot:
    """Point-in-time snapshot of portfolio state."""

    snapshot_id: str
    portfolio_id: str
    total_equity: Decimal
    positions_summary: dict[str, Decimal]
    timestamp: datetime
    period: SnapshotPeriod


@dataclass
class PnLRecord:
    """Profit and loss record for a period."""

    record_id: str
    currency_pair: CurrencyPair
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    period: SnapshotPeriod
    start_date: datetime
    end_date: datetime


@dataclass
class Portfolio:
    """Aggregate portfolio across exchanges."""

    portfolio_id: str
    positions: list[Position]
    balances: dict[str, Balance]  # exchange_id -> Balance
    base_currency: str
    initial_capital: Decimal = Decimal("0")

    def total_equity(self) -> Decimal:
        """Total equity = sum of balances + unrealized PnL."""
        balance_total = sum(
            (b.total for b in self.balances.values()), Decimal("0")
        )
        unrealized = sum(
            (p.unrealized_pnl for p in self.positions), Decimal("0")
        )
        return balance_total + unrealized

    def roi(self) -> Decimal:
        """Return on investment relative to initial capital."""
        if self.initial_capital == 0:
            return Decimal("0")
        return (self.total_equity() - self.initial_capital) / self.initial_capital

    def annualized_return(self, start_date: datetime) -> Decimal:
        """Annualized return since start_date."""
        from datetime import timezone

        now = datetime.now(timezone.utc)
        days = max((now - start_date).days, 1)
        total_return = self.roi()
        if days >= 365:
            return total_return * Decimal(365) / Decimal(days)
        return total_return

    def max_drawdown(self, history: list[PortfolioSnapshot]) -> Decimal:
        """Maximum drawdown from peak equity in snapshot history."""
        if not history:
            return Decimal("0")
        peak = Decimal("0")
        max_dd = Decimal("0")
        for snapshot in history:
            if snapshot.total_equity > peak:
                peak = snapshot.total_equity
            if peak > 0:
                dd = (peak - snapshot.total_equity) / peak
                if dd > max_dd:
                    max_dd = dd
        return max_dd
