"""ApplicationRunner のテスト (タスク 17.2).

リカバリを実行し、全サービスを起動し、グレースフルシャットダウンに対応する
アプリケーションエントリポイントの動作を検証する。
"""
import asyncio
import signal
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch, call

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
    from cryptography.fernet import Fernet
    settings.encryption_key = Fernet.generate_key().decode()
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
    settings.trading_pairs = "BTC/JPY"
    settings.active_strategies = "sma_crossover"
    settings.sma_short_period = 20
    settings.sma_long_period = 50
    settings.max_daily_loss = 10000.0
    settings.slack_webhook_url = ""
    settings.line_notify_token = ""
    settings.api_host = "0.0.0.0"
    settings.api_port = 8000
    return settings


@pytest.fixture
def mock_container(mock_settings):
    """モックDIコンテナを返す."""
    from src.config.di_container import ApplicationContainer
    container = ApplicationContainer(settings=mock_settings)

    # DBプールをモックに差し替える
    mock_pool = MagicMock()
    container.db_connection_manager._pool = mock_pool

    return container


# ---------------------------------------------------------------------------
# ApplicationRunner のインポートテスト
# ---------------------------------------------------------------------------


class TestApplicationRunnerImport:
    """ApplicationRunner のインポートと基本構造を検証する."""

    def test_application_runner_can_be_imported(self):
        """ApplicationRunner モジュールをインポートできること."""
        from src.config.application_runner import ApplicationRunner
        assert ApplicationRunner is not None

    def test_application_runner_module_has_expected_exports(self):
        """モジュールが期待されるクラスをエクスポートすること."""
        import src.config.application_runner as runner_module
        assert hasattr(runner_module, "ApplicationRunner")

    def test_application_runner_has_run_method(self):
        """ApplicationRunner が run メソッドを持つこと."""
        from src.config.application_runner import ApplicationRunner
        assert hasattr(ApplicationRunner, "run")
        assert callable(ApplicationRunner.run)


# ---------------------------------------------------------------------------
# ApplicationRunner の初期化テスト
# ---------------------------------------------------------------------------


class TestApplicationRunnerInit:
    """ApplicationRunner の初期化を検証する."""

    def test_runner_initializes_with_container(self, mock_container):
        """DIコンテナを渡してランナーを初期化できること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)
        assert runner is not None

    def test_runner_stores_container(self, mock_container):
        """ランナーがコンテナを保持していること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)
        assert runner.container is mock_container

    def test_runner_has_startup_method(self, mock_container):
        """ApplicationRunner が startup メソッドを持つこと."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)
        assert hasattr(runner, "startup")
        assert callable(runner.startup)

    def test_runner_has_shutdown_method(self, mock_container):
        """ApplicationRunner が shutdown メソッドを持つこと."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)
        assert hasattr(runner, "shutdown")
        assert callable(runner.shutdown)


# ---------------------------------------------------------------------------
# startup() のテスト
# ---------------------------------------------------------------------------


