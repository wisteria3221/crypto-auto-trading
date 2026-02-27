"""DIコンテナ (ApplicationContainer) - タスク 17.1.

全コンポーネントを初期化し、依存関係を注入するDIコンテナ。
シングルトンパターンでコンポーネントを管理する。
"""
from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class ApplicationContainer:
    """依存性注入コンテナ.

    全コンポーネントをシングルトンとして管理し、依存関係を解決する。
    コンポーネントは遅延初期化 (lazy initialization) で生成される。

    Args:
        settings: アプリケーション設定 (Settings インスタンス)。
    """

    def __init__(self, settings: object) -> None:
        """コンテナを初期化する.

        Args:
            settings: アプリケーション設定。
        """
        self._settings = settings
        self._built = False

        # シングルトンキャッシュ
        self._db_connection_manager: Optional[object] = None
        self._redis_connection_manager: Optional[object] = None
        self._encryption_service: Optional[object] = None
        self._jwt_auth_service: Optional[object] = None
        self._event_publisher: Optional[object] = None
        self._rate_limiter: Optional[object] = None
        self._cache_service: Optional[object] = None
        self._exchange_gateway: Optional[object] = None
        self._notification_gateway: Optional[object] = None
        self._strategy_registry: Optional[object] = None
        self._indicator_calculator: Optional[object] = None

        # リポジトリキャッシュ
        self._market_data_repository: Optional[object] = None
        self._order_repository: Optional[object] = None
        self._position_repository: Optional[object] = None
        self._portfolio_repository: Optional[object] = None
        self._risk_rule_repository: Optional[object] = None
        self._config_repository: Optional[object] = None
        self._audit_log_repository: Optional[object] = None
        self._exchange_config_repository: Optional[object] = None

        # ユースケースキャッシュ
        self._collect_market_data_use_case: Optional[object] = None
        self._execute_strategy_use_case: Optional[object] = None
        self._evaluate_risk_use_case: Optional[object] = None
        self._manage_orders_use_case: Optional[object] = None
        self._manage_config_use_case: Optional[object] = None
        self._manage_security_use_case: Optional[object] = None
        self._manage_portfolio_use_case: Optional[object] = None
        self._system_recovery_use_case: Optional[object] = None
        self._graceful_shutdown_use_case: Optional[object] = None

    # -------------------------------------------------------------------------
    # 設定
    # -------------------------------------------------------------------------

    @property
    def settings(self) -> object:
        """設定インスタンスを返す."""
        return self._settings

    # -------------------------------------------------------------------------
    # インフラストラクチャ: DB / Redis
    # -------------------------------------------------------------------------

    @property
    def db_connection_manager(self) -> object:
        """DatabaseConnectionManager シングルトンを返す."""
        if self._db_connection_manager is None:
            from src.frameworks.database.connection import DatabaseConnectionManager
            self._db_connection_manager = DatabaseConnectionManager(
                database_url=self._settings.database_url
            )
        return self._db_connection_manager

    @property
    def redis_connection_manager(self) -> object:
        """RedisConnectionManager シングルトンを返す."""
        if self._redis_connection_manager is None:
            from src.frameworks.redis.connection import RedisConnectionManager
            self._redis_connection_manager = RedisConnectionManager(
                redis_url=self._settings.redis_url
            )
        return self._redis_connection_manager

    # -------------------------------------------------------------------------
    # セキュリティサービス
    # -------------------------------------------------------------------------

    @property
    def encryption_service(self) -> object:
        """FernetEncryptionService シングルトンを返す.

        暗号化キーが不正な場合は _InvalidEncryptionService を返す (使用時にエラー)。
        """
        if self._encryption_service is None:
            try:
                from src.frameworks.security.fernet_encryption import FernetEncryptionService
                self._encryption_service = FernetEncryptionService(
                    keys=[self._settings.encryption_key]
                )
            except Exception as exc:
                logger.warning(f"暗号化サービスの初期化に失敗しました: {exc}")
                self._encryption_service = _InvalidEncryptionService(str(exc))
        return self._encryption_service

    @property
    def jwt_auth_service(self) -> object:
        """JWTAuthenticationService シングルトンを返す."""
        if self._jwt_auth_service is None:
            from src.frameworks.security.jwt_auth import JWTAuthenticationService
            redis_client = self.redis_connection_manager.client
            self._jwt_auth_service = JWTAuthenticationService(
                settings=self._settings,
                redis_client=redis_client,
            )
        return self._jwt_auth_service

    # -------------------------------------------------------------------------
    # インフラストラクチャ: イベントバス / レートリミッター / キャッシュ
    # -------------------------------------------------------------------------

    @property
    def event_publisher(self) -> object:
        """RedisEventPublisher シングルトンを返す."""
        if self._event_publisher is None:
            from src.frameworks.redis.event_publisher import RedisEventPublisher
            self._event_publisher = RedisEventPublisher(
                connection_manager=self.redis_connection_manager
            )
        return self._event_publisher

    @property
    def rate_limiter(self) -> object:
        """RedisRateLimiter シングルトンを返す."""
        if self._rate_limiter is None:
            from src.frameworks.redis.rate_limiter import RedisRateLimiter
            exchange_id = getattr(self._settings, "exchange_name", "default")
            max_rps = getattr(self._settings, "rate_limit_per_second", 10)
            # 分間リクエスト数は秒間リクエスト数 × 60 をデフォルトとする
            max_rpm = max_rps * 60
            self._rate_limiter = RedisRateLimiter(
                connection_manager=self.redis_connection_manager,
                exchange_id=exchange_id,
                max_requests_per_second=max_rps,
                max_requests_per_minute=max_rpm,
            )
        return self._rate_limiter

    @property
    def cache_service(self) -> object:
        """RedisMarketDataCache シングルトンを返す."""
        if self._cache_service is None:
            from src.frameworks.redis.cache import RedisMarketDataCache
            self._cache_service = RedisMarketDataCache(
                connection_manager=self.redis_connection_manager
            )
        return self._cache_service

    # -------------------------------------------------------------------------
    # 取引所ゲートウェイ
    # -------------------------------------------------------------------------

    @property
    def exchange_gateway(self) -> object:
        """CCXTExchangeGateway シングルトンを返す."""
        if self._exchange_gateway is None:
            from src.adapters.gateways.ccxt_exchange_gateway import CCXTExchangeGateway
            self._exchange_gateway = CCXTExchangeGateway(
                encryption_service=self.encryption_service,
                rate_limiter=self.rate_limiter,
                event_publisher=self.event_publisher,
            )
        return self._exchange_gateway

    # -------------------------------------------------------------------------
    # 通知ゲートウェイ (ダミー実装: Phase 1では通知チャネルなし)
    # -------------------------------------------------------------------------

    @property
    def notification_gateway(self) -> object:
        """NotificationGateway シングルトンを返す.

        Phase 1ではSlack/LINEが未実装のため、ログ出力のみのダミー実装を使用する。
        """
        if self._notification_gateway is None:
            self._notification_gateway = _NullNotificationGateway()
        return self._notification_gateway

    # -------------------------------------------------------------------------
    # 戦略レジストリ / 指標計算
    # -------------------------------------------------------------------------

    @property
    def strategy_registry(self) -> object:
        """StrategyRegistryImpl シングルトンを返す."""
        if self._strategy_registry is None:
            from src.frameworks.strategies.strategy_registry_impl import StrategyRegistryImpl
            self._strategy_registry = StrategyRegistryImpl()
        return self._strategy_registry

    @property
    def indicator_calculator(self) -> object:
        """CachedIndicatorCalculator シングルトンを返す."""
        if self._indicator_calculator is None:
            from src.frameworks.indicators.pandas_ta_calculator import PandasTaIndicatorCalculator
            from src.frameworks.indicators.cached_indicator_calculator import CachedIndicatorCalculator
            base = PandasTaIndicatorCalculator()
            self._indicator_calculator = CachedIndicatorCalculator(base_calculator=base)
        return self._indicator_calculator

    # -------------------------------------------------------------------------
    # リポジトリ (DBプールが必要)
    # -------------------------------------------------------------------------

    @property
    def _db_pool(self) -> object:
        """DBコネクションプールを返す."""
        return self.db_connection_manager.pool

    @property
    def market_data_repository(self) -> object:
        """PgMarketDataRepository シングルトンを返す."""
        if self._market_data_repository is None:
            from src.frameworks.database.repositories.pg_market_data_repo import PgMarketDataRepository
            self._market_data_repository = PgMarketDataRepository(pool=self._db_pool)
        return self._market_data_repository

    @property
    def order_repository(self) -> object:
        """PgOrderRepository シングルトンを返す."""
        if self._order_repository is None:
            from src.frameworks.database.repositories.pg_order_repo import PgOrderRepository
            self._order_repository = PgOrderRepository(pool=self._db_pool)
        return self._order_repository

    @property
    def position_repository(self) -> object:
        """PgPositionRepository シングルトンを返す."""
        if self._position_repository is None:
            from src.frameworks.database.repositories.pg_position_repo import PgPositionRepository
            self._position_repository = PgPositionRepository(pool=self._db_pool)
        return self._position_repository

    @property
    def portfolio_repository(self) -> object:
        """PgPortfolioRepository シングルトンを返す."""
        if self._portfolio_repository is None:
            from src.frameworks.database.repositories.pg_portfolio_repo import PgPortfolioRepository
            self._portfolio_repository = PgPortfolioRepository(pool=self._db_pool)
        return self._portfolio_repository

    @property
    def risk_rule_repository(self) -> object:
        """PgRiskRuleRepository シングルトンを返す."""
        if self._risk_rule_repository is None:
            from src.frameworks.database.repositories.pg_risk_rule_repo import PgRiskRuleRepository
            self._risk_rule_repository = PgRiskRuleRepository(pool=self._db_pool)
        return self._risk_rule_repository

    @property
    def config_repository(self) -> object:
        """PgConfigRepository シングルトンを返す."""
        if self._config_repository is None:
            from src.frameworks.database.repositories.pg_config_repo import PgConfigRepository
            self._config_repository = PgConfigRepository(pool=self._db_pool)
        return self._config_repository

    @property
    def audit_log_repository(self) -> object:
        """PgAuditLogRepository シングルトンを返す."""
        if self._audit_log_repository is None:
            from src.frameworks.database.repositories.pg_audit_log_repo import PgAuditLogRepository
            self._audit_log_repository = PgAuditLogRepository(pool=self._db_pool)
        return self._audit_log_repository

    @property
    def exchange_config_repository(self) -> object:
        """ExchangeConfigRepository シングルトンを返す.

        暫定的に ConfigRepository を兼用する。
        """
        if self._exchange_config_repository is None:
            self._exchange_config_repository = self.config_repository
        return self._exchange_config_repository

    # -------------------------------------------------------------------------
    # ユースケース
    # -------------------------------------------------------------------------

    @property
    def collect_market_data_use_case(self) -> object:
        """CollectMarketDataUseCase シングルトンを返す."""
        if self._collect_market_data_use_case is None:
            from src.use_cases.collect_market_data import CollectMarketDataUseCase
            self._collect_market_data_use_case = CollectMarketDataUseCase(
                exchange_gateway=self.exchange_gateway,
                market_data_repository=self.market_data_repository,
                event_publisher=self.event_publisher,
                rate_limiter=self.rate_limiter,
            )
        return self._collect_market_data_use_case

    @property
    def execute_strategy_use_case(self) -> object:
        """ExecuteStrategyUseCase シングルトンを返す."""
        if self._execute_strategy_use_case is None:
            from src.use_cases.execute_strategy import ExecuteStrategyUseCase
            self._execute_strategy_use_case = ExecuteStrategyUseCase(
                strategy_registry=self.strategy_registry,
                market_data_repository=self.market_data_repository,
                indicator_calculator=self.indicator_calculator,
                event_publisher=self.event_publisher,
            )
        return self._execute_strategy_use_case

    @property
    def evaluate_risk_use_case(self) -> object:
        """EvaluateRiskUseCase シングルトンを返す."""
        if self._evaluate_risk_use_case is None:
            from src.use_cases.evaluate_risk import EvaluateRiskUseCase
            self._evaluate_risk_use_case = EvaluateRiskUseCase(
                risk_rule_repository=self.risk_rule_repository,
                position_repository=self.position_repository,
                order_repository=self.order_repository,
                portfolio_repository=self.portfolio_repository,
                event_publisher=self.event_publisher,
                notification_gateway=self.notification_gateway,
            )
        return self._evaluate_risk_use_case

    @property
    def manage_orders_use_case(self) -> object:
        """ManageOrdersUseCase シングルトンを返す."""
        if self._manage_orders_use_case is None:
            from src.use_cases.manage_orders import ManageOrdersUseCase
            self._manage_orders_use_case = ManageOrdersUseCase(
                exchange_gateway=self.exchange_gateway,
                order_repository=self.order_repository,
                risk_evaluator=self.evaluate_risk_use_case,
                position_repository=self.position_repository,
                portfolio_repository=self.portfolio_repository,
                event_publisher=self.event_publisher,
                notification_gateway=self.notification_gateway,
            )
        return self._manage_orders_use_case

    @property
    def manage_config_use_case(self) -> object:
        """ManageConfigUseCase シングルトンを返す."""
        if self._manage_config_use_case is None:
            from src.use_cases.manage_config import ManageConfigUseCase
            self._manage_config_use_case = ManageConfigUseCase(
                config_repository=self.config_repository,
                event_publisher=self.event_publisher,
            )
        return self._manage_config_use_case

    @property
    def manage_security_use_case(self) -> object:
        """ManageSecurityUseCase シングルトンを返す."""
        if self._manage_security_use_case is None:
            from src.use_cases.manage_security import ManageSecurityUseCase
            self._manage_security_use_case = ManageSecurityUseCase(
                encryption_service=self.encryption_service,
                exchange_config_repo=self.exchange_config_repository,
                auth_service=self.jwt_auth_service,
                notification_gateway=self.notification_gateway,
                audit_log_repo=self.audit_log_repository,
            )
        return self._manage_security_use_case

    @property
    def manage_portfolio_use_case(self) -> object:
        """ManagePortfolioUseCase シングルトンを返す."""
        if self._manage_portfolio_use_case is None:
            from src.use_cases.manage_portfolio import ManagePortfolioUseCase
            self._manage_portfolio_use_case = ManagePortfolioUseCase(
                exchange_gateway=self.exchange_gateway,
                portfolio_repository=self.portfolio_repository,
                position_repository=self.position_repository,
                market_data_repository=self.market_data_repository,
                event_publisher=self.event_publisher,
            )
        return self._manage_portfolio_use_case

    @property
    def system_recovery_use_case(self) -> object:
        """SystemRecoveryUseCase シングルトンを返す."""
        if self._system_recovery_use_case is None:
            from src.use_cases.system_recovery import SystemRecoveryUseCase
            self._system_recovery_use_case = SystemRecoveryUseCase(
                exchange_gateway=self.exchange_gateway,
                order_repository=self.order_repository,
                position_repository=self.position_repository,
                portfolio_repository=self.portfolio_repository,
                risk_rule_repository=self.risk_rule_repository,
                event_publisher=self.event_publisher,
                notification_gateway=self.notification_gateway,
                db_connection=self.db_connection_manager,
                redis_connection=self.redis_connection_manager,
            )
        return self._system_recovery_use_case

    @property
    def graceful_shutdown_use_case(self) -> object:
        """GracefulShutdownUseCase シングルトンを返す."""
        if self._graceful_shutdown_use_case is None:
            from src.use_cases.system_recovery import GracefulShutdownUseCase
            self._graceful_shutdown_use_case = GracefulShutdownUseCase(
                exchange_gateway=self.exchange_gateway,
                order_repository=self.order_repository,
                event_publisher=self.event_publisher,
                notification_gateway=self.notification_gateway,
            )
        return self._graceful_shutdown_use_case

    # -------------------------------------------------------------------------
    # ビルド (戦略の登録など初期化処理)
    # -------------------------------------------------------------------------

    def build(self) -> None:
        """デフォルト戦略の登録など初期化処理を実行する.

        複数回呼び出しても安全 (べき等性)。
        """
        if self._built:
            return

        self._register_default_strategies()
        self._built = True
        logger.info("DIコンテナのビルドが完了しました。")

    def _register_default_strategies(self) -> None:
        """設定に基づいてデフォルト戦略を登録する."""
        active_strategies_str = getattr(self._settings, "active_strategies", "")
        active_strategies = [s.strip() for s in active_strategies_str.split(",") if s.strip()]

        registry = self.strategy_registry

        if "sma_crossover" in active_strategies:
            self._register_sma_crossover_strategy(registry)

        logger.info(f"デフォルト戦略を登録しました: {active_strategies}")

    def _register_sma_crossover_strategy(self, registry: object) -> None:
        """SMAクロスオーバー戦略を登録する."""
        try:
            from src.frameworks.strategies.sma_crossover_strategy import SMACrossoverStrategy
            from src.domain.entities.market_data import CurrencyPair
            from src.domain.value_objects.timeframe import Timeframe

            short_period = getattr(self._settings, "sma_short_period", 20)
            long_period = getattr(self._settings, "sma_long_period", 50)
            trading_pairs_str = getattr(self._settings, "trading_pairs", "BTC/JPY")
            first_pair_str = trading_pairs_str.split(",")[0].strip()

            # BTC/JPY -> CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
            parts = first_pair_str.split("/")
            if len(parts) == 2:
                base, quote = parts[0].strip(), parts[1].strip()
            else:
                base, quote = "BTC", "JPY"

            exchange_id = getattr(self._settings, "exchange_name", "coincheck")
            currency_pair = CurrencyPair(
                base=base,
                quote=quote,
                exchange_id=exchange_id,
            )

            strategy = SMACrossoverStrategy(
                strategy_id="sma_crossover_default",
                currency_pair=currency_pair,
                timeframe=Timeframe.H1,
                short_period=short_period,
                long_period=long_period,
                indicator_calculator=self.indicator_calculator,
                is_active=True,
            )
            registry.register(strategy)
            logger.info(
                f"SMAクロスオーバー戦略を登録しました:"
                f" {first_pair_str}, short={short_period}, long={long_period}"
            )
        except Exception as exc:
            logger.error(f"SMAクロスオーバー戦略の登録に失敗しました: {exc}")


