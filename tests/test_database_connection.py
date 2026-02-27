"""
DB 接続管理のテスト。

タスク 4.3: DB 接続管理（src/frameworks/database/connection.py）を実装する。
asyncpg のコネクションプール作成、ヘルスチェック、グレースフルシャットダウン時のプールクローズを含む。
(要件: 10)

asyncpg をモックして、実際のデータベースなしでテストを行う。
"""

import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestConnectionModuleExists:
    """connection.py モジュールの存在確認テスト。"""

    def test_connection_module_file_exists(self) -> None:
        """src/frameworks/database/connection.py ファイルが存在すること。"""
        module_path = PROJECT_ROOT / "src" / "frameworks" / "database" / "connection.py"
        assert module_path.is_file(), "src/frameworks/database/connection.py が存在しません"

    def test_connection_module_is_importable(self) -> None:
        """connection モジュールがインポート可能であること。"""
        from src.frameworks.database import connection  # noqa: F401

        assert connection is not None


class TestDatabaseConnectionManagerClass:
    """DatabaseConnectionManager クラスの定義テスト。"""

    def test_class_exists(self) -> None:
        """DatabaseConnectionManager クラスが定義されていること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        assert DatabaseConnectionManager is not None

    def test_constructor_accepts_database_url(self) -> None:
        """コンストラクタが database_url を受け取ること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        assert manager._database_url == "postgresql://user:pass@localhost/db"

    def test_constructor_accepts_min_size(self) -> None:
        """コンストラクタが min_size パラメータを受け取ること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost/db",
            min_size=5,
        )
        assert manager._min_size == 5

    def test_constructor_accepts_max_size(self) -> None:
        """コンストラクタが max_size パラメータを受け取ること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost/db",
            max_size=20,
        )
        assert manager._max_size == 20

    def test_constructor_accepts_command_timeout(self) -> None:
        """コンストラクタが command_timeout パラメータを受け取ること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost/db",
            command_timeout=30.0,
        )
        assert manager._command_timeout == 30.0

    def test_default_min_size(self) -> None:
        """min_size のデフォルト値が 2 であること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        assert manager._min_size == 2

    def test_default_max_size(self) -> None:
        """max_size のデフォルト値が 10 であること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        assert manager._max_size == 10

    def test_default_command_timeout(self) -> None:
        """command_timeout のデフォルト値が 60.0 であること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        assert manager._command_timeout == 60.0

    def test_pool_initially_none(self) -> None:
        """初期化直後は _pool が None であること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        assert manager._pool is None

    def test_has_create_pool_method(self) -> None:
        """create_pool メソッドが定義されていること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        assert hasattr(DatabaseConnectionManager, "create_pool")
        assert callable(getattr(DatabaseConnectionManager, "create_pool"))

    def test_has_close_pool_method(self) -> None:
        """close_pool メソッドが定義されていること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        assert hasattr(DatabaseConnectionManager, "close_pool")
        assert callable(getattr(DatabaseConnectionManager, "close_pool"))

    def test_has_health_check_method(self) -> None:
        """health_check メソッドが定義されていること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        assert hasattr(DatabaseConnectionManager, "health_check")
        assert callable(getattr(DatabaseConnectionManager, "health_check"))

    def test_has_get_pool_property(self) -> None:
        """pool プロパティが定義されていること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        assert hasattr(DatabaseConnectionManager, "pool")

    def test_has_is_connected_property(self) -> None:
        """is_connected プロパティが定義されていること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        assert hasattr(DatabaseConnectionManager, "is_connected")


