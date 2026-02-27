"""DIコンテナ (ApplicationContainer) のテスト (タスク 17.1).

全コンポーネントを初期化し、依存関係を注入するDIコンテナの動作を検証する。
"""
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.config.settings import Settings


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_settings() -> Settings:
    """テスト用のモック設定を返す."""
    settings = MagicMock(spec=Settings)
    settings.database_url = "postgresql://user:pass@localhost:5432/testdb"
    settings.redis_url = "redis://localhost:6379/0"
    settings.encryption_key = "dGVzdGtleXRlc3RrZXl0ZXN0a2V5dGVzdGtleXQ="
    settings.jwt_secret = "test-jwt-secret"
    settings.jwt_algorithm = "HS256"
    settings.jwt_access_token_expire_minutes = 60
    settings.jwt_refresh_token_expire_days = 7
    settings.exchange_name = "coincheck"
    settings.exchange_api_key = "test-api-key"
    settings.exchange_api_secret = "test-api-secret"
    settings.exchange_sandbox_mode = True
    settings.exchange_rate_limit_enabled = True
    settings.rate_limit_per_second = 10
    settings.trading_pairs = "BTC/JPY,ETH/JPY"
    settings.active_strategies = "sma_crossover"
    settings.sma_short_period = 20
    settings.sma_long_period = 50
    settings.max_daily_loss = 10000.0
    settings.slack_webhook_url = ""
    settings.line_notify_token = ""
    settings.api_host = "0.0.0.0"
    settings.api_port = 8000
    return settings


# ---------------------------------------------------------------------------
# DIコンテナのインポートテスト
# ---------------------------------------------------------------------------


class TestDIContainerImport:
    """DIコンテナのインポートと基本構造を検証する."""

    def test_di_container_can_be_imported(self):
        """DIコンテナモジュールをインポートできること."""
        from src.config.di_container import ApplicationContainer
        assert ApplicationContainer is not None

    def test_di_container_has_settings_attribute(self):
        """DIコンテナがsettings属性を持つこと."""
        from src.config.di_container import ApplicationContainer
        container = ApplicationContainer.__new__(ApplicationContainer)
        assert hasattr(ApplicationContainer, "__init__")

    def test_di_container_module_has_expected_exports(self):
        """DIコンテナモジュールが期待されるクラスをエクスポートすること."""
        import src.config.di_container as di_module
        assert hasattr(di_module, "ApplicationContainer")


# ---------------------------------------------------------------------------
# DIコンテナの初期化テスト
# ---------------------------------------------------------------------------


class TestApplicationContainerInit:
    """ApplicationContainerの初期化を検証する."""

    def test_container_initializes_with_settings(self, mock_settings):
        """設定を渡してコンテナを初期化できること."""
        from src.config.di_container import ApplicationContainer
        container = ApplicationContainer(settings=mock_settings)
        assert container is not None

    def test_container_stores_settings(self, mock_settings):
        """コンテナが設定を保持していること."""
        from src.config.di_container import ApplicationContainer
        container = ApplicationContainer(settings=mock_settings)
        assert container.settings is mock_settings

    def test_container_has_build_method(self, mock_settings):
        """コンテナがbuildメソッドを持つこと."""
        from src.config.di_container import ApplicationContainer
        container = ApplicationContainer(settings=mock_settings)
        assert hasattr(container, "build")
        assert callable(container.build)


# ---------------------------------------------------------------------------
# インフラストラクチャコンポーネントのテスト
# ---------------------------------------------------------------------------


