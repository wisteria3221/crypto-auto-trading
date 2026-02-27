"""
Redis ベースの非同期レートリミッターのテスト。

タスク 5.4: Redis ベースの非同期レートリミッター（src/frameworks/redis/rate_limiter.py）を実装する。
RateLimiter インターフェースを実装し、取引所ごとの秒間・分間リクエスト数を TTL 付きカウンターで制御する。
(要件: 1)

Redis をモックして、実際の Redis サーバーなしでテストを行う。
"""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.exceptions.domain_exceptions import RateLimitError
from src.use_cases.interfaces.rate_limiter import RateLimiter

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestRateLimiterModuleExists:
    """rate_limiter.py モジュールの存在確認テスト。"""

    def test_module_file_exists(self) -> None:
        """src/frameworks/redis/rate_limiter.py ファイルが存在すること。"""
        module_path = PROJECT_ROOT / "src" / "frameworks" / "redis" / "rate_limiter.py"
        assert module_path.is_file(), "src/frameworks/redis/rate_limiter.py が存在しません"

    def test_module_is_importable(self) -> None:
        """rate_limiter モジュールがインポート可能であること。"""
        from src.frameworks.redis import rate_limiter  # noqa: F401

        assert rate_limiter is not None


class TestRedisRateLimiterClass:
    """RedisRateLimiter クラスの定義テスト。"""

    def test_class_exists(self) -> None:
        """RedisRateLimiter クラスが定義されていること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        assert RedisRateLimiter is not None

    def test_implements_rate_limiter_interface(self) -> None:
        """RedisRateLimiter が RateLimiter ABC を実装していること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        assert issubclass(RedisRateLimiter, RateLimiter)

    def test_constructor_accepts_required_parameters(self) -> None:
        """コンストラクタが connection_manager, exchange_id, レート制限設定を受け取ること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        assert limiter._connection_manager is mock_manager
        assert limiter._exchange_id == "coincheck"
        assert limiter._max_requests_per_second == 10
        assert limiter._max_requests_per_minute == 300

    def test_has_acquire_method(self) -> None:
        """acquire メソッドが定義されていること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        assert hasattr(RedisRateLimiter, "acquire")
        assert callable(getattr(RedisRateLimiter, "acquire"))

    def test_has_is_limited_method(self) -> None:
        """is_limited メソッドが定義されていること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        assert hasattr(RedisRateLimiter, "is_limited")
        assert callable(getattr(RedisRateLimiter, "is_limited"))


class TestSecondKeyFormat:
    """秒間レートリミットの Redis キー形式テスト。"""

    def test_second_key_format(self) -> None:
        """秒間キーが ratelimit:{exchange_id}:sec:{timestamp} 形式であること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        ts = 1707400000
        key = limiter._second_key(ts)
        assert key == "ratelimit:coincheck:sec:1707400000"

    def test_second_key_for_different_exchange(self) -> None:
        """異なる取引所の秒間キーが正しいこと。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="binance",
            max_requests_per_second=20,
            max_requests_per_minute=1200,
        )
        ts = 1707400123
        key = limiter._second_key(ts)
        assert key == "ratelimit:binance:sec:1707400123"


class TestMinuteKeyFormat:
    """分間レートリミットの Redis キー形式テスト。"""

    def test_minute_key_format(self) -> None:
        """分間キーが ratelimit:{exchange_id}:min:{timestamp_minute} 形式であること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        # timestamp_minute は秒を切り捨てた値（60秒単位）
        ts_minute = 1707400020  # 1707400020 // 60 = 28456667 -> 28456667 * 60 = 1707400020
        key = limiter._minute_key(ts_minute)
        assert key == "ratelimit:coincheck:min:1707400020"

    def test_minute_key_for_different_exchange(self) -> None:
        """異なる取引所の分間キーが正しいこと。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="binance",
            max_requests_per_second=20,
            max_requests_per_minute=1200,
        )
        ts_minute = 1707400080
        key = limiter._minute_key(ts_minute)
        assert key == "ratelimit:binance:min:1707400080"


class TestAcquire:
    """acquire メソッドのテスト。"""

    @pytest.fixture
    def mock_redis_client(self):
        """モック Redis クライアントを返す。"""
        client = AsyncMock()
        client.incr = AsyncMock(return_value=1)
        client.expire = AsyncMock(return_value=True)
        client.get = AsyncMock(return_value=None)
        return client

    @pytest.fixture
    def limiter_with_mock(self, mock_redis_client):
        """モック Redis クライアントを持つ RedisRateLimiter を返す。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        return RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )

    async def test_acquire_increments_second_counter(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """acquire が秒間カウンターを INCR すること。"""
        await limiter_with_mock.acquire()
        # incr が少なくとも1回呼ばれている（秒間キーに対して）
        incr_calls = mock_redis_client.incr.call_args_list
        sec_key_calls = [
            c for c in incr_calls if "sec" in str(c)
        ]
        assert len(sec_key_calls) >= 1

    async def test_acquire_increments_minute_counter(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """acquire が分間カウンターを INCR すること。"""
        await limiter_with_mock.acquire()
        incr_calls = mock_redis_client.incr.call_args_list
        min_key_calls = [
            c for c in incr_calls if "min" in str(c)
        ]
        assert len(min_key_calls) >= 1

    async def test_acquire_sets_ttl_on_second_key(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """acquire が秒間キーに TTL 2秒を設定すること。"""
        # INCR の戻り値が 1（新規キー作成）の場合、expire を呼ぶ
        mock_redis_client.incr = AsyncMock(return_value=1)
        await limiter_with_mock.acquire()
        expire_calls = mock_redis_client.expire.call_args_list
        sec_expire_calls = [
            c for c in expire_calls if "sec" in str(c)
        ]
        assert len(sec_expire_calls) >= 1
        # TTL が 2 秒であること
        for call in sec_expire_calls:
            args, kwargs = call
            assert args[1] == 2

    async def test_acquire_sets_ttl_on_minute_key(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """acquire が分間キーに TTL 62秒を設定すること。"""
        mock_redis_client.incr = AsyncMock(return_value=1)
        await limiter_with_mock.acquire()
        expire_calls = mock_redis_client.expire.call_args_list
        min_expire_calls = [
            c for c in expire_calls if "min" in str(c)
        ]
        assert len(min_expire_calls) >= 1
        for call in min_expire_calls:
            args, kwargs = call
            assert args[1] == 62

    async def test_acquire_raises_when_second_limit_exceeded(
        self, mock_redis_client
    ) -> None:
        """秒間リクエスト上限を超えた場合に RateLimitError が発生すること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=5,
            max_requests_per_minute=300,
        )
        # 秒間カウンターが既に上限を超えている
        mock_redis_client.incr = AsyncMock(return_value=6)
        with pytest.raises(RateLimitError):
            await limiter.acquire()

    async def test_acquire_raises_when_minute_limit_exceeded(
        self, mock_redis_client
    ) -> None:
        """分間リクエスト上限を超えた場合に RateLimitError が発生すること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=5,
        )
        # 秒間は問題ないが、分間が上限を超えている
        call_count = 0

        async def mock_incr(key):
            nonlocal call_count
            call_count += 1
            if "sec" in key:
                return 1  # 秒間は問題なし
            return 6  # 分間は上限超過

        mock_redis_client.incr = mock_incr
        with pytest.raises(RateLimitError):
            await limiter.acquire()

    async def test_acquire_succeeds_within_limits(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """リクエスト数が制限内の場合は例外が発生しないこと。"""
        mock_redis_client.incr = AsyncMock(return_value=3)
        # 例外なしで完了すること
        await limiter_with_mock.acquire()

    async def test_acquire_raises_when_client_not_connected(self) -> None:
        """Redis クライアントが未接続の場合に ConnectionError が発生すること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        mock_manager.client = None
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        with pytest.raises(ConnectionError):
            await limiter.acquire()

    async def test_acquire_does_not_set_expire_when_key_already_exists(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """既存キー（INCR 戻り値 > 1）の場合は expire を呼ばないこと。"""
        mock_redis_client.incr = AsyncMock(return_value=5)
        await limiter_with_mock.acquire()
        # expire は呼ばれないはず
        mock_redis_client.expire.assert_not_called()


class TestIsLimited:
    """is_limited メソッドのテスト。"""

    @pytest.fixture
    def mock_redis_client(self):
        """モック Redis クライアントを返す。"""
        client = AsyncMock()
        client.get = AsyncMock(return_value=None)
        return client

    @pytest.fixture
    def limiter_with_mock(self, mock_redis_client):
        """モック Redis クライアントを持つ RedisRateLimiter を返す。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        return RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )

    async def test_is_limited_returns_false_when_no_counters(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """カウンターが存在しない場合は False を返すこと。"""
        mock_redis_client.get = AsyncMock(return_value=None)
        result = await limiter_with_mock.is_limited()
        assert result is False

    async def test_is_limited_returns_false_when_within_limits(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """カウンターが制限内の場合は False を返すこと。"""
        mock_redis_client.get = AsyncMock(return_value="5")
        result = await limiter_with_mock.is_limited()
        assert result is False

    async def test_is_limited_returns_true_when_second_limit_exceeded(
        self, mock_redis_client
    ) -> None:
        """秒間制限を超えている場合は True を返すこと。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=5,
            max_requests_per_minute=300,
        )

        async def mock_get(key):
            if "sec" in key:
                return "6"
            return "1"

        mock_redis_client.get = mock_get
        result = await limiter.is_limited()
        assert result is True

    async def test_is_limited_returns_true_when_minute_limit_exceeded(
        self, mock_redis_client
    ) -> None:
        """分間制限を超えている場合は True を返すこと。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=5,
        )

        async def mock_get(key):
            if "sec" in key:
                return "1"
            return "6"

        mock_redis_client.get = mock_get
        result = await limiter.is_limited()
        assert result is True

    async def test_is_limited_does_not_increment_counters(
        self, limiter_with_mock, mock_redis_client
    ) -> None:
        """is_limited はカウンターをインクリメントしないこと。"""
        mock_redis_client.get = AsyncMock(return_value="3")
        await limiter_with_mock.is_limited()
        mock_redis_client.incr.assert_not_called()

    async def test_is_limited_raises_when_client_not_connected(self) -> None:
        """Redis クライアントが未接続の場合に ConnectionError が発生すること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_manager = MagicMock()
        mock_manager.client = None
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        with pytest.raises(ConnectionError):
            await limiter.is_limited()


class TestRedisConnectionErrorHandling:
    """Redis 接続エラーのグレースフルハンドリングテスト。"""

    async def test_acquire_handles_redis_error_gracefully(self) -> None:
        """acquire が Redis エラー時に適切な例外を発生させること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_client = AsyncMock()
        mock_client.incr = AsyncMock(side_effect=Exception("Redis connection refused"))
        mock_manager = MagicMock()
        mock_manager.client = mock_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        with pytest.raises(ConnectionError):
            await limiter.acquire()

    async def test_is_limited_handles_redis_error_gracefully(self) -> None:
        """is_limited が Redis エラー時に適切な例外を発生させること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("Redis connection refused"))
        mock_manager = MagicMock()
        mock_manager.client = mock_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        with pytest.raises(ConnectionError):
            await limiter.is_limited()


class TestAcquireAtBoundary:
    """acquire メソッドの境界値テスト。"""

    async def test_acquire_succeeds_at_exact_second_limit(self) -> None:
        """秒間リクエスト数がちょうど上限の場合は成功すること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_client = AsyncMock()
        mock_client.incr = AsyncMock(return_value=10)  # ちょうど上限
        mock_client.expire = AsyncMock(return_value=True)
        mock_manager = MagicMock()
        mock_manager.client = mock_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        # 上限ちょうどは成功すべき
        await limiter.acquire()

    async def test_acquire_fails_one_over_second_limit(self) -> None:
        """秒間リクエスト数が上限+1の場合は失敗すること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_client = AsyncMock()
        mock_client.incr = AsyncMock(return_value=11)  # 上限 + 1
        mock_client.expire = AsyncMock(return_value=True)
        mock_manager = MagicMock()
        mock_manager.client = mock_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        with pytest.raises(RateLimitError):
            await limiter.acquire()

    async def test_acquire_succeeds_at_exact_minute_limit(self) -> None:
        """分間リクエスト数がちょうど上限の場合は成功すること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_client = AsyncMock()

        async def mock_incr(key):
            if "sec" in key:
                return 1
            return 300  # 分間ちょうど上限

        mock_client.incr = mock_incr
        mock_client.expire = AsyncMock(return_value=True)
        mock_manager = MagicMock()
        mock_manager.client = mock_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        await limiter.acquire()

    async def test_acquire_fails_one_over_minute_limit(self) -> None:
        """分間リクエスト数が上限+1の場合は失敗すること。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_client = AsyncMock()

        async def mock_incr(key):
            if "sec" in key:
                return 1
            return 301  # 分間上限 + 1

        mock_client.incr = mock_incr
        mock_client.expire = AsyncMock(return_value=True)
        mock_manager = MagicMock()
        mock_manager.client = mock_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        with pytest.raises(RateLimitError):
            await limiter.acquire()


class TestIsLimitedAtBoundary:
    """is_limited メソッドの境界値テスト。"""

    async def test_is_limited_returns_false_at_exact_limit(self) -> None:
        """カウンターがちょうど上限の場合は True を返すこと（上限到達は制限状態）。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_client = AsyncMock()

        async def mock_get(key):
            if "sec" in key:
                return "10"  # ちょうど上限
            return "1"

        mock_client.get = mock_get
        mock_manager = MagicMock()
        mock_manager.client = mock_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        result = await limiter.is_limited()
        # is_limited は「次の acquire が失敗するか」を判定するので、
        # 上限に達している場合は True
        assert result is True

    async def test_is_limited_returns_false_one_below_limit(self) -> None:
        """カウンターが上限-1の場合は False を返すこと。"""
        from src.frameworks.redis.rate_limiter import RedisRateLimiter

        mock_client = AsyncMock()

        async def mock_get(key):
            if "sec" in key:
                return "9"  # 上限 - 1
            return "1"

        mock_client.get = mock_get
        mock_manager = MagicMock()
        mock_manager.client = mock_client
        limiter = RedisRateLimiter(
            connection_manager=mock_manager,
            exchange_id="coincheck",
            max_requests_per_second=10,
            max_requests_per_minute=300,
        )
        result = await limiter.is_limited()
        assert result is False