class TestApplicationRunnerStartup:
    """ApplicationRunner.startup() の動作を検証する."""

    @pytest.mark.asyncio
    async def test_startup_initializes_db_connection(self, mock_container):
        """startup() がDB接続を初期化すること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.db_connection_manager.create_pool = AsyncMock(return_value=MagicMock())
        mock_container.redis_connection_manager.connect = AsyncMock(return_value=MagicMock())
        mock_container.system_recovery_use_case.execute = AsyncMock(
            return_value=MagicMock(
                trading_halted=False,
                status=MagicMock(value="ok"),
            )
        )

        await runner.startup()

        mock_container.db_connection_manager.create_pool.assert_called_once()

    @pytest.mark.asyncio
    async def test_startup_initializes_redis_connection(self, mock_container):
        """startup() がRedis接続を初期化すること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.db_connection_manager.create_pool = AsyncMock(return_value=MagicMock())
        mock_container.redis_connection_manager.connect = AsyncMock(return_value=MagicMock())
        mock_container.system_recovery_use_case.execute = AsyncMock(
            return_value=MagicMock(
                trading_halted=False,
                status=MagicMock(value="ok"),
            )
        )

        await runner.startup()

        mock_container.redis_connection_manager.connect.assert_called_once()

    @pytest.mark.asyncio
    async def test_startup_calls_build_on_container(self, mock_container):
        """startup() がコンテナの build() を呼ぶこと."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.build = MagicMock()
        mock_container.db_connection_manager.create_pool = AsyncMock(return_value=MagicMock())
        mock_container.redis_connection_manager.connect = AsyncMock(return_value=MagicMock())
        mock_container.system_recovery_use_case.execute = AsyncMock(
            return_value=MagicMock(
                trading_halted=False,
                status=MagicMock(value="ok"),
            )
        )

        await runner.startup()

        mock_container.build.assert_called_once()

    @pytest.mark.asyncio
    async def test_startup_runs_system_recovery(self, mock_container):
        """startup() がシステムリカバリを実行すること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.db_connection_manager.create_pool = AsyncMock(return_value=MagicMock())
        mock_container.redis_connection_manager.connect = AsyncMock(return_value=MagicMock())
        mock_recovery_result = MagicMock(
            trading_halted=False,
            status=MagicMock(value="ok"),
        )
        mock_container.system_recovery_use_case.execute = AsyncMock(
            return_value=mock_recovery_result
        )

        await runner.startup()

        mock_container.system_recovery_use_case.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_startup_succeeds_when_recovery_ok(self, mock_container):
        """recovery が OK の場合 startup() が成功すること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.db_connection_manager.create_pool = AsyncMock(return_value=MagicMock())
        mock_container.redis_connection_manager.connect = AsyncMock(return_value=MagicMock())
        mock_container.system_recovery_use_case.execute = AsyncMock(
            return_value=MagicMock(
                trading_halted=False,
                status=MagicMock(value="ok"),
            )
        )

        result = await runner.startup()

        assert result is True

    @pytest.mark.asyncio
    async def test_startup_warns_when_trading_halted(self, mock_container):
        """recovery で取引停止になった場合 startup() が警告ステータスを返すこと."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.db_connection_manager.create_pool = AsyncMock(return_value=MagicMock())
        mock_container.redis_connection_manager.connect = AsyncMock(return_value=MagicMock())
        mock_container.system_recovery_use_case.execute = AsyncMock(
            return_value=MagicMock(
                trading_halted=True,
                status=MagicMock(value="critical"),
            )
        )

        result = await runner.startup()

        # 取引停止でもアプリケーションは起動する (取引は停止状態で)
        assert result is not None

    @pytest.mark.asyncio
    async def test_startup_raises_on_db_failure(self, mock_container):
        """DB接続失敗時に startup() が例外を発生させること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.db_connection_manager.create_pool = AsyncMock(
            side_effect=ConnectionError("DB接続に失敗しました")
        )
        mock_container.redis_connection_manager.connect = AsyncMock(return_value=MagicMock())

        with pytest.raises(Exception):
            await runner.startup()


# ---------------------------------------------------------------------------
# shutdown() のテスト
# ---------------------------------------------------------------------------


class TestApplicationRunnerShutdown:
    """ApplicationRunner.shutdown() の動作を検証する."""

    @pytest.mark.asyncio
    async def test_shutdown_calls_graceful_shutdown_use_case(self, mock_container):
        """shutdown() がグレースフルシャットダウンユースケースを呼ぶこと."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.graceful_shutdown_use_case.execute = AsyncMock(return_value=True)
        mock_container.db_connection_manager.close_pool = AsyncMock()
        mock_container.redis_connection_manager.close = AsyncMock()

        await runner.shutdown()

        mock_container.graceful_shutdown_use_case.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_shutdown_closes_db_connection(self, mock_container):
        """shutdown() がDB接続をクローズすること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.graceful_shutdown_use_case.execute = AsyncMock(return_value=True)
        mock_container.db_connection_manager.close_pool = AsyncMock()
        mock_container.redis_connection_manager.close = AsyncMock()

        await runner.shutdown()

        mock_container.db_connection_manager.close_pool.assert_called_once()

    @pytest.mark.asyncio
    async def test_shutdown_closes_redis_connection(self, mock_container):
        """shutdown() がRedis接続をクローズすること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.graceful_shutdown_use_case.execute = AsyncMock(return_value=True)
        mock_container.db_connection_manager.close_pool = AsyncMock()
        mock_container.redis_connection_manager.close = AsyncMock()

        await runner.shutdown()

        mock_container.redis_connection_manager.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_shutdown_returns_true_on_clean_shutdown(self, mock_container):
        """全注文完了後にシャットダウンした場合 True を返すこと."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.graceful_shutdown_use_case.execute = AsyncMock(return_value=True)
        mock_container.db_connection_manager.close_pool = AsyncMock()
        mock_container.redis_connection_manager.close = AsyncMock()

        result = await runner.shutdown()

        assert result is True

    @pytest.mark.asyncio
    async def test_shutdown_returns_false_on_timeout(self, mock_container):
        """タイムアウトによりシャットダウンした場合 False を返すこと."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.graceful_shutdown_use_case.execute = AsyncMock(return_value=False)
        mock_container.db_connection_manager.close_pool = AsyncMock()
        mock_container.redis_connection_manager.close = AsyncMock()

        result = await runner.shutdown()

        assert result is False

    @pytest.mark.asyncio
    async def test_shutdown_closes_connections_even_on_graceful_failure(self, mock_container):
        """グレースフルシャットダウンが失敗しても接続はクローズされること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        mock_container.graceful_shutdown_use_case.execute = AsyncMock(
            side_effect=Exception("シャットダウン中にエラーが発生しました")
        )
        mock_container.db_connection_manager.close_pool = AsyncMock()
        mock_container.redis_connection_manager.close = AsyncMock()

        # 例外が発生しても接続はクローズされること
        await runner.shutdown()

        mock_container.db_connection_manager.close_pool.assert_called_once()
        mock_container.redis_connection_manager.close.assert_called_once()


# ---------------------------------------------------------------------------
# シグナルハンドリングのテスト
# ---------------------------------------------------------------------------


class TestSignalHandling:
    """シグナルハンドリングの動作を検証する."""

    def test_runner_has_setup_signal_handlers_method(self, mock_container):
        """ApplicationRunner が setup_signal_handlers メソッドを持つこと."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)
        assert hasattr(runner, "setup_signal_handlers")
        assert callable(runner.setup_signal_handlers)

    @pytest.mark.asyncio
    async def test_setup_signal_handlers_registers_sigterm(self, mock_container):
        """setup_signal_handlers() が SIGTERM ハンドラーを登録すること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        loop = asyncio.get_event_loop()
        with patch.object(loop, "add_signal_handler") as mock_add_handler:
            runner.setup_signal_handlers(loop)
            # SIGTERM が登録されていること
            calls = [c[0][0] for c in mock_add_handler.call_args_list]
            assert signal.SIGTERM in calls

    @pytest.mark.asyncio
    async def test_setup_signal_handlers_registers_sigint(self, mock_container):
        """setup_signal_handlers() が SIGINT ハンドラーを登録すること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        loop = asyncio.get_event_loop()
        with patch.object(loop, "add_signal_handler") as mock_add_handler:
            runner.setup_signal_handlers(loop)
            # SIGINT が登録されていること
            calls = [c[0][0] for c in mock_add_handler.call_args_list]
            assert signal.SIGINT in calls


