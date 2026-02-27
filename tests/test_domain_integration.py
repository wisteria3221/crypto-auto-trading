"""
Domain layer integration tests.
Task 2.9: Comprehensive tests for business logic across entities.
Covers PnL calculation, risk rule evaluation, order status transitions,
cancel condition judgment, and portfolio metric computation.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from src.domain.entities.market_data import CurrencyPair, OrderBook, OrderBookEntry, OHLCV, Tick
from src.domain.entities.order import CancelCondition, Order, Trade
from src.domain.entities.portfolio import (
    Balance,
    PnLRecord,
    Portfolio,
    PortfolioSnapshot,
    Position,
    SnapshotPeriod,
)
from src.domain.entities.risk import AnomalyDetection, RiskContext, RiskEvaluationResult, RiskRule
from src.domain.entities.strategy import (
    IndicatorResult,
    Signal,
    SignalType,
    StrategyParameter,
    TradingStrategy,
)
from src.domain.entities.config import ConfigChange, ExchangeConfig, RateLimitConfig, TradingConfig
from src.domain.events.domain_events import (
    AnomalyDetected,
    ConfigUpdated,
    ConnectionLost,
    DailyLossLimitReached,
    DomainEvent,
    HealthCheckFailed,
    MarketDataUpdated,
    OrderCancelled,
    OrderFailed,
    OrderFilled,
    OrderPlaced,
    SignalGenerated,
    StopLossTriggered,
    TradingHalted,
)
from src.domain.exceptions.domain_exceptions import (
    AnomalyDetectedError,
    DailyLossLimitError,
    DomainException,
    InsufficientFundsError,
    InvalidOrderError,
    RiskRuleViolationError,
)
from src.domain.value_objects.indicator_type import IndicatorType
from src.domain.value_objects.order_types import OrderSide, OrderStatus, OrderType
from src.domain.value_objects.risk_types import AnomalyType, RiskRuleType, RiskScope, Severity
from src.domain.value_objects.timeframe import Timeframe


@pytest.fixture
def btc_jpy():
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def eth_jpy():
    return CurrencyPair(base="ETH", quote="JPY", exchange_id="coincheck")


NOW = datetime.now(timezone.utc)


# ============================================================================
# PnL Calculation Tests
# ============================================================================


class TestPnLCalculation:
    """Integration tests for PnL calculation across Position and Portfolio."""

    def test_long_position_profit(self, btc_jpy):
        pos = Position(
            position_id="p1", currency_pair=btc_jpy, exchange_id="coincheck",
            side="LONG", quantity=Decimal("0.5"), entry_price=Decimal("5000000"),
            current_price=Decimal("5000000"), unrealized_pnl=Decimal("0"),
            stop_loss_price=None, opened_at=NOW,
        )
        assert pos.calculate_pnl(Decimal("5200000")) == Decimal("100000")

    def test_long_position_loss(self, btc_jpy):
        pos = Position(
            position_id="p2", currency_pair=btc_jpy, exchange_id="coincheck",
            side="LONG", quantity=Decimal("1.0"), entry_price=Decimal("5000000"),
            current_price=Decimal("5000000"), unrealized_pnl=Decimal("0"),
            stop_loss_price=None, opened_at=NOW,
        )
        assert pos.calculate_pnl(Decimal("4800000")) == Decimal("-200000")

    def test_short_position_profit(self, btc_jpy):
        pos = Position(
            position_id="p3", currency_pair=btc_jpy, exchange_id="coincheck",
            side="SHORT", quantity=Decimal("0.2"), entry_price=Decimal("5000000"),
            current_price=Decimal("5000000"), unrealized_pnl=Decimal("0"),
            stop_loss_price=None, opened_at=NOW,
        )
        assert pos.calculate_pnl(Decimal("4500000")) == Decimal("100000")

    def test_short_position_loss(self, btc_jpy):
        pos = Position(
            position_id="p4", currency_pair=btc_jpy, exchange_id="coincheck",
            side="SHORT", quantity=Decimal("0.1"), entry_price=Decimal("5000000"),
            current_price=Decimal("5000000"), unrealized_pnl=Decimal("0"),
            stop_loss_price=None, opened_at=NOW,
        )
        assert pos.calculate_pnl(Decimal("5500000")) == Decimal("-50000")

    def test_portfolio_equity_with_multiple_positions(self, btc_jpy, eth_jpy):
        positions = [
            Position(
                position_id="p1", currency_pair=btc_jpy, exchange_id="coincheck",
                side="LONG", quantity=Decimal("0.1"), entry_price=Decimal("5000000"),
                current_price=Decimal("5100000"), unrealized_pnl=Decimal("10000"),
                stop_loss_price=None, opened_at=NOW,
            ),
            Position(
                position_id="p2", currency_pair=eth_jpy, exchange_id="coincheck",
                side="LONG", quantity=Decimal("1.0"), entry_price=Decimal("300000"),
                current_price=Decimal("310000"), unrealized_pnl=Decimal("10000"),
                stop_loss_price=None, opened_at=NOW,
            ),
        ]
        portfolio = Portfolio(
            portfolio_id="port-1",
            positions=positions,
            balances={
                "coincheck": Balance(
                    exchange_id="coincheck", currency="JPY",
                    free=Decimal("400000"), used=Decimal("600000"),
                    total=Decimal("1000000"), updated_at=NOW,
                ),
            },
            base_currency="JPY",
            initial_capital=Decimal("1000000"),
        )
        # 1000000 + 10000 + 10000 = 1020000
        assert portfolio.total_equity() == Decimal("1020000")

    def test_portfolio_roi(self, btc_jpy):
        portfolio = Portfolio(
            portfolio_id="port-2",
            positions=[
                Position(
                    position_id="p1", currency_pair=btc_jpy, exchange_id="coincheck",
                    side="LONG", quantity=Decimal("0.1"), entry_price=Decimal("5000000"),
                    current_price=Decimal("5500000"), unrealized_pnl=Decimal("50000"),
                    stop_loss_price=None, opened_at=NOW,
                ),
            ],
            balances={
                "coincheck": Balance(
                    exchange_id="coincheck", currency="JPY",
                    free=Decimal("500000"), used=Decimal("500000"),
                    total=Decimal("1000000"), updated_at=NOW,
                ),
            },
            base_currency="JPY",
            initial_capital=Decimal("1000000"),
        )
        assert portfolio.roi() == Decimal("0.05")


# ============================================================================
# Risk Rule Evaluation Tests
# ============================================================================


class TestRiskRuleEvaluation:
    """Integration tests for risk rule evaluation against context."""

    def test_daily_loss_within_limit(self, btc_jpy):
        rule = RiskRule(
            rule_id="r1", rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL, currency_pair=None, exchange_id=None,
            threshold=Decimal("10000"), is_active=True,
        )
        ctx = RiskContext(
            current_positions=[], pending_orders=[],
            daily_pnl=Decimal("-5000"), total_equity=Decimal("1000000"),
            proposed_order=None, current_prices={},
        )
        result = rule.evaluate(ctx)
        assert result.is_approved is True
        assert len(result.violated_rules) == 0

    def test_daily_loss_exceeds_limit(self, btc_jpy):
        rule = RiskRule(
            rule_id="r2", rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL, currency_pair=None, exchange_id=None,
            threshold=Decimal("10000"), is_active=True,
        )
        ctx = RiskContext(
            current_positions=[], pending_orders=[],
            daily_pnl=Decimal("-12000"), total_equity=Decimal("1000000"),
            proposed_order=None, current_prices={},
        )
        result = rule.evaluate(ctx)
        assert result.is_approved is False
        assert len(result.violated_rules) == 1
        assert result.violated_rules[0].rule_id == "r2"

    def test_daily_loss_exactly_at_limit(self, btc_jpy):
        rule = RiskRule(
            rule_id="r3", rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL, currency_pair=None, exchange_id=None,
            threshold=Decimal("10000"), is_active=True,
        )
        ctx = RiskContext(
            current_positions=[], pending_orders=[],
            daily_pnl=Decimal("-10000"), total_equity=Decimal("1000000"),
            proposed_order=None, current_prices={},
        )
        result = rule.evaluate(ctx)
        assert result.is_approved is False

    def test_positive_pnl_always_approved(self, btc_jpy):
        rule = RiskRule(
            rule_id="r4", rule_type=RiskRuleType.DAILY_LOSS_LIMIT,
            scope=RiskScope.GLOBAL, currency_pair=None, exchange_id=None,
            threshold=Decimal("10000"), is_active=True,
        )
        ctx = RiskContext(
            current_positions=[], pending_orders=[],
            daily_pnl=Decimal("50000"), total_equity=Decimal("1000000"),
            proposed_order=None, current_prices={},
        )
        result = rule.evaluate(ctx)
        assert result.is_approved is True

    def test_anomaly_critical_halts_trading(self, btc_jpy):
        anomaly = AnomalyDetection(
            detection_type=AnomalyType.FLASH_CRASH,
            currency_pair=btc_jpy,
            detected_at=NOW,
            severity=Severity.CRITICAL,
            details={"drop_percent": 0.15},
        )
        assert anomaly.should_halt_trading() is True

    def test_anomaly_warning_does_not_halt(self, btc_jpy):
        anomaly = AnomalyDetection(
            detection_type=AnomalyType.EXTREME_VOLUME,
            currency_pair=btc_jpy,
            detected_at=NOW,
            severity=Severity.WARNING,
            details={"volume_spike": 3.5},
        )
        assert anomaly.should_halt_trading() is False


# ============================================================================
# Order Status Transition Tests
# ============================================================================


class TestOrderStatusTransitions:
    """Integration tests for order status transitions."""

    def _make_order(self, pair, status, filled=Decimal("0")):
        return Order(
            order_id="ord-1", exchange_order_id=None, currency_pair=pair,
            order_type=OrderType.LIMIT, side=OrderSide.BUY,
            quantity=Decimal("1.0"), price=Decimal("5000000"),
            stop_price=None, status=status, filled_quantity=filled,
            average_fill_price=None, signal_id=None, exchange_id="coincheck",
            created_at=NOW, updated_at=NOW, error_message=None,
            cancel_condition=None,
        )

    def test_pending_is_not_terminal(self, btc_jpy):
        order = self._make_order(btc_jpy, OrderStatus.PENDING)
        assert order.is_terminal() is False
        assert order.remaining_quantity() == Decimal("1.0")

    def test_submitted_is_not_terminal(self, btc_jpy):
        order = self._make_order(btc_jpy, OrderStatus.SUBMITTED)
        assert order.is_terminal() is False

    def test_partial_fill(self, btc_jpy):
        order = self._make_order(btc_jpy, OrderStatus.PARTIAL, filled=Decimal("0.4"))
        assert order.is_terminal() is False
        assert order.remaining_quantity() == Decimal("0.6")

    def test_filled_is_terminal(self, btc_jpy):
        order = self._make_order(btc_jpy, OrderStatus.FILLED, filled=Decimal("1.0"))
        assert order.is_terminal() is True
        assert order.remaining_quantity() == Decimal("0")

    def test_cancelled_is_terminal(self, btc_jpy):
        order = self._make_order(btc_jpy, OrderStatus.CANCELLED)
        assert order.is_terminal() is True

    def test_failed_is_terminal(self, btc_jpy):
        order = self._make_order(btc_jpy, OrderStatus.FAILED)
        assert order.is_terminal() is True


# ============================================================================
# Cancel Condition Tests
# ============================================================================


class TestCancelConditionJudgment:
    """Integration tests for cancel condition evaluation."""

    def test_age_exceeded(self):
        cond = CancelCondition(max_age_seconds=120)
        assert cond.is_met(Decimal("5000000"), timedelta(seconds=180)) is True

    def test_age_not_exceeded(self):
        cond = CancelCondition(max_age_seconds=120)
        assert cond.is_met(Decimal("5000000"), timedelta(seconds=60)) is False

    def test_price_deviation_exceeded(self):
        cond = CancelCondition(
            max_price_deviation_percent=0.03,
            reference_price=Decimal("5000000"),
        )
        # 5% deviation
        assert cond.is_met(Decimal("5250000"), timedelta(seconds=0)) is True

    def test_price_deviation_within(self):
        cond = CancelCondition(
            max_price_deviation_percent=0.05,
            reference_price=Decimal("5000000"),
        )
        # 1% deviation
        assert cond.is_met(Decimal("5050000"), timedelta(seconds=0)) is False

    def test_combined_conditions_age_triggers(self):
        cond = CancelCondition(
            max_age_seconds=60,
            max_price_deviation_percent=0.10,
            reference_price=Decimal("5000000"),
        )
        # age exceeded, price within
        assert cond.is_met(Decimal("5010000"), timedelta(seconds=120)) is True

    def test_combined_conditions_price_triggers(self):
        cond = CancelCondition(
            max_age_seconds=300,
            max_price_deviation_percent=0.02,
            reference_price=Decimal("5000000"),
        )
        # age within, price exceeded (4% deviation)
        assert cond.is_met(Decimal("5200000"), timedelta(seconds=10)) is True

    def test_no_conditions_never_met(self):
        cond = CancelCondition()
        assert cond.is_met(Decimal("9999999"), timedelta(days=365)) is False


# ============================================================================
# Portfolio Metrics Tests
# ============================================================================


class TestPortfolioMetrics:
    """Integration tests for portfolio metric computation."""

    def test_max_drawdown_calculation(self):
        history = [
            PortfolioSnapshot("s1", "p1", Decimal("100000"), {}, NOW - timedelta(days=4), SnapshotPeriod.DAILY),
            PortfolioSnapshot("s2", "p1", Decimal("120000"), {}, NOW - timedelta(days=3), SnapshotPeriod.DAILY),
            PortfolioSnapshot("s3", "p1", Decimal("90000"), {}, NOW - timedelta(days=2), SnapshotPeriod.DAILY),
            PortfolioSnapshot("s4", "p1", Decimal("110000"), {}, NOW - timedelta(days=1), SnapshotPeriod.DAILY),
            PortfolioSnapshot("s5", "p1", Decimal("95000"), {}, NOW, SnapshotPeriod.DAILY),
        ]
        portfolio = Portfolio(
            portfolio_id="p1", positions=[], balances={},
            base_currency="JPY", initial_capital=Decimal("100000"),
        )
        dd = portfolio.max_drawdown(history)
        # Peak 120000, trough 90000 -> dd = 30000/120000 = 0.25
        assert dd == Decimal("30000") / Decimal("120000")

    def test_max_drawdown_monotonically_increasing(self):
        history = [
            PortfolioSnapshot("s1", "p1", Decimal("100000"), {}, NOW - timedelta(days=2), SnapshotPeriod.DAILY),
            PortfolioSnapshot("s2", "p1", Decimal("110000"), {}, NOW - timedelta(days=1), SnapshotPeriod.DAILY),
            PortfolioSnapshot("s3", "p1", Decimal("120000"), {}, NOW, SnapshotPeriod.DAILY),
        ]
        portfolio = Portfolio(
            portfolio_id="p1", positions=[], balances={},
            base_currency="JPY", initial_capital=Decimal("100000"),
        )
        assert portfolio.max_drawdown(history) == Decimal("0")

    def test_roi_zero_profit(self):
        portfolio = Portfolio(
            portfolio_id="p1", positions=[],
            balances={
                "coincheck": Balance("coincheck", "JPY", Decimal("500000"), Decimal("500000"), Decimal("1000000"), NOW),
            },
            base_currency="JPY", initial_capital=Decimal("1000000"),
        )
        assert portfolio.roi() == Decimal("0")

    def test_roi_with_loss(self, btc_jpy):
        portfolio = Portfolio(
            portfolio_id="p1",
            positions=[
                Position("p1", btc_jpy, "coincheck", "LONG", Decimal("0.1"),
                         Decimal("5000000"), Decimal("4500000"), Decimal("-50000"), None, NOW),
            ],
            balances={
                "coincheck": Balance("coincheck", "JPY", Decimal("400000"), Decimal("500000"), Decimal("900000"), NOW),
            },
            base_currency="JPY", initial_capital=Decimal("1000000"),
        )
        # equity = 900000 + (-50000) = 850000, roi = (850000-1000000)/1000000 = -0.15
        assert portfolio.roi() == Decimal("-0.15")


# ============================================================================
# Strategy Validation Tests
# ============================================================================


class TestStrategyValidation:
    """Integration tests for strategy parameter validation."""

    def test_valid_parameters(self, btc_jpy):
        strategy = TradingStrategy(
            strategy_id="sma", name="SMA Cross", description="",
            parameters={
                "short": StrategyParameter("short", 20, "short period", 5.0, 100.0),
                "long": StrategyParameter("long", 50, "long period", 10.0, 200.0),
            },
            target_pairs=[btc_jpy], target_timeframes=[Timeframe.H1],
            is_active=True, created_at=NOW, updated_at=NOW,
        )
        assert strategy.validate_parameters() is True

    def test_parameter_below_min(self, btc_jpy):
        strategy = TradingStrategy(
            strategy_id="sma", name="SMA Cross", description="",
            parameters={
                "short": StrategyParameter("short", 2, "short period", 5.0, 100.0),
            },
            target_pairs=[btc_jpy], target_timeframes=[Timeframe.H1],
            is_active=True, created_at=NOW, updated_at=NOW,
        )
        assert strategy.validate_parameters() is False

    def test_parameter_above_max(self, btc_jpy):
        strategy = TradingStrategy(
            strategy_id="sma", name="SMA Cross", description="",
            parameters={
                "short": StrategyParameter("short", 150, "short period", 5.0, 100.0),
            },
            target_pairs=[btc_jpy], target_timeframes=[Timeframe.H1],
            is_active=True, created_at=NOW, updated_at=NOW,
        )
        assert strategy.validate_parameters() is False

    def test_string_parameter_no_range_check(self, btc_jpy):
        strategy = TradingStrategy(
            strategy_id="custom", name="Custom", description="",
            parameters={
                "mode": StrategyParameter("mode", "aggressive", "trading mode"),
            },
            target_pairs=[btc_jpy], target_timeframes=[Timeframe.H1],
            is_active=True, created_at=NOW, updated_at=NOW,
        )
        assert strategy.validate_parameters() is True

    def test_signal_validity(self, btc_jpy):
        valid_signal = Signal(
            signal_id="s1", strategy_id="sma", currency_pair=btc_jpy,
            signal_type=SignalType.BUY, recommended_quantity=Decimal("0.01"),
            confidence=0.8, price_at_signal=Decimal("5000000"),
            generated_at=NOW, metadata={},
        )
        assert valid_signal.is_valid() is True

        invalid_signal = Signal(
            signal_id="s2", strategy_id="sma", currency_pair=btc_jpy,
            signal_type=SignalType.SELL, recommended_quantity=Decimal("0.01"),
            confidence=0.0, price_at_signal=Decimal("5000000"),
            generated_at=NOW, metadata={},
        )
        assert invalid_signal.is_valid() is False


# ============================================================================
# Config Key Rotation Tests
# ============================================================================


class TestConfigKeyRotation:
    """Integration tests for ExchangeConfig key rotation logic."""

    def test_needs_rotation_when_overdue(self):
        cfg = ExchangeConfig(
            exchange_id="coincheck", name="Coincheck", is_active=True,
            api_key_encrypted=b"k", api_secret_encrypted=b"s",
            permissions=["READ", "TRADE"],
            rate_limit=RateLimitConfig(10, 300, 20, 0),
            max_position_amount=Decimal("1000000"),
            ip_whitelist=None, key_rotation_interval_days=90,
            last_key_rotation=NOW - timedelta(days=91),
        )
        assert cfg.needs_key_rotation() is True

    def test_no_rotation_needed_when_recent(self):
        cfg = ExchangeConfig(
            exchange_id="coincheck", name="Coincheck", is_active=True,
            api_key_encrypted=b"k", api_secret_encrypted=b"s",
            permissions=["READ", "TRADE"],
            rate_limit=RateLimitConfig(10, 300, 20, 0),
            max_position_amount=Decimal("1000000"),
            ip_whitelist=None, key_rotation_interval_days=90,
            last_key_rotation=NOW - timedelta(days=30),
        )
        assert cfg.needs_key_rotation() is False

    def test_needs_rotation_when_never_rotated(self):
        cfg = ExchangeConfig(
            exchange_id="coincheck", name="Coincheck", is_active=True,
            api_key_encrypted=b"k", api_secret_encrypted=b"s",
            permissions=["READ"],
            rate_limit=RateLimitConfig(10, 300, 20, 0),
            max_position_amount=Decimal("1000000"),
            ip_whitelist=None, key_rotation_interval_days=90,
            last_key_rotation=None,
        )
        assert cfg.needs_key_rotation() is True


# ============================================================================
# Exception Hierarchy Tests
# ============================================================================


class TestExceptionHierarchyCatchPatterns:
    """Test that exceptions follow proper catch hierarchy."""

    def test_catch_all_domain_exceptions(self):
        exceptions = [
            InsufficientFundsError("no funds"),
            RiskRuleViolationError("rule violated"),
            AnomalyDetectedError("flash crash"),
        ]
        for exc in exceptions:
            with pytest.raises(DomainException):
                raise exc

    def test_risk_exception_catches_subtypes(self):
        from src.domain.exceptions.domain_exceptions import RiskException

        subtypes = [RiskRuleViolationError, DailyLossLimitError, AnomalyDetectedError]
        for cls in subtypes:
            with pytest.raises(RiskException):
                raise cls("test")

    def test_trading_exception_catches_subtypes(self):
        from src.domain.exceptions.domain_exceptions import TradingException

        subtypes = [InsufficientFundsError, InvalidOrderError]
        for cls in subtypes:
            with pytest.raises(TradingException):
                raise cls("test")
