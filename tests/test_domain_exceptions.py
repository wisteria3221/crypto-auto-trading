"""
Tests for domain exception hierarchy.
TDD Phase: RED -> GREEN for Task 2.8.
"""
import pytest


class TestDomainExceptionBase:
    """Test DomainException base class."""

    def test_base_class_exists(self):
        from src.domain.exceptions.domain_exceptions import DomainException

        assert issubclass(DomainException, Exception)

    def test_base_class_message(self):
        from src.domain.exceptions.domain_exceptions import DomainException

        exc = DomainException("something went wrong")
        assert str(exc) == "something went wrong"


class TestMarketDataExceptions:
    """Test MarketDataException hierarchy."""

    def test_market_data_exception_inherits_domain(self):
        from src.domain.exceptions.domain_exceptions import (
            DomainException,
            MarketDataException,
        )

        assert issubclass(MarketDataException, DomainException)

    def test_exchange_connection_error(self):
        from src.domain.exceptions.domain_exceptions import (
            ExchangeConnectionError,
            MarketDataException,
        )

        assert issubclass(ExchangeConnectionError, MarketDataException)

    def test_exchange_unavailable_error(self):
        from src.domain.exceptions.domain_exceptions import (
            ExchangeUnavailableError,
            MarketDataException,
        )

        assert issubclass(ExchangeUnavailableError, MarketDataException)

    def test_rate_limit_error(self):
        from src.domain.exceptions.domain_exceptions import (
            MarketDataException,
            RateLimitError,
        )

        assert issubclass(RateLimitError, MarketDataException)

    def test_data_validation_error(self):
        from src.domain.exceptions.domain_exceptions import (
            DataValidationError,
            MarketDataException,
        )

        assert issubclass(DataValidationError, MarketDataException)


class TestTradingExceptions:
    """Test TradingException hierarchy."""

    def test_trading_exception_inherits_domain(self):
        from src.domain.exceptions.domain_exceptions import (
            DomainException,
            TradingException,
        )

        assert issubclass(TradingException, DomainException)

    def test_insufficient_funds_error(self):
        from src.domain.exceptions.domain_exceptions import (
            InsufficientFundsError,
            TradingException,
        )

        assert issubclass(InsufficientFundsError, TradingException)

    def test_invalid_order_error(self):
        from src.domain.exceptions.domain_exceptions import (
            InvalidOrderError,
            TradingException,
        )

        assert issubclass(InvalidOrderError, TradingException)

    def test_order_execution_error(self):
        from src.domain.exceptions.domain_exceptions import (
            OrderExecutionError,
            TradingException,
        )

        assert issubclass(OrderExecutionError, TradingException)

    def test_strategy_evaluation_error(self):
        from src.domain.exceptions.domain_exceptions import (
            StrategyEvaluationError,
            TradingException,
        )

        assert issubclass(StrategyEvaluationError, TradingException)


class TestRiskExceptions:
    """Test RiskException hierarchy."""

    def test_risk_exception_inherits_domain(self):
        from src.domain.exceptions.domain_exceptions import (
            DomainException,
            RiskException,
        )

        assert issubclass(RiskException, DomainException)

    def test_risk_rule_violation_error(self):
        from src.domain.exceptions.domain_exceptions import (
            RiskException,
            RiskRuleViolationError,
        )

        assert issubclass(RiskRuleViolationError, RiskException)

    def test_daily_loss_limit_error(self):
        from src.domain.exceptions.domain_exceptions import (
            DailyLossLimitError,
            RiskException,
        )

        assert issubclass(DailyLossLimitError, RiskException)

    def test_anomaly_detected_error(self):
        from src.domain.exceptions.domain_exceptions import (
            AnomalyDetectedError,
            RiskException,
        )

        assert issubclass(AnomalyDetectedError, RiskException)


class TestSecurityExceptions:
    """Test SecurityException hierarchy."""

    def test_security_exception_inherits_domain(self):
        from src.domain.exceptions.domain_exceptions import (
            DomainException,
            SecurityException,
        )

        assert issubclass(SecurityException, DomainException)

    def test_exchange_auth_error(self):
        from src.domain.exceptions.domain_exceptions import (
            ExchangeAuthError,
            SecurityException,
        )

        assert issubclass(ExchangeAuthError, SecurityException)

    def test_authentication_failed_error(self):
        from src.domain.exceptions.domain_exceptions import (
            AuthenticationFailedError,
            SecurityException,
        )

        assert issubclass(AuthenticationFailedError, SecurityException)

    def test_encryption_error(self):
        from src.domain.exceptions.domain_exceptions import (
            EncryptionError,
            SecurityException,
        )

        assert issubclass(EncryptionError, SecurityException)


class TestConfigExceptions:
    """Test ConfigException hierarchy."""

    def test_config_exception_inherits_domain(self):
        from src.domain.exceptions.domain_exceptions import (
            ConfigException,
            DomainException,
        )

        assert issubclass(ConfigException, DomainException)

    def test_invalid_config_error(self):
        from src.domain.exceptions.domain_exceptions import (
            ConfigException,
            InvalidConfigError,
        )

        assert issubclass(InvalidConfigError, ConfigException)

    def test_config_not_found_error(self):
        from src.domain.exceptions.domain_exceptions import (
            ConfigException,
            ConfigNotFoundError,
        )

        assert issubclass(ConfigNotFoundError, ConfigException)


class TestExceptionsAreRaisable:
    """Test that exceptions can be raised and caught."""

    def test_raise_domain_exception(self):
        from src.domain.exceptions.domain_exceptions import DomainException

        with pytest.raises(DomainException):
            raise DomainException("test")

    def test_catch_child_as_domain(self):
        from src.domain.exceptions.domain_exceptions import (
            DomainException,
            InsufficientFundsError,
        )

        with pytest.raises(DomainException):
            raise InsufficientFundsError("not enough funds")

    def test_catch_child_as_category(self):
        from src.domain.exceptions.domain_exceptions import (
            RiskException,
            RiskRuleViolationError,
        )

        with pytest.raises(RiskException):
            raise RiskRuleViolationError("position too large")