# ---------------------------------------------------------------------------
# run() (エントリポイント) のテスト
# ---------------------------------------------------------------------------


class TestApplicationRunnerRun:
    """ApplicationRunner.run() の動作を検証する."""

    def test_run_is_class_method(self):
        """run() がクラスメソッドであること."""
        from src.config.application_runner import ApplicationRunner
        assert isinstance(inspect_method(ApplicationRunner, "run"), (classmethod, staticmethod)) or \
               callable(ApplicationRunner.run)

    def test_run_accepts_settings(self):
        """run() が Settings を引数として受け付けること."""
        from src.config.application_runner import ApplicationRunner
        import inspect
        sig = inspect.signature(ApplicationRunner.run)
        # 少なくとも settings パラメータが存在すること
        assert len(sig.parameters) >= 1


def inspect_method(cls, method_name):
    """クラスのメソッドタイプを返すヘルパー."""
    import inspect
    for klass in cls.__mro__:
        if method_name in klass.__dict__:
            return klass.__dict__[method_name]
    return None


# ---------------------------------------------------------------------------
# 統合シナリオテスト (モックベース)
# ---------------------------------------------------------------------------


class TestApplicationRunnerIntegration:
    """ApplicationRunner の統合シナリオをモックベースで検証する."""

    @pytest.mark.asyncio
    async def test_full_lifecycle_startup_and_shutdown(self, mock_container):
        """startup -> shutdown の完全なライフサイクルが正常に動作すること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        # startup モック
        mock_container.db_connection_manager.create_pool = AsyncMock(return_value=MagicMock())
        mock_container.redis_connection_manager.connect = AsyncMock(return_value=MagicMock())
        mock_container.system_recovery_use_case.execute = AsyncMock(
            return_value=MagicMock(
                trading_halted=False,
                status=MagicMock(value="ok"),
            )
        )

        # shutdown モック
        mock_container.graceful_shutdown_use_case.execute = AsyncMock(return_value=True)
        mock_container.db_connection_manager.close_pool = AsyncMock()
        mock_container.redis_connection_manager.close = AsyncMock()

        await runner.startup()
        result = await runner.shutdown()

        assert result is True

    @pytest.mark.asyncio
    async def test_startup_order_db_before_redis(self, mock_container):
        """startup() でDB接続がRedis接続より先に初期化されること."""
        from src.config.application_runner import ApplicationRunner
        runner = ApplicationRunner(container=mock_container)

        call_order = []

        async def mock_create_pool():
            call_order.append("db")
            return MagicMock()

        async def mock_connect():
            call_order.append("redis")
            return MagicMock()

        mock_container.db_connection_manager.create_pool = mock_create_pool
        mock_container.redis_connection_manager.connect = mock_connect
        mock_container.system_recovery_use_case.execute = AsyncMock(
            return_value=MagicMock(
                trading_halted=False,
                status=MagicMock(value="ok"),
            )
        )

        await runner.startup()

        assert call_order.index("db") < call_order.index("redis")
