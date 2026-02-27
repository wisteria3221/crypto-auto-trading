"""
Tests for risk management entities and value objects.
TDD Phase: RED -> GREEN for Task 2.4.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pytest


class TestRiskTypeEnums:
    """Test RiskRuleType, RiskScope, Severity, AnomalyType enums."""

    def test_risk_rule_type_members(self):
        from src.domain.value_objects.risk_types import RiskRuleType

        for name in [
            "MAX_LOSS_PER_TRADE",
            "DAILY_LOSS_LIMIT",
            "POSITION_SIZE_LIMIT",
            "MAX_LEVERAGE",
            "EXCHANGE_POSITION_LIMIT",
        ]:
            assert hasattr(RiskRuleType, name)

    def test_risk_scope_members(self):
        from src.domain.value_objects.risk_types import RiskScope

        for name in ["GLOBAL", "PER_PAIR", "PER_EXCHANGE"]:
            assert hasattr(RiskScope, name)

    def test_severity_members(self):
        from src.domain.value_objects.risk_types import Severity

        assert hasattr(Severity, "WARNING")
        assert hasattr(Severity, "CRITICAL")

    def test_anomaly_type_members(self):
        from src.domain.value_objects.risk_types import AnomalyType

        for name in ["FLASH_CRASH", "EXTREME_VOLUME", "SPREAD_ANOMALY"]:
            assert hasattr(AnomalyType, name)


class TestRiskContext:
    """Test RiskContext value object."""

    def test_creation(self):
        from src.domain.entities.risk import RiskContext

        ctx = RiskContext(
            current_positions=[],
            pending_orders=[],
            daily_pnl=Decimal("-500"),
            total_equity=Decimal("1000000"),
            proposed_order=None,
            current_prices={},
        )
        assert ctx.daily_pnl == Decimal("-500")
        assert ctx.total_equity == Decimal("1000000")


class TestRiskEvaluationResult:
    """Test RiskEvaluationResult value object."""

    def test_approved(self):
        from src.domain.entities.risk import RiskEvaluationResult

        result = RiskEvaluationResult(
            is_approved=True,
            violated_rules=[],
            rejection_reasons=[],
            warnings=[],
        )
        assert result.is_approved is True
        assert len(result.violated_rules) == 0

    def test_rejected(self):
        from src.domain.entities.risk import RiskEvaluationResult

        result = RiskEvaluationResult(
            is_approved=False,
            violated_rules=[],
            rejection_reasons=["Daily loss limit exceeded"],
            warnings=[],
        )
        assert result.is_approved is False
        assert len(result.rejection_reasons) == 1


class TestRiskRule:
    """Test RiskRule entity."""

    def test_creation(self):
        from src.domain.entities.risk import RiskRule
        from src.domain.value_objects.risk_types import RiskRuleType, RiskScope

        rule = RiskRule(
            rule_id="rule-001",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL,
            currency_pair=None,
            exchange_id=None,
            threshold=Decimal("10000"),
            is_active=True,
        )
        assert rule.rule_id == "rule-001"
        assert rule.is_active is True

    def test_evaluate_daily_loss_limit_approved(self):
        from src.domain.entities.risk import RiskContext, RiskRule
        from src.domain.value_objects.risk_types import RiskRuleType, RiskScope

        rule = RiskRule(
            rule_id="rule-002",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL,
            currency_pair=None,
            exchange_id=None,
            threshold=Decimal("10000"),
            is_active=True,
        )
        ctx = RiskContext(
            current_positions=[],
            pending_orders=[],
            daily_pnl=Decimal("-5000"),
            total_equity=Decimal("1000000"),
            proposed_order=None,
            current_prices={},
        )
        result = rule.evaluate(ctx)
        assert result.is_approved is True

    def test_evaluate_daily_loss_limit_violated(self):
        from src.domain.entities.risk import RiskContext, RiskRule
        from src.domain.value_objects.risk_types import RiskRuleType, RiskScope

        rule = RiskRule(
            rule_id="rule-003",
            rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL,
            currency_pair=None,
            exchange_id=None,
            threshold=Decimal("10000"),
            is_active=True,
        )
        ctx = RiskContext(
            current_positions=[],
            pending_orders=[],
            daily_pnl=Decimal("-15000"),
            total_equity=Decimal("1000000"),
            proposed_order=None,
            current_prices={},
        )
        result = rule.evaluate(ctx)
        assert result.is_approved is False
        assert len(result.violated_rules) > 0


class TestAnomalyDetection:
    """Test AnomalyDetection entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.risk import AnomalyDetection
        from src.domain.value_objects.risk_types import AnomalyType, Severity

        anomaly = AnomalyDetection(
            detection_type=AnomalyType.FLASH_CRASH,
            currency_pair=pair,
            detected_at=datetime.now(timezone.utc),
            severity=Severity.CRITICAL,
            details={"price_drop_percent": 0.15},
        )
        assert anomaly.detection_type == AnomalyType.FLASH_CRASH

    def test_should_halt_trading_critical(self, pair):
        from src.domain.entities.risk import AnomalyDetection
        from src.domain.value_objects.risk_types import AnomalyType, Severity

        anomaly = AnomalyDetection(
            detection_type=AnomalyType.FLASH_CRASH,
            currency_pair=pair,
            detected_at=datetime.now(timezone.utc),
            severity=Severity.CRITICAL,
            details={},
        )
        assert anomaly.should_halt_trading() is True

    def test_should_halt_trading_warning(self, pair):
        from src.domain.entities.risk import AnomalyDetection
        from src.domain.value_objects.risk_types import AnomalyType, Severity

        anomaly = AnomalyDetection(
            detection_type=AnomalyType.SPREAD_ANOMALY,
            currency_pair=pair,
            detected_at=datetime.now(timezone.utc),
            severity=Severity.WARNING,
            details={},
        )
        assert anomaly.should_halt_trading() is False