# -------------------------------------------------------------------------
# 無効な暗号化サービス (設定ミス時のフォールバック)
# -------------------------------------------------------------------------


class _InvalidEncryptionService:
    """暗号化キーが不正な場合のフォールバック実装.

    実際の暗号化/復号操作が呼ばれたときにエラーを発生させる。
    """

    def __init__(self, error_message: str) -> None:
        self._error_message = error_message

    def encrypt(self, plaintext: str) -> str:
        raise RuntimeError(f"暗号化サービスが正しく初期化されていません: {self._error_message}")

    def decrypt(self, ciphertext: str) -> str:
        raise RuntimeError(f"暗号化サービスが正しく初期化されていません: {self._error_message}")

    def rotate_key(self, new_key: str) -> None:
        raise RuntimeError(f"暗号化サービスが正しく初期化されていません: {self._error_message}")


# -------------------------------------------------------------------------
# ダミー通知ゲートウェイ (Phase 1 用)
# -------------------------------------------------------------------------


class _NullNotificationGateway:
    """ログ出力のみのダミー通知ゲートウェイ.

    Phase 1 では Slack/LINE が未実装のため、このクラスで代替する。
    Phase 2 では SlackNotificationGateway / CompositeNotificationGateway に置き換える。
    """

    async def send(
        self,
        channel: object,
        message: str,
        details: object = None,
    ) -> bool:
        """通知をログに出力する (実際には送信しない)."""
        channel_name = getattr(channel, "channel_type", channel)
        logger.info(f"[通知 channel={channel_name}] {message}")
        return True

    async def validate_channel(self, channel: object) -> bool:
        """チャネルを常に有効と判定する."""
        return True
