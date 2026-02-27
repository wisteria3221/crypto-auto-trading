"""
Tests for Use Cases layer interfaces (ABC).
TDD Phase: RED -> GREEN for Tasks 3.1, 3.2, 3.3.
Verifies interface existence, ABC inheritance, and method signatures.
"""
import inspect
from abc import ABC

import pytest


# ============================================================================
# Task 3.1: ExchangeGateway Interface
# ============================================================================


class TestExchangeGateway:
    """Test ExchangeGateway interface definition."""

    def test_importable(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert ExchangeGateway is not None

    def test_is_abc(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert issubclass(ExchangeGateway, ABC)

    def test_has_connect(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "connect")

    def test_has_disconnect(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "disconnect")

    def test_has_subscribe_ticks(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "subscribe_ticks")

    def test_has_fetch_orderbook(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "fetch_orderbook")

    def test_has_fetch_ohlcv(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "fetch_ohlcv")

    def test_has_place_order(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "place_order")

    def test_has_cancel_order(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "cancel_order")

    def test_has_get_order_status(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "get_order_status")

    def test_has_fetch_balances(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "fetch_balances")

    def test_has_is_connected(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        assert hasattr(ExchangeGateway, "is_connected")

    def test_cannot_instantiate(self):
        from src.use_cases.interfaces.exchange_gateway import ExchangeGateway

        with pytest.raises(TypeError):
            ExchangeGateway()


# ============================================================================
# Task 3.2: Repository Interfaces
# ============================================================================


REPO_NAMES = [
    "MarketDataRepository",
    "OrderRepository",
    "PositionRepository",
    "PortfolioRepository",
    "RiskRuleRepository",
    "ConfigRepository",
    "BacktestResultRepository",
    "NotificationRepository",
    "AuditLogRepository",
    "ExchangeConfigRepository",
]


class TestRepositoryInterfaces:
    """Test all Repository interfaces exist and are ABCs."""

    def test_all_repos_importable(self):
        import src.use_cases.interfaces.repositories as mod

        for name in REPO_NAMES:
            assert hasattr(mod, name), f"{name} must be defined"

    def test_all_repos_are_abc(self):
        import src.use_cases.interfaces.repositories as mod

        for name in REPO_NAMES:
            cls = getattr(mod, name)
            assert issubclass(cls, ABC), f"{name} must be ABC"

    def test_market_data_repo_methods(self):
        from src.use_cases.interfaces.repositories import MarketDataRepository

        for method in ["save_tick", "save_ohlcv", "save_orderbook", "get_ohlcv", "get_latest_tick", "get_ticks"]:
            assert hasattr(MarketDataRepository, method), f"MarketDataRepository must have {method}"

    def test_order_repo_methods(self):
        from src.use_cases.interfaces.repositories import OrderRepository

        for method in ["save", "update", "get_by_id", "get_pending_orders", "get_orders_by_signal"]:
            assert hasattr(OrderRepository, method), f"OrderRepository must have {method}"

    def test_position_repo_methods(self):
        from src.use_cases.interfaces.repositories import PositionRepository

        for method in ["save", "update", "get_open_positions", "get_by_pair", "get_by_exchange"]:
            assert hasattr(PositionRepository, method), f"PositionRepository must have {method}"

    def test_portfolio_repo_methods(self):
        from src.use_cases.interfaces.repositories import PortfolioRepository

        for method in ["save", "get_current", "save_snapshot", "get_snapshots", "save_pnl_record"]:
            assert hasattr(PortfolioRepository, method), f"PortfolioRepository must have {method}"

    def test_risk_rule_repo_methods(self):
        from src.use_cases.interfaces.repositories import RiskRuleRepository

        for method in ["get_active_rules", "save", "update"]:
            assert hasattr(RiskRuleRepository, method)

    def test_config_repo_methods(self):
        from src.use_cases.interfaces.repositories import ConfigRepository

        for method in ["get_trading_config", "save", "get_exchange_configs", "save_exchange_config"]:
            assert hasattr(ConfigRepository, method)

    def test_cannot_instantiate_repos(self):
        import src.use_cases.interfaces.repositories as mod

        for name in REPO_NAMES:
            cls = getattr(mod, name)
            with pytest.raises(TypeError):
                cls()


# ============================================================================
# Task 3.3: Other Service Interfaces
# ============================================================================


class TestEventPublisher:
    """Test EventPublisher interface."""

    def test_importable(self):
        from src.use_cases.interfaces.event_publisher import EventPublisher

        assert issubclass(EventPublisher, ABC)

    def test_has_publish(self):
        from src.use_cases.interfaces.event_publisher import EventPublisher

        assert hasattr(EventPublisher, "publish")

    def test_has_subscribe(self):
        from src.use_cases.interfaces.event_publisher import EventPublisher

        assert hasattr(EventPublisher, "subscribe")


class TestIndicatorCalculator:
    """Test IndicatorCalculator interface."""

    def test_importable(self):
        from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator

        assert issubclass(IndicatorCalculator, ABC)

    def test_has_calculate(self):
        from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator

        assert hasattr(IndicatorCalculator, "calculate")

    def test_has_calculate_batch(self):
        from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator

        assert hasattr(IndicatorCalculator, "calculate_batch")


class TestStrategyRegistry:
    """Test StrategyRegistry interface."""

    def test_importable(self):
        from src.use_cases.interfaces.strategy_registry import StrategyRegistry

        assert issubclass(StrategyRegistry, ABC)

    def test_has_register(self):
        from src.use_cases.interfaces.strategy_registry import StrategyRegistry

        assert hasattr(StrategyRegistry, "register")

    def test_has_get(self):
        from src.use_cases.interfaces.strategy_registry import StrategyRegistry

        assert hasattr(StrategyRegistry, "get")

    def test_has_get_active_strategies(self):
        from src.use_cases.interfaces.strategy_registry import StrategyRegistry

        assert hasattr(StrategyRegistry, "get_active_strategies")

    def test_has_unregister(self):
        from src.use_cases.interfaces.strategy_registry import StrategyRegistry

        assert hasattr(StrategyRegistry, "unregister")


class TestEncryptionService:
    """Test EncryptionService interface."""

    def test_importable(self):
        from src.use_cases.interfaces.encryption_service import EncryptionService

        assert issubclass(EncryptionService, ABC)

    def test_has_encrypt(self):
        from src.use_cases.interfaces.encryption_service import EncryptionService

        assert hasattr(EncryptionService, "encrypt")

    def test_has_decrypt(self):
        from src.use_cases.interfaces.encryption_service import EncryptionService

        assert hasattr(EncryptionService, "decrypt")

    def test_has_rotate_key(self):
        from src.use_cases.interfaces.encryption_service import EncryptionService

        assert hasattr(EncryptionService, "rotate_key")


class TestAuthenticationService:
    """Test AuthenticationService interface."""

    def test_importable(self):
        from src.use_cases.interfaces.authentication_service import AuthenticationService

        assert issubclass(AuthenticationService, ABC)

    def test_has_authenticate(self):
        from src.use_cases.interfaces.authentication_service import AuthenticationService

        assert hasattr(AuthenticationService, "authenticate")

    def test_has_validate_token(self):
        from src.use_cases.interfaces.authentication_service import AuthenticationService

        assert hasattr(AuthenticationService, "validate_token")

    def test_has_revoke_token(self):
        from src.use_cases.interfaces.authentication_service import AuthenticationService

        assert hasattr(AuthenticationService, "revoke_token")


class TestNotificationGateway:
    """Test NotificationGateway interface."""

    def test_importable(self):
        from src.use_cases.interfaces.notification_gateway import NotificationGateway

        assert issubclass(NotificationGateway, ABC)

    def test_has_send(self):
        from src.use_cases.interfaces.notification_gateway import NotificationGateway

        assert hasattr(NotificationGateway, "send")

    def test_has_validate_channel(self):
        from src.use_cases.interfaces.notification_gateway import NotificationGateway

        assert hasattr(NotificationGateway, "validate_channel")


class TestRateLimiter:
    """Test RateLimiter interface."""

    def test_importable(self):
        from src.use_cases.interfaces.rate_limiter import RateLimiter

        assert issubclass(RateLimiter, ABC)

    def test_has_acquire(self):
        from src.use_cases.interfaces.rate_limiter import RateLimiter

        assert hasattr(RateLimiter, "acquire")

    def test_has_is_limited(self):
        from src.use_cases.interfaces.rate_limiter import RateLimiter

        assert hasattr(RateLimiter, "is_limited")
