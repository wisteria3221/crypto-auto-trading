"""
Redis 接続管理のテスト。

タスク 5.1: Redis 接続管理（src/frameworks/redis/connection.py）を実装する。
redis.asyncio を用いた接続プール作成とヘルスチェックを含む。
(要件: 10)

redis.asyncio をモックして、実際の Redis サーバーなしでテストを行う。
"""

import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestConnectionModuleExists:
    """connection.py モジュールの存在確認テスト。"""

    def test_connection_module_file_exists(self) -> None:
        """src/frameworks/redis/connection.py ファイルが存在すること。"""
        module_path = PROJECT_ROOT / "src" / "frameworks" / "redis" / "connection.py"
        assert module_path.is_file(), "src/frameworks/redis/connection.py が存在しません"

    def test_connection_module_is_importable(self) -> None:
        """connection モジュールがインポート可能であること。"""
        from src.frameworks.redis import connection  # noqa: F401

        assert connection is not None


class TestRedisConnectionManagerClass:
    """RedisConnectionManager クラスの定義テスト。"""

    def test_class_exists(self) -> None:
        """RedisConnectionManager クラスが定義されていること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        assert RedisConnectionManager is not None

    def test_constructor_accepts_redis_url(self) -> None:
        """コンストラクタが redis_url を受け取ること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        assert manager._redis_url == "redis://localhost:6379/0"

    def test_constructor_accepts_max_connections(self) -> None:
        """コンストラクタが max_connections パラメータを受け取ること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
            max_connections=20,
        )
        assert manager._max_connections == 20

    def test_constructor_accepts_socket_timeout(self) -> None:
        """コンストラクタが socket_timeout パラメータを受け取ること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
            socket_timeout=10.0,
        )
        assert manager._socket_timeout == 10.0

    def test_constructor_accepts_socket_connect_timeout(self) -> None:
        """コンストラクタが socket_connect_timeout パラメータを受け取ること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
            socket_connect_timeout=5.0,
        )
        assert manager._socket_connect_timeout == 5.0

    def test_default_max_connections(self) -> None:
        """max_connections のデフォルト値が 10 であること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        assert manager._max_connections == 10

    def test_default_socket_timeout(self) -> None:
        """socket_timeout のデフォルト値が 5.0 であること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        assert manager._socket_timeout == 5.0

    def test_default_socket_connect_timeout(self) -> None:
        """socket_connect_timeout のデフォルト値が 5.0 であること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        assert manager._socket_connect_timeout == 5.0

    def test_client_initially_none(self) -> None:
        """初期化直後は _client が None であること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        assert manager._client is None

    def test_has_connect_method(self) -> None:
        """connect メソッドが定義されていること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        assert hasattr(RedisConnectionManager, "connect")
        assert callable(getattr(RedisConnectionManager, "connect"))

    def test_has_close_method(self) -> None:
        """close メソッドが定義されていること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        assert hasattr(RedisConnectionManager, "close")
        assert callable(getattr(RedisConnectionManager, "close"))

    def test_has_health_check_method(self) -> None:
        """health_check メソッドが定義されていること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        assert hasattr(RedisConnectionManager, "health_check")
        assert callable(getattr(RedisConnectionManager, "health_check"))

    def test_has_client_property(self) -> None:
        """client プロパティが定義されていること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        assert hasattr(RedisConnectionManager, "client")

    def test_has_is_connected_property(self) -> None:
        """is_connected プロパティが定義されていること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        assert hasattr(RedisConnectionManager, "is_connected")


