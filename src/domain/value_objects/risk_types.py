"""Risk management value objects: RiskRuleType, RiskScope, Severity, AnomalyType."""
from enum import Enum


class RiskRuleType(Enum):
    """Types of risk rules."""

    MAX_LOSS_PER_TRADE = "max_loss_per_trade"
    DAILY_LOSS_LIMIT = "daily_loss_limit"
    POSITION_SIZE_LIMIT = "position_size_limit"
    MAX_LEVERAGE = "max_leverage"
    EXCHANGE_POSITION_LIMIT = "exchange_position_limit"


class RiskScope(Enum):
    """Scope at which a risk rule applies."""

    GLOBAL = "global"
    PER_PAIR = "per_pair"
    PER_EXCHANGE = "per_exchange"


class Severity(Enum):
    """Severity level for anomalies and alerts."""

    WARNING = "warning"
    CRITICAL = "critical"


class AnomalyType(Enum):
    """Types of market anomalies."""

    FLASH_CRASH = "flash_crash"
    EXTREME_VOLUME = "extreme_volume"
    SPREAD_ANOMALY = "spread_anomaly"
