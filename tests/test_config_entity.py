"""
Tests for configuration entities.
TDD Phase: RED -> GREEN for Task 2.6.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest


class TestRateLimitConfig:
    """Test RateLimitConfig value object."""

    def test_creation(self):
        from src.domain.entities.config import RateLimitConfig

        cfg = RateLimitConfig(
            max_requests_per_second=10,
            max_requests_per_minute=300,
            burst_limit=20,
            current_usage=0,
        )
        assert cfg.max_requests_per_second == 10
        assert cfg.burst_limit == 20


class TestConfigChange:
    """Test ConfigChange value object."""

    def test_creation(self):
        from src.domain.entities.config import ConfigChange

        change = ConfigChange(
            changed_at=datetime.now(timezone.utc),
            field_path="risk_rules.max_daily_loss",
            old_value="10000",
            new_value="15000",
            changed_by="admin",
        )
        assert change.field_path == "risk_rules.max_daily_loss"
        assert change.old_value == "10000"


class TestExchangeConfig:
    """Test ExchangeConfig entity."""

    def test_creation(self):
        from src.domain.entities.config import ExchangeConfig, RateLimitConfig

        cfg = ExchangeConfig(
            exchange_id="coincheck",
            name="Coincheck",
            is_active=True,
            api_key_encrypted=b"encrypted_key",
            api_secret_encrypted=b"encrypted_secret",
            permissions=["READ", "TRADE"],
            rate_limit=RateLimitConfig(
                max_requests_per_second=10,
                max_requests_per_minute=300,
                burst_limit=20,
                current_usage=0,
            ),
            max_position_amount=Decimal("1000000"),
            ip_whitelist=None,
            key_rotation_interval_days=90,
            last_key_rotation=datetime.now(timezone.utc),
        )
        assert cfg.exchange_id == "coincheck"
        assert "READ" in cfg.permissions
        assert "TRADE" in cfg.permissions

    def test_needs_key_rotation_true(self):
        from src.domain.entities.config import ExchangeConfig, RateLimitConfig

        old_date = datetime.now(timezone.utc) - timedelta(days=100)
        cfg = ExchangeConfig(
            exchange_id="coincheck",
            name="Coincheck",
            is_active=True,
            api_key_encrypted=b"key",
            api_secret_encrypted=b"secret",
            permissions=["READ", "TRADE"],
            rate_limit=RateLimitConfig(
                max_requests_per_second=10,
                max_requests_per_minute=300,
                burst_limit=20,
                current_usage=0,
            ),
            max_position_amount=Decimal("1000000"),
            ip_whitelist=None,
            key_rotation_interval_days=90,
            last_key_rotation=old_date,
        )
        assert cfg.needs_key_rotation() is True

    def test_needs_key_rotation_false(self):
        from src.domain.entities.config import ExchangeConfig, RateLimitConfig

        recent_date = datetime.now(timezone.utc) - timedelta(days=10)
        cfg = ExchangeConfig(
            exchange_id="coincheck",
            name="Coincheck",
            is_active=True,
            api_key_encrypted=b"key",
            api_secret_encrypted=b"secret",
            permissions=["READ", "TRADE"],
            rate_limit=RateLimitConfig(
                max_requests_per_second=10,
                max_requests_per_minute=300,
                burst_limit=20,
                current_usage=0,
            ),
            max_position_amount=Decimal("1000000"),
            ip_whitelist=None,
            key_rotation_interval_days=90,
            last_key_rotation=recent_date,
        )
        assert cfg.needs_key_rotation() is False

    def test_needs_key_rotation_never_rotated(self):
        from src.domain.entities.config import ExchangeConfig, RateLimitConfig

        cfg = ExchangeConfig(
            exchange_id="coincheck",
            name="Coincheck",
            is_active=True,
            api_key_encrypted=b"key",
            api_secret_encrypted=b"secret",
            permissions=["READ"],
            rate_limit=RateLimitConfig(
                max_requests_per_second=10,
                max_requests_per_minute=300,
                burst_limit=20,
                current_usage=0,
            ),
            max_position_amount=Decimal("1000000"),
            ip_whitelist=None,
            key_rotation_interval_days=90,
            last_key_rotation=None,
        )
        assert cfg.needs_key_rotation() is True


class TestTradingConfig:
    """Test TradingConfig entity."""

    def test_creation(self):
        from src.domain.entities.config import ConfigChange, TradingConfig

        cfg = TradingConfig(
            config_id="cfg-001",
            target_pairs=[],
            active_strategies=["sma_crossover"],
            risk_rules=[],
            notification_settings=None,
            version=1,
            updated_at=datetime.now(timezone.utc),
            updated_by="admin",
            changelog=[],
        )
        assert cfg.config_id == "cfg-001"
        assert cfg.version == 1
        assert cfg.active_strategies == ["sma_crossover"]

    def test_changelog_tracking(self):
        from src.domain.entities.config import ConfigChange, TradingConfig

        changes = [
            ConfigChange(
                changed_at=datetime.now(timezone.utc),
                field_path="active_strategies",
                old_value="[]",
                new_value='["sma_crossover"]',
                changed_by="admin",
            ),
        ]
        cfg = TradingConfig(
            config_id="cfg-002",
            target_pairs=[],
            active_strategies=["sma_crossover"],
            risk_rules=[],
            notification_settings=None,
            version=2,
            updated_at=datetime.now(timezone.utc),
            updated_by="admin",
            changelog=changes,
        )
        assert len(cfg.changelog) == 1
        assert cfg.changelog[0].field_path == "active_strategies"