class TestConnect:
    """connect メソッドのテスト。"""

    @pytest.fixture
    def manager(self):
        """テスト用の RedisConnectionManager インスタンスを返す。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        return RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
            max_connections=10,
            socket_timeout=5.0,
            socket_connect_timeout=5.0,
        )

    @pytest.mark.asyncio
    async def test_connect_creates_redis_client(self, manager) -> None:
        """connect が redis.asyncio.from_url を呼び出して Redis クライアントを作成すること。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ) as mock_from_url:
            await manager.connect()
            mock_from_url.assert_called_once()

    @pytest.mark.asyncio
    async def test_connect_passes_redis_url(self, manager) -> None:
        """connect が redis_url を redis.asyncio.from_url に渡すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ) as mock_from_url:
            await manager.connect()
            args, kwargs = mock_from_url.call_args
            assert args[0] == "redis://localhost:6379/0"

    @pytest.mark.asyncio
    async def test_connect_passes_max_connections(self, manager) -> None:
        """connect が max_connections を redis.asyncio.from_url に渡すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ) as mock_from_url:
            await manager.connect()
            _, kwargs = mock_from_url.call_args
            assert kwargs.get("max_connections") == 10

    @pytest.mark.asyncio
    async def test_connect_passes_socket_timeout(self, manager) -> None:
        """connect が socket_timeout を redis.asyncio.from_url に渡すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ) as mock_from_url:
            await manager.connect()
            _, kwargs = mock_from_url.call_args
            assert kwargs.get("socket_timeout") == 5.0

    @pytest.mark.asyncio
    async def test_connect_passes_socket_connect_timeout(self, manager) -> None:
        """connect が socket_connect_timeout を redis.asyncio.from_url に渡すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ) as mock_from_url:
            await manager.connect()
            _, kwargs = mock_from_url.call_args
            assert kwargs.get("socket_connect_timeout") == 5.0

    @pytest.mark.asyncio
    async def test_connect_passes_decode_responses(self, manager) -> None:
        """connect が decode_responses=True を redis.asyncio.from_url に渡すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ) as mock_from_url:
            await manager.connect()
            _, kwargs = mock_from_url.call_args
            assert kwargs.get("decode_responses") is True

    @pytest.mark.asyncio
    async def test_connect_stores_client_instance(self, manager) -> None:
        """connect が内部の _client にクライアントインスタンスを格納すること。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ):
            await manager.connect()
            assert manager._client is mock_client

    @pytest.mark.asyncio
    async def test_connect_returns_client_instance(self, manager) -> None:
        """connect がクライアントインスタンスを返すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ):
            result = await manager.connect()
            assert result is mock_client

    @pytest.mark.asyncio
    async def test_connect_verifies_connection_with_ping(self, manager) -> None:
        """connect が PING コマンドで接続を検証すること。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ):
            await manager.connect()
            mock_client.ping.assert_called_once()

    @pytest.mark.asyncio
    async def test_connect_raises_on_connection_failure(self, manager) -> None:
        """redis.asyncio.from_url が例外を投げた場合、例外が伝播すること。"""
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            side_effect=ConnectionError("Connection refused"),
        ):
            with pytest.raises(ConnectionError, match="Connection refused"):
                await manager.connect()

    @pytest.mark.asyncio
    async def test_connect_raises_on_ping_failure(self, manager) -> None:
        """PING コマンドが失敗した場合、例外が伝播すること。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(side_effect=ConnectionError("PING failed"))
        mock_client.aclose = AsyncMock()
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ):
            with pytest.raises(ConnectionError, match="PING failed"):
                await manager.connect()

    @pytest.mark.asyncio
    async def test_connect_idempotent_when_already_connected(self, manager) -> None:
        """既にクライアントが接続済みの場合、再接続せず既存のクライアントを返すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ) as mock_from_url:
            await manager.connect()
            result = await manager.connect()
            # from_url は1回だけ呼ばれること
            assert mock_from_url.call_count == 1
            assert result is mock_client