class TestCreatePool:
    """create_pool メソッドのテスト。"""

    @pytest.fixture
    def manager(self):
        """テスト用の DatabaseConnectionManager インスタンスを返す。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        return DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost:5432/testdb",
            min_size=2,
            max_size=10,
            command_timeout=60.0,
        )

    @pytest.mark.asyncio
    async def test_create_pool_calls_asyncpg_create_pool(self, manager) -> None:
        """create_pool が asyncpg.create_pool を呼び出すこと。"""
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool) as mock_create:
            await manager.create_pool()
            mock_create.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_pool_passes_database_url(self, manager) -> None:
        """create_pool が database_url を asyncpg.create_pool に渡すこと。"""
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool) as mock_create:
            await manager.create_pool()
            call_kwargs = mock_create.call_args
            # 第一位置引数または dsn キーワード引数として database_url が渡されること
            args, kwargs = call_kwargs
            assert "postgresql://user:pass@localhost:5432/testdb" in args or kwargs.get("dsn") == "postgresql://user:pass@localhost:5432/testdb"

    @pytest.mark.asyncio
    async def test_create_pool_passes_min_size(self, manager) -> None:
        """create_pool が min_size を asyncpg.create_pool に渡すこと。"""
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool) as mock_create:
            await manager.create_pool()
            _, kwargs = mock_create.call_args
            assert kwargs.get("min_size") == 2

    @pytest.mark.asyncio
    async def test_create_pool_passes_max_size(self, manager) -> None:
        """create_pool が max_size を asyncpg.create_pool に渡すこと。"""
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool) as mock_create:
            await manager.create_pool()
            _, kwargs = mock_create.call_args
            assert kwargs.get("max_size") == 10

    @pytest.mark.asyncio
    async def test_create_pool_passes_command_timeout(self, manager) -> None:
        """create_pool が command_timeout を asyncpg.create_pool に渡すこと。"""
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool) as mock_create:
            await manager.create_pool()
            _, kwargs = mock_create.call_args
            assert kwargs.get("command_timeout") == 60.0

    @pytest.mark.asyncio
    async def test_create_pool_stores_pool_instance(self, manager) -> None:
        """create_pool が内部の _pool にプールインスタンスを格納すること。"""
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool):
            await manager.create_pool()
            assert manager._pool is mock_pool

    @pytest.mark.asyncio
    async def test_create_pool_returns_pool_instance(self, manager) -> None:
        """create_pool がプールインスタンスを返すこと。"""
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool):
            result = await manager.create_pool()
            assert result is mock_pool

    @pytest.mark.asyncio
    async def test_create_pool_raises_on_connection_failure(self, manager) -> None:
        """asyncpg.create_pool が例外を投げた場合、例外が伝播すること。"""
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, side_effect=OSError("Connection refused")):
            with pytest.raises(OSError, match="Connection refused"):
                await manager.create_pool()

    @pytest.mark.asyncio
    async def test_create_pool_idempotent_when_already_created(self, manager) -> None:
        """既にプールが作成されている場合、再度作成せず既存のプールを返すこと。"""
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool) as mock_create:
            await manager.create_pool()
            result = await manager.create_pool()
            # asyncpg.create_pool は1回だけ呼ばれること
            assert mock_create.call_count == 1
            assert result is mock_pool


class TestClosePool:
    """close_pool メソッドのテスト。"""

    @pytest.fixture
    def manager(self):
        """テスト用の DatabaseConnectionManager インスタンスを返す。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        return DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost:5432/testdb",
        )

    @pytest.mark.asyncio
    async def test_close_pool_calls_pool_close(self, manager) -> None:
        """close_pool がプールの close メソッドを呼び出すこと。"""
        mock_pool = AsyncMock()
        manager._pool = mock_pool
        await manager.close_pool()
        mock_pool.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_close_pool_sets_pool_to_none(self, manager) -> None:
        """close_pool 後に _pool が None になること。"""
        mock_pool = AsyncMock()
        manager._pool = mock_pool
        await manager.close_pool()
        assert manager._pool is None

    @pytest.mark.asyncio
    async def test_close_pool_noop_when_no_pool(self, manager) -> None:
        """プールが未作成の場合、close_pool はエラーなく完了すること。"""
        assert manager._pool is None
        await manager.close_pool()  # 例外が発生しないことを確認
        assert manager._pool is None