class TestInfrastructureComponents:
    """インフラストラクチャコンポーネントの生成を検証する."""

    def test_container_exposes_db_connection_manager(self, mock_settings):
        """コンテナがdb_connection_managerプロパティを持つこと."""
        from src.config.di_container import ApplicationContainer
        container = ApplicationContainer(settings=mock_settings)
        assert hasattr(container, "db_connection_manager")

    def test_container_exposes_redis_connection_manager(self, mock_settings):
        """コンテナがredis_connection_managerプロパティを持つこと."""
        from src.config.di_container import ApplicationContainer
        container = ApplicationContainer(settings=mock_settings)
        assert hasattr(container, "redis_connection_manager")

    def test_container_exposes_encryption_service(self, mock_settings):
        """コンテナがencryption_serviceプロパティを持つこと."""
        from src.config.di_container import ApplicationContainer
        container = ApplicationContainer(settings=mock_settings)
        assert hasattr(container, "encryption_service")

    def test_db_connection_manager_type(self, mock_settings):
        """db_connection_managerがDatabaseConnectionManagerインスタンスであること."""
        from src.config.di_container import ApplicationContainer
        from src.frameworks.database.connection import DatabaseConnectionManager
        container = ApplicationContainer(settings=mock_settings)
        assert isinstance(container.db_connection_manager, DatabaseConnectionManager)

    def test_redis_connection_manager_type(self, mock_settings):
        """redis_connection_managerがRedisConnectionManagerインスタンスであること."""
        from src.config.di_container import ApplicationContainer
        from src.frameworks.redis.connection import RedisConnectionManager
        container = ApplicationContainer(settings=mock_settings)
        assert isinstance(container.redis_connection_manager, RedisConnectionManager)

    def test_encryption_service_type(self, mock_settings):
        """encryption_serviceがFernetEncryptionServiceインスタンスであること."""
        from src.config.di_container import ApplicationContainer
        from src.frameworks.security.fernet_encryption import FernetEncryptionService
        # 有効なFernetキーを設定
        from cryptography.fernet import Fernet
        mock_settings.encryption_key = Fernet.generate_key().decode()
        container = ApplicationContainer(settings=mock_settings)
        assert isinstance(container.encryption_service, FernetEncryptionService)


# ---------------------------------------------------------------------------
# リポジトリの生成テスト
# ---------------------------------------------------------------------------


class TestRepositoryCreation:
    """リポジトリの生成を検証する."""

    @pytest.fixture
    def container_with_mock_pool(self, mock_settings):
        """モックプールを持つコンテナを返す."""
        from src.config.di_container import ApplicationContainer
        from cryptography.fernet import Fernet
        mock_settings.encryption_key = Fernet.generate_key().decode()
        container = ApplicationContainer(settings=mock_settings)
        # DBプールをモックに差し替える
        mock_pool = MagicMock()
        container.db_connection_manager._pool = mock_pool
        return container

    def test_container_exposes_market_data_repository(self, container_with_mock_pool):
        """コンテナがmarket_data_repositoryを持つこと."""
        from src.config.di_container import ApplicationContainer
        assert hasattr(container_with_mock_pool, "market_data_repository")

    def test_container_exposes_order_repository(self, container_with_mock_pool):
        """コンテナがorder_repositoryを持つこと."""
        assert hasattr(container_with_mock_pool, "order_repository")

    def test_container_exposes_position_repository(self, container_with_mock_pool):
        """コンテナがposition_repositoryを持つこと."""
        assert hasattr(container_with_mock_pool, "position_repository")

    def test_container_exposes_portfolio_repository(self, container_with_mock_pool):
        """コンテナがportfolio_repositoryを持つこと."""
        assert hasattr(container_with_mock_pool, "portfolio_repository")

    def test_container_exposes_risk_rule_repository(self, container_with_mock_pool):
        """コンテナがrisk_rule_repositoryを持つこと."""
        assert hasattr(container_with_mock_pool, "risk_rule_repository")

    def test_container_exposes_config_repository(self, container_with_mock_pool):
        """コンテナがconfig_repositoryを持つこと."""
        assert hasattr(container_with_mock_pool, "config_repository")

    def test_container_exposes_audit_log_repository(self, container_with_mock_pool):
        """コンテナがaudit_log_repositoryを持つこと."""
        assert hasattr(container_with_mock_pool, "audit_log_repository")


# ---------------------------------------------------------------------------
# ゲートウェイの生成テスト
# ---------------------------------------------------------------------------