class TestClose:
    """close メソッドのテスト。"""

    @pytest.fixture
    def manager(self):
        """テスト用の RedisConnectionManager インスタンスを返す。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        return RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
        )

    @pytest.mark.asyncio
    async def test_close_calls_client_aclose(self, manager) -> None:
        """close がクライアントの aclose メソッドを呼び出すこと。"""
        mock_client = AsyncMock()
        manager._client = mock_client
        await manager.close()
        mock_client.aclose.assert_called_once()

    @pytest.mark.asyncio
    async def test_close_sets_client_to_none(self, manager) -> None:
        """close 後に _client が None になること。"""
        mock_client = AsyncMock()
        manager._client = mock_client
        await manager.close()
        assert manager._client is None

    @pytest.mark.asyncio
    async def test_close_noop_when_no_client(self, manager) -> None:
        """クライアントが未作成の場合、close はエラーなく完了すること。"""
        assert manager._client is None
        await manager.close()  # 例外が発生しないことを確認
        assert manager._client is None


class TestHealthCheck:
    """health_check メソッドのテスト。"""

    @pytest.fixture
    def manager(self):
        """テスト用の RedisConnectionManager インスタンスを返す。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        return RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
        )

    @pytest.mark.asyncio
    async def test_health_check_returns_true_on_success(self, manager) -> None:
        """ヘルスチェックが成功した場合に True を返すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        manager._client = mock_client
        result = await manager.health_check()
        assert result is True

    @pytest.mark.asyncio
    async def test_health_check_executes_ping(self, manager) -> None:
        """ヘルスチェックが PING コマンドを実行すること。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        manager._client = mock_client
        await manager.health_check()
        mock_client.ping.assert_called_once()

    @pytest.mark.asyncio
    async def test_health_check_returns_false_on_exception(self, manager) -> None:
        """ヘルスチェック中に例外が発生した場合に False を返すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(side_effect=Exception("Redis error"))
        manager._client = mock_client
        result = await manager.health_check()
        assert result is False

    @pytest.mark.asyncio
    async def test_health_check_returns_false_when_no_client(self, manager) -> None:
        """クライアントが未作成の場合に False を返すこと。"""
        assert manager._client is None
        result = await manager.health_check()
        assert result is False

    @pytest.mark.asyncio
    async def test_health_check_returns_false_on_ping_false(self, manager) -> None:
        """PING が False を返した場合に False を返すこと。"""
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=False)
        manager._client = mock_client
        result = await manager.health_check()
        assert result is False


class TestClientProperty:
    """client プロパティのテスト。"""

    def test_client_returns_client_instance(self) -> None:
        """client プロパティがクライアントインスタンスを返すこと。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        mock_client = MagicMock()
        manager._client = mock_client
        assert manager.client is mock_client

    def test_client_returns_none_when_not_initialized(self) -> None:
        """クライアントが未初期化の場合に None を返すこと。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        assert manager.client is None


class TestIsConnectedProperty:
    """is_connected プロパティのテスト。"""

    def test_is_connected_returns_false_when_no_client(self) -> None:
        """クライアントが未作成の場合に False を返すこと。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        assert manager.is_connected is False

    def test_is_connected_returns_true_when_client_exists(self) -> None:
        """クライアントが存在する場合に True を返すこと。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(redis_url="redis://localhost:6379/0")
        manager._client = MagicMock()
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
        from src.frameworks.redis.connection import create_from_settings

        assert callable(create_from_settings)

    def test_create_from_settings_returns_manager(self, env_vars) -> None:
        """create_from_settings が RedisConnectionManager を返すこと。"""
        from src.config.settings import Settings
        from src.frameworks.redis.connection import (
            RedisConnectionManager,
            create_from_settings,
        )

        settings = Settings()
        manager = create_from_settings(settings)
        assert isinstance(manager, RedisConnectionManager)

    def test_create_from_settings_uses_redis_url(self, env_vars) -> None:
        """create_from_settings が Settings の redis_url を使用すること。"""
        from src.config.settings import Settings
        from src.frameworks.redis.connection import create_from_settings

        settings = Settings()
        manager = create_from_settings(settings)
        assert manager._redis_url == settings.redis_url


class TestAsyncContextManager:
    """async context manager プロトコルのテスト。"""

    @pytest.mark.asyncio
    async def test_async_context_manager_connects(self) -> None:
        """async with 構文でクライアントが接続されること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
        )
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ):
            async with manager as m:
                assert m is manager
                assert m._client is mock_client

    @pytest.mark.asyncio
    async def test_async_context_manager_closes_on_exit(self) -> None:
        """async with 構文の終了時にクライアントがクローズされること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
        )
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ):
            async with manager:
                pass
            # 終了後にクライアントがクローズされていること
            mock_client.aclose.assert_called_once()
            assert manager._client is None

    @pytest.mark.asyncio
    async def test_async_context_manager_closes_on_exception(self) -> None:
        """async with 構文で例外が発生してもクライアントがクローズされること。"""
        from src.frameworks.redis.connection import RedisConnectionManager

        manager = RedisConnectionManager(
            redis_url="redis://localhost:6379/0",
        )
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock(return_value=True)
        with patch(
            "src.frameworks.redis.connection.redis_asyncio.from_url",
            return_value=mock_client,
        ):
            with pytest.raises(ValueError, match="test error"):
                async with manager:
                    raise ValueError("test error")
            # 例外発生後もクライアントがクローズされていること
            mock_client.aclose.assert_called_once()
            assert manager._client is None
