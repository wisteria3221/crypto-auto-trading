"""Domain exception hierarchy for the crypto-auto-trading system."""


class DomainException(Exception):
    """Base exception for all domain errors."""


# --- Market Data Exceptions ---


class MarketDataException(DomainException):
    """Base for market data related errors."""


class ExchangeConnectionError(MarketDataException):
    """Exchange connection failure."""


class ExchangeUnavailableError(MarketDataException):
    """Exchange is unavailable."""


class RateLimitError(MarketDataException):
    """Rate limit exceeded."""


class DataValidationError(MarketDataException):
    """Data validation failure."""


# --- Trading Exceptions ---


class TradingException(DomainException):
    """Base for trading related errors."""


class InsufficientFundsError(TradingException):
    """Insufficient funds for order."""


class InvalidOrderError(TradingException):
    """Invalid order parameters."""


class OrderExecutionError(TradingException):
    """Order execution failure."""


class StrategyEvaluationError(TradingException):
    """Strategy evaluation failure."""


# --- Risk Exceptions ---


class RiskException(DomainException):
    """Base for risk management errors."""


class RiskRuleViolationError(RiskException):
    """Risk rule violated."""


class DailyLossLimitError(RiskException):
    """Daily loss limit exceeded."""


class AnomalyDetectedError(RiskException):
    """Market anomaly detected."""


# --- Security Exceptions ---


class SecurityException(DomainException):
    """Base for security related errors."""


class ExchangeAuthError(SecurityException):
    """Exchange authentication failure."""


class AuthenticationFailedError(SecurityException):
    """System authentication failure."""


class EncryptionError(SecurityException):
    """Encryption or decryption failure."""


# --- Config Exceptions ---


class ConfigException(DomainException):
    """Base for configuration errors."""


class InvalidConfigError(ConfigException):
    """Invalid configuration value."""


class ConfigNotFoundError(ConfigException):
    """Configuration not found."""