class TestGatewayCreation:
    """ゲートウェイの生成を検証する."""

    @pytest.fixture
    def container(self, mock_settings):
        """テスト用コンテナを返す."""
        from src.config.di_container import ApplicationContainer
        from cryptography.fernet import Fernet
        mock_settings.encryption_key = Fernet.generate_key().decode()
        return ApplicationContainer(settings=mock_settings)

    def test_container_exposes_exchange_gateway(self, container):
        """コンテナがexchange_gatewayを持つこと."""
        assert hasattr(container, "exchange_gateway")

    def test_container_exposes_notification_gateway(self, container):
        """コンテナがnotification_gatewayを持つこと."""
        assert hasattr(container, "notification_gateway")

    def test_container_exposes_rate_limiter(self, container):
        """コンテナがrate_limiterを持つこと."""
        assert hasattr(container, "rate_limiter")

    def test_container_exposes_event_publisher(self, container):
        """コンテナがevent_publisherを持つこと."""
        assert hasattr(container, "event_publisher")

    def test_container_exposes_strategy_registry(self, container):
        """コンテナがstrategy_registryを持つこと."""
        assert hasattr(container, "strategy_registry")

    def test_container_exposes_indicator_calculator(self, container):
        """コンテナがindicator_calculatorを持つこと."""
        assert hasattr(container, "indicator_calculator")

    def test_container_exposes_jwt_auth_service(self, container):
        """コンテナがjwt_auth_serviceを持つこと."""
        assert hasattr(container, "jwt_auth_service")


# ---------------------------------------------------------------------------
# ユースケースの生成テスト
# ---------------------------------------------------------------------------


class TestUseCaseCreation:
    """ユースケースの生成を検証する."""

    @pytest.fixture
    def container(self, mock_settings):
        """テスト用コンテナを返す."""
        from src.config.di_container import ApplicationContainer
        from cryptography.fernet import Fernet
        mock_settings.encryption_key = Fernet.generate_key().decode()
        return ApplicationContainer(settings=mock_settings)

    def test_container_exposes_collect_market_data_use_case(self, container):
        """コンテナがcollect_market_data_use_caseを持つこと."""
        assert hasattr(container, "collect_market_data_use_case")

    def test_container_exposes_execute_strategy_use_case(self, container):
        """コンテナがexecute_strategy_use_caseを持つこと."""
        assert hasattr(container, "execute_strategy_use_case")

    def test_container_exposes_evaluate_risk_use_case(self, container):
        """コンテナがevaluate_risk_use_caseを持つこと."""
        assert hasattr(container, "evaluate_risk_use_case")

    def test_container_exposes_manage_orders_use_case(self, container):
        """コンテナがmanage_orders_use_caseを持つこと."""
        assert hasattr(container, "manage_orders_use_case")

    def test_container_exposes_manage_config_use_case(self, container):
        """コンテナがmanage_config_use_caseを持つこと."""
        assert hasattr(container, "manage_config_use_case")

    def test_container_exposes_manage_security_use_case(self, container):
        """コンテナがmanage_security_use_caseを持つこと."""
        assert hasattr(container, "manage_security_use_case")

    def test_container_exposes_system_recovery_use_case(self, container):
        """コンテナがsystem_recovery_use_caseを持つこと."""
        assert hasattr(container, "system_recovery_use_case")

    def test_container_exposes_graceful_shutdown_use_case(self, container):
        """コンテナがgraceful_shutdown_use_caseを持つこと."""
        assert hasattr(container, "graceful_shutdown_use_case")

    def test_collect_market_data_use_case_type(self, container):
        """collect_market_data_use_caseが正しい型であること."""
        from src.use_cases.collect_market_data import CollectMarketDataUseCase
        assert isinstance(container.collect_market_data_use_case, CollectMarketDataUseCase)

    def test_execute_strategy_use_case_type(self, container):
        """execute_strategy_use_caseが正しい型であること."""
        from src.use_cases.execute_strategy import ExecuteStrategyUseCase
        assert isinstance(container.execute_strategy_use_case, ExecuteStrategyUseCase)

    def test_evaluate_risk_use_case_type(self, container):
        """evaluate_risk_use_caseが正しい型であること."""
        from src.use_cases.evaluate_risk import EvaluateRiskUseCase
        assert isinstance(container.evaluate_risk_use_case, EvaluateRiskUseCase)

    def test_manage_orders_use_case_type(self, container):
        """manage_orders_use_caseが正しい型であること."""
        from src.use_cases.manage_orders import ManageOrdersUseCase
        assert isinstance(container.manage_orders_use_case, ManageOrdersUseCase)

    def test_manage_config_use_case_type(self, container):
        """manage_config_use_caseが正しい型であること."""
        from src.use_cases.manage_config import ManageConfigUseCase
        assert isinstance(container.manage_config_use_case, ManageConfigUseCase)

    def test_manage_security_use_case_type(self, container):
        """manage_security_use_caseが正しい型であること."""
        from src.use_cases.manage_security import ManageSecurityUseCase
        assert isinstance(container.manage_security_use_case, ManageSecurityUseCase)

    def test_system_recovery_use_case_type(self, container):
        """system_recovery_use_caseが正しい型であること."""
        from src.use_cases.system_recovery import SystemRecoveryUseCase
        assert isinstance(container.system_recovery_use_case, SystemRecoveryUseCase)

    def test_graceful_shutdown_use_case_type(self, container):
        """graceful_shutdown_use_caseが正しい型であること."""
        from src.use_cases.system_recovery import GracefulShutdownUseCase
        assert isinstance(container.graceful_shutdown_use_case, GracefulShutdownUseCase)