class TestHealthCheck:
    """health_check メソッドのテスト。"""

    @pytest.fixture
    def manager(self):
        """テスト用の DatabaseConnectionManager インスタンスを返す。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        return DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost:5432/testdb",
        )

    @staticmethod
    def _make_pool_with_connection(mock_connection):
        """acquire() が async context manager として動作するモックプールを作成する。"""
        mock_pool = MagicMock()
        # acquire() が返すオブジェクトを async context manager にする
        acm = AsyncMock()
        acm.__aenter__ = AsyncMock(return_value=mock_connection)
        acm.__aexit__ = AsyncMock(return_value=None)
        mock_pool.acquire.return_value = acm
        mock_pool.close = AsyncMock()
        return mock_pool

    @pytest.mark.asyncio
    async def test_health_check_returns_true_on_success(self, manager) -> None:
        """ヘルスチェックが成功した場合に True を返すこと。"""
        mock_connection = AsyncMock()
        mock_connection.fetchval = AsyncMock(return_value=1)
        manager._pool = self._make_pool_with_connection(mock_connection)
        result = await manager.health_check()
        assert result is True

    @pytest.mark.asyncio
    async def test_health_check_executes_select_1(self, manager) -> None:
        """ヘルスチェックが SELECT 1 クエリを実行すること。"""
        mock_connection = AsyncMock()
        mock_connection.fetchval = AsyncMock(return_value=1)
        manager._pool = self._make_pool_with_connection(mock_connection)
        await manager.health_check()
        mock_connection.fetchval.assert_called_once_with("SELECT 1")

    @pytest.mark.asyncio
    async def test_health_check_returns_false_on_exception(self, manager) -> None:
        """ヘルスチェック中に例外が発生した場合に False を返すこと。"""
        mock_connection = AsyncMock()
        mock_connection.fetchval = AsyncMock(side_effect=Exception("DB error"))
        manager._pool = self._make_pool_with_connection(mock_connection)
        result = await manager.health_check()
        assert result is False

    @pytest.mark.asyncio
    async def test_health_check_returns_false_when_no_pool(self, manager) -> None:
        """プールが未作成の場合に False を返すこと。"""
        assert manager._pool is None
        result = await manager.health_check()
        assert result is False


class TestPoolProperty:
    """pool プロパティのテスト。"""

    def test_pool_returns_pool_instance(self) -> None:
        """pool プロパティがプールインスタンスを返すこと。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        mock_pool = MagicMock()
        manager._pool = mock_pool
        assert manager.pool is mock_pool

    def test_pool_returns_none_when_not_initialized(self) -> None:
        """プールが未初期化の場合に None を返すこと。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        assert manager.pool is None


class TestIsConnectedProperty:
    """is_connected プロパティのテスト。"""

    def test_is_connected_returns_false_when_no_pool(self) -> None:
        """プールが未作成の場合に False を返すこと。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        assert manager.is_connected is False

    def test_is_connected_returns_true_when_pool_exists(self) -> None:
        """プールが存在する場合に True を返すこと。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(database_url="postgresql://user:pass@localhost/db")
        manager._pool = MagicMock()
        assert manager.is_connected is True


class TestCreateFromSettings:
    """Settings クラスとの統合テスト。"""

    @pytest.fixture
    def env_vars(self):
        """テスト用の環境変数を設定する。"""
        env = {
            "DATABASE_URL": "postgresql://crypto_user:crypto_pass@localhost:5432/crypto_trading",
            "REDIS_URL": "redis://localhost:6379/0",
            "ENCRYPTION_KEY": "test-key-for-testing",
            "JWT_SECRET": "test-jwt-secret-min-32-characters-long!!",
            "EXCHANGE_NAME": "coincheck",
            "EXCHANGE_API_KEY": "test-api-key",
            "EXCHANGE_API_SECRET": "test-api-secret",
        }
        with patch.dict(os.environ, env, clear=False):
            yield env

    def test_create_from_settings_function_exists(self) -> None:
        """create_from_settings ファクトリ関数が存在すること。"""
        from src.frameworks.database.connection import create_from_settings

        assert callable(create_from_settings)

    def test_create_from_settings_returns_manager(self, env_vars) -> None:
        """create_from_settings が DatabaseConnectionManager を返すこと。"""
        from src.config.settings import Settings
        from src.frameworks.database.connection import (
            DatabaseConnectionManager,
            create_from_settings,
        )

        settings = Settings()
        manager = create_from_settings(settings)
        assert isinstance(manager, DatabaseConnectionManager)

    def test_create_from_settings_uses_database_url(self, env_vars) -> None:
        """create_from_settings が Settings の database_url を使用すること。"""
        from src.config.settings import Settings
        from src.frameworks.database.connection import create_from_settings

        settings = Settings()
        manager = create_from_settings(settings)
        assert manager._database_url == settings.database_url


class TestAsyncContextManager:
    """async context manager プロトコルのテスト。"""

    @pytest.mark.asyncio
    async def test_async_context_manager_creates_pool(self) -> None:
        """async with 構文でプールが作成されること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost:5432/testdb",
        )
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool):
            async with manager as m:
                assert m is manager
                assert m._pool is mock_pool

    @pytest.mark.asyncio
    async def test_async_context_manager_closes_pool_on_exit(self) -> None:
        """async with 構文の終了時にプールがクローズされること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost:5432/testdb",
        )
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool):
            async with manager:
                pass
            # 終了後にプールがクローズされていること
            mock_pool.close.assert_called_once()
            assert manager._pool is None

    @pytest.mark.asyncio
    async def test_async_context_manager_closes_pool_on_exception(self) -> None:
        """async with 構文で例外が発生してもプールがクローズされること。"""
        from src.frameworks.database.connection import DatabaseConnectionManager

        manager = DatabaseConnectionManager(
            database_url="postgresql://user:pass@localhost:5432/testdb",
        )
        mock_pool = AsyncMock()
        with patch("src.frameworks.database.connection.asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool):
            with pytest.raises(ValueError, match="test error"):
                async with manager:
                    raise ValueError("test error")
            # 例外発生後もプールがクローズされていること
            mock_pool.close.assert_called_once()
            assert manager._pool is None
