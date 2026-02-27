"""
Tests for Pydantic Settings configuration.
TDD Phase 1: RED - Tests for Task 1.4.
Verifies src/config/settings.py with environment variable bindings.
"""
import os
import pytest
from pathlib import Path
from unittest.mock import patch


class TestSettingsModuleExists:
    """Test that the settings module exists and is importable."""

    def test_settings_module_exists(self):
        """src/config/settings.py must exist."""
        settings_path = Path(__file__).parent.parent / "src" / "config" / "settings.py"
        assert settings_path.is_file(), "src/config/settings.py must exist"

    def test_settings_is_importable(self):
        """Settings class must be importable."""
        from src.config.settings import Settings
        assert Settings is not None


class TestSettingsDefaults:
    """Test Settings class with default and environment-bound values."""

    @pytest.fixture
    def env_vars(self):
        """Provide minimal required environment variables."""
        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": "test-encryption-key-for-testing-purposes",
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "test-api-key",
            "EXCHANGE_API_SECRET": "test-api-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            yield env

    def test_settings_instantiation(self, env_vars):
        """Settings must be instantiable with environment variables."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings is not None

    def test_database_url_binding(self, env_vars):
        """Settings must bind DATABASE_URL."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.database_url == env_vars["DATABASE_URL"]

    def test_redis_url_binding(self, env_vars):
        """Settings must bind REDIS_URL."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.redis_url == env_vars["REDIS_URL"]

    def test_encryption_key_binding(self, env_vars):
        """Settings must bind ENCRYPTION_KEY."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.encryption_key == env_vars["ENCRYPTION_KEY"]

    def test_jwt_secret_binding(self, env_vars):
        """Settings must bind JWT_SECRET."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.jwt_secret == env_vars["JWT_SECRET"]

    def test_jwt_algorithm_has_default(self, env_vars):
        """Settings must have a default JWT_ALGORITHM."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.jwt_algorithm is not None
        assert len(settings.jwt_algorithm) > 0

    def test_jwt_access_token_expire_minutes_has_default(self, env_vars):
        """Settings must have a default JWT access token expiration."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.jwt_access_token_expire_minutes > 0

    def test_jwt_refresh_token_expire_days_has_default(self, env_vars):
        """Settings must have a default JWT refresh token expiration."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.jwt_refresh_token_expire_days > 0

    def test_exchange_name_binding(self, env_vars):
        """Settings must bind EXCHANGE_NAME."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.exchange_name == "coincheck"

    def test_exchange_api_key_binding(self, env_vars):
        """Settings must bind EXCHANGE_API_KEY."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.exchange_api_key == env_vars["EXCHANGE_API_KEY"]

    def test_exchange_api_secret_binding(self, env_vars):
        """Settings must bind EXCHANGE_API_SECRET."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.exchange_api_secret == env_vars["EXCHANGE_API_SECRET"]

    def test_exchange_sandbox_mode_has_default(self, env_vars):
        """Settings must have a default sandbox mode (True for safety)."""
        from src.config.settings import Settings
        settings = Settings()
        assert hasattr(settings, "exchange_sandbox_mode")
        assert isinstance(settings.exchange_sandbox_mode, bool)

    def test_log_level_has_default(self, env_vars):
        """Settings must have a default LOG_LEVEL."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.log_level is not None
        assert settings.log_level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

    def test_log_format_has_default(self, env_vars):
        """Settings must have a default LOG_FORMAT."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.log_format is not None

    def test_app_env_has_default(self, env_vars):
        """Settings must have a default APP_ENV."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.app_env is not None

    def test_api_host_has_default(self, env_vars):
        """Settings must have a default API_HOST."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.api_host is not None

    def test_api_port_has_default(self, env_vars):
        """Settings must have a default API_PORT."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.api_port > 0

    def test_trading_pairs_has_default(self, env_vars):
        """Settings must have a default TRADING_PAIRS."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.trading_pairs is not None

    def test_max_daily_loss_has_default(self, env_vars):
        """Settings must have a default MAX_DAILY_LOSS."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.max_daily_loss > 0

    def test_max_position_size_has_default(self, env_vars):
        """Settings must have a default MAX_POSITION_SIZE."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.max_position_size > 0

    def test_health_check_interval_has_default(self, env_vars):
        """Settings must have a default HEALTH_CHECK_INTERVAL."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.health_check_interval > 0

    def test_data_retention_days_has_default(self, env_vars):
        """Settings must have a default DATA_RETENTION_DAYS."""
        from src.config.settings import Settings
        settings = Settings()
        assert settings.data_retention_days > 0


class TestSettingsEnvironmentOverride:
    """Test that Settings values can be overridden via environment variables."""

    def test_log_level_override(self):
        """LOG_LEVEL environment variable must override default."""
        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": "test-key",
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "key",
            "EXCHANGE_API_SECRET": "secret",
            "LOG_LEVEL": "DEBUG",
        }
        with patch.dict(os.environ, env, clear=False):
            from src.config.settings import Settings
            settings = Settings()
            assert settings.log_level == "DEBUG"

    def test_api_port_override(self):
        """API_PORT environment variable must override default."""
        env = {
            "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost:5432/testdb",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": "test-key",
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "key",
            "EXCHANGE_API_SECRET": "secret",
            "API_PORT": "9000",
        }
        with patch.dict(os.environ, env, clear=False):
            from src.config.settings import Settings
            settings = Settings()
            assert settings.api_port == 9000


class TestSettingsIsBaseSettings:
    """Test that Settings inherits from Pydantic BaseSettings."""

    def test_settings_is_base_settings(self):
        """Settings must be a Pydantic BaseSettings subclass."""
        from src.config.settings import Settings
        from pydantic_settings import BaseSettings
        assert issubclass(Settings, BaseSettings), \
            "Settings must inherit from pydantic_settings.BaseSettings"
