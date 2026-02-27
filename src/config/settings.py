"""
Application settings using Pydantic Settings.
Binds environment variables to typed configuration fields.

All environment variables defined in .env.example are mapped here.
"""
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application configuration with environment variable bindings.

    Required environment variables (no default):
        - DATABASE_URL
        - REDIS_URL
        - ENCRYPTION_KEY
        - JWT_SECRET
        - EXCHANGE_NAME
        - EXCHANGE_API_KEY
        - EXCHANGE_API_SECRET
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # -------------------------------------------------------------------------
    # Database Configuration
    # -------------------------------------------------------------------------
    database_url: str

    # -------------------------------------------------------------------------
    # Redis Configuration
    # -------------------------------------------------------------------------
    redis_url: str

    # -------------------------------------------------------------------------
    # Security & Encryption
    # -------------------------------------------------------------------------
    encryption_key: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 7

    # -------------------------------------------------------------------------
    # Exchange Configuration
    # -------------------------------------------------------------------------
    exchange_name: str
    exchange_api_key: str
    exchange_api_secret: str
    exchange_sandbox_mode: bool = True
    exchange_rate_limit_enabled: bool = True

    # -------------------------------------------------------------------------
    # Trading Configuration
    # -------------------------------------------------------------------------
    trading_pairs: str = "BTC/JPY,ETH/JPY"
    default_order_type: str = "limit"
    default_slippage_tolerance: float = 0.001

    # -------------------------------------------------------------------------
    # Risk Management
    # -------------------------------------------------------------------------
    max_daily_loss: float = 10000.0
    max_loss_per_trade: float = 1000.0
    max_position_size: float = 100000.0
    max_leverage: float = 1.0
    default_stop_loss_percent: float = 0.05

    # -------------------------------------------------------------------------
    # Strategy Configuration
    # -------------------------------------------------------------------------
    active_strategies: str = "sma_crossover"
    sma_short_period: int = 20
    sma_long_period: int = 50

    # -------------------------------------------------------------------------
    # System Configuration
    # -------------------------------------------------------------------------
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: str = "json"
    app_env: str = "development"
    app_debug: bool = False
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_workers: int = 4
    health_check_interval: int = 60
    data_retention_days: int = 90

    # -------------------------------------------------------------------------
    # Notification Settings
    # -------------------------------------------------------------------------
    slack_webhook_url: str = ""
    line_notify_token: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    notification_email: str = ""
    enabled_notifications: str = "order_filled,risk_limit_reached,system_error,connection_lost"

    # -------------------------------------------------------------------------
    # Backup Configuration
    # -------------------------------------------------------------------------
    backup_dir: str = "/var/backups/crypto-trading"
    backup_retention_days: int = 30
    backup_interval_hours: int = 24

    # -------------------------------------------------------------------------
    # Advanced Settings
    # -------------------------------------------------------------------------
    timescaledb_chunk_interval: str = "1 day"
    redis_key_prefix: str = "crypto_trading:"
    rate_limit_per_second: int = 10
    ws_reconnect_delay: int = 5
    ws_max_reconnect_attempts: int = 10
    flash_crash_threshold: float = 0.10
    api_ip_whitelist: str = ""
    enable_api_docs: bool = True
