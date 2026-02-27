"""Configuration entities: ExchangeConfig, TradingConfig, ConfigChange, RateLimitConfig."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from src.domain.entities.market_data import CurrencyPair


@dataclass
class RateLimitConfig:
    """Rate limit configuration for an exchange."""

    max_requests_per_second: int
    max_requests_per_minute: int
    burst_limit: int
    current_usage: int


@dataclass
class ConfigChange:
    """Record of a single configuration change."""

    changed_at: datetime
    field_path: str
    old_value: str
    new_value: str
    changed_by: str


@dataclass
class ExchangeConfig:
    """Configuration for an exchange connection."""

    exchange_id: str
    name: str
    is_active: bool
    api_key_encrypted: bytes
    api_secret_encrypted: bytes
    permissions: list[str]
    rate_limit: RateLimitConfig
    max_position_amount: Decimal
    ip_whitelist: Optional[list[str]]
    key_rotation_interval_days: int
    last_key_rotation: Optional[datetime]

    def needs_key_rotation(self) -> bool:
        """Check if API key rotation is overdue."""
        if self.last_key_rotation is None:
            return True
        elapsed = datetime.now(timezone.utc) - self.last_key_rotation
        return elapsed.days >= self.key_rotation_interval_days


@dataclass
class TradingConfig:
    """Central trading configuration with versioned changelog."""

    config_id: str
    target_pairs: list[CurrencyPair]
    active_strategies: list[str]
    risk_rules: list[Any]  # list[RiskRule] - avoid circular import
    notification_settings: Any  # Optional[NotificationConfig]
    version: int
    updated_at: datetime
    updated_by: str
    changelog: list[ConfigChange]
