"""Risk management entities: RiskRule, RiskContext, RiskEvaluationResult, AnomalyDetection."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

from src.domain.entities.market_data import CurrencyPair
from src.domain.value_objects.risk_types import AnomalyType, RiskRuleType, RiskScope, Severity

if TYPE_CHECKING:
    from src.domain.entities.order import Order
    from src.domain.entities.portfolio import Position


@dataclass
class RiskContext:
    """Context provided to risk rule evaluation."""

    current_positions: list[Position]
    pending_orders: list[Order]
    daily_pnl: Decimal
    total_equity: Decimal
    proposed_order: Optional[Order]
    current_prices: dict[CurrencyPair, Decimal]


@dataclass
class RiskEvaluationResult:
    """Result of evaluating risk rules against a context."""

    is_approved: bool
    violated_rules: list[RiskRule]
    rejection_reasons: list[str]
    warnings: list[str]


@dataclass
class RiskRule:
    """A risk management rule with threshold-based evaluation."""

    rule_id: str
    rule_type: RiskRuleType
    scope: RiskScope
    currency_pair: Optional[CurrencyPair]
    exchange_id: Optional[str]
    threshold: Decimal
    is_active: bool

    def evaluate(self, context: RiskContext) -> RiskEvaluationResult:
        """Evaluate this rule against the given context."""
        if self.rule_type == RiskRuleType.DAILY_LOSS_LIMIT:
            if abs(context.daily_pnl) >= self.threshold and context.daily_pnl < 0:
                return RiskEvaluationResult(
                    is_approved=False,
                    violated_rules=[self],
                    rejection_reasons=[
                        f"Daily loss {context.daily_pnl} exceeds limit {self.threshold}"
                    ],
                    warnings=[],
                )
        return RiskEvaluationResult(
            is_approved=True,
            violated_rules=[],
            rejection_reasons=[],
            warnings=[],
        )


@dataclass
class AnomalyDetection:
    """A detected market anomaly."""

    detection_type: AnomalyType
    currency_pair: CurrencyPair
    detected_at: datetime
    severity: Severity
    details: dict[str, Any]

    def should_halt_trading(self) -> bool:
        """Critical anomalies should halt trading."""
        return self.severity == Severity.CRITICAL