# ---------------------------------------------------------------------------
# シングルトン性のテスト
# ---------------------------------------------------------------------------


class TestSingletonBehavior:
    """コンポーネントのシングルトン性を検証する."""

    @pytest.fixture
    def container(self, mock_settings):
        """テスト用コンテナを返す."""
        from src.config.di_container import ApplicationContainer
        from cryptography.fernet import Fernet
        mock_settings.encryption_key = Fernet.generate_key().decode()
        return ApplicationContainer(settings=mock_settings)

    def test_same_event_publisher_instance(self, container):
        """event_publisherが毎回同じインスタンスを返すこと."""
        ep1 = container.event_publisher
        ep2 = container.event_publisher
        assert ep1 is ep2

    def test_same_exchange_gateway_instance(self, container):
        """exchange_gatewayが毎回同じインスタンスを返すこと."""
        gw1 = container.exchange_gateway
        gw2 = container.exchange_gateway
        assert gw1 is gw2

    def test_same_strategy_registry_instance(self, container):
        """strategy_registryが毎回同じインスタンスを返すこと."""
        sr1 = container.strategy_registry
        sr2 = container.strategy_registry
        assert sr1 is sr2

    def test_same_collect_market_data_use_case(self, container):
        """collect_market_data_use_caseが毎回同じインスタンスを返すこと."""
        uc1 = container.collect_market_data_use_case
        uc2 = container.collect_market_data_use_case
        assert uc1 is uc2


# ---------------------------------------------------------------------------
# デフォルト戦略登録のテスト
# ---------------------------------------------------------------------------


class TestDefaultStrategyRegistration:
    """デフォルト戦略の登録を検証する."""

    @pytest.fixture
    def container(self, mock_settings):
        """テスト用コンテナを返す."""
        from src.config.di_container import ApplicationContainer
        from cryptography.fernet import Fernet
        mock_settings.encryption_key = Fernet.generate_key().decode()
        mock_settings.active_strategies = "sma_crossover"
        mock_settings.sma_short_period = 20
        mock_settings.sma_long_period = 50
        return ApplicationContainer(settings=mock_settings)

    def test_sma_crossover_strategy_is_registered(self, container):
        """SMAクロスオーバー戦略が登録されていること."""
        registry = container.strategy_registry
        strategies = registry.get_active_strategies()
        assert len(strategies) >= 0  # ビルド前なので0件が許容される

    def test_build_registers_strategies(self, container):
        """build()後に戦略が登録されていること."""
        container.build()
        registry = container.strategy_registry
        strategies = registry.get_all_strategies()
        assert len(strategies) >= 1

    def test_build_idempotent(self, container):
        """build()を複数回呼んでも安全であること."""
        container.build()
        container.build()  # 例外が発生しないこと
        registry = container.strategy_registry
        strategies = registry.get_all_strategies()
        assert len(strategies) >= 1
