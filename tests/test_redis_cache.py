"""
Redis キャッシュ管理のテスト。

タスク 5.3: Redis キャッシュ管理（src/frameworks/redis/cache.py）を実装する。
最新ティックデータ（TTL: 60秒）、板情報スナップショット（TTL: 30秒）の読み書き機能を提供する。
(要件: 1)

Redis をモックして、実際の Redis サーバーなしでテストを行う。
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import msgpack
import pytest

from src.domain.entities.market_data import (
    CurrencyPair,
    OrderBook,
    OrderBookEntry,
    Tick,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestCacheModuleExists:
    """cache.py モジュールの存在確認テスト。"""

    def test_module_file_exists(self) -> None:
        """src/frameworks/redis/cache.py ファイルが存在すること。"""
        module_path = PROJECT_ROOT / "src" / "frameworks" / "redis" / "cache.py"
        assert module_path.is_file(), "src/frameworks/redis/cache.py が存在しません"

    def test_module_is_importable(self) -> None:
        """cache モジュールがインポート可能であること。"""
        from src.frameworks.redis import cache  # noqa: F401

        assert cache is not None


class TestRedisCacheManagerClass:
    """RedisCacheManager クラスの定義テスト。"""

    def test_class_exists(self) -> None:
        """RedisCacheManager クラスが定義されていること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        assert RedisCacheManager is not None

    def test_constructor_accepts_connection_manager(self) -> None:
        """コンストラクタが RedisConnectionManager を受け取ること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        assert cache_manager._connection_manager is mock_manager

    def test_has_save_tick_method(self) -> None:
        """save_tick メソッドが定義されていること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        assert hasattr(RedisCacheManager, "save_tick")
        assert callable(getattr(RedisCacheManager, "save_tick"))

    def test_has_get_latest_tick_method(self) -> None:
        """get_latest_tick メソッドが定義されていること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        assert hasattr(RedisCacheManager, "get_latest_tick")
        assert callable(getattr(RedisCacheManager, "get_latest_tick"))

    def test_has_save_orderbook_method(self) -> None:
        """save_orderbook メソッドが定義されていること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        assert hasattr(RedisCacheManager, "save_orderbook")
        assert callable(getattr(RedisCacheManager, "save_orderbook"))

    def test_has_get_orderbook_method(self) -> None:
        """get_orderbook メソッドが定義されていること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        assert hasattr(RedisCacheManager, "get_orderbook")
        assert callable(getattr(RedisCacheManager, "get_orderbook"))


class TestTickCacheKeyFormat:
    """ティックデータのキャッシュキー形式テスト。"""

    def test_tick_key_format(self) -> None:
        """ティックキーが tick:{base}:{quote}:{exchange_id} 形式であること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        key = cache_manager._tick_key(pair)
        assert key == "tick:BTC:JPY:coincheck"

    def test_tick_key_for_eth_usdt(self) -> None:
        """ETH/USDT ペアのティックキーが正しいこと。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        pair = CurrencyPair(base="ETH", quote="USDT", exchange_id="binance")
        key = cache_manager._tick_key(pair)
        assert key == "tick:ETH:USDT:binance"


class TestOrderBookCacheKeyFormat:
    """板情報のキャッシュキー形式テスト。"""

    def test_orderbook_key_format(self) -> None:
        """板情報キーが orderbook:{base}:{quote}:{exchange_id} 形式であること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        key = cache_manager._orderbook_key(pair)
        assert key == "orderbook:BTC:JPY:coincheck"

    def test_orderbook_key_for_xrp_jpy(self) -> None:
        """XRP/JPY ペアの板情報キーが正しいこと。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        pair = CurrencyPair(base="XRP", quote="JPY", exchange_id="coincheck")
        key = cache_manager._orderbook_key(pair)
        assert key == "orderbook:XRP:JPY:coincheck"


class TestSaveTick:
    """save_tick メソッドのテスト。"""

    @pytest.fixture
    def mock_redis_client(self):
        """モック Redis クライアントを返す。"""
        client = AsyncMock()
        client.set = AsyncMock(return_value=True)
        return client

    @pytest.fixture
    def cache_manager_with_mock(self, mock_redis_client):
        """モック Redis クライアントを持つ RedisCacheManager を返す。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        return RedisCacheManager(connection_manager=mock_manager)

    @pytest.fixture
    def sample_tick(self):
        """テスト用の Tick を返す。"""
        return Tick(
            currency_pair=CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck"),
            price=Decimal("7500000.50"),
            volume=Decimal("1.5"),
            timestamp=datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc),
            bid=Decimal("7499000"),
            ask=Decimal("7501000"),
            exchange_id="coincheck",
        )

    async def test_save_tick_calls_redis_set(
        self, cache_manager_with_mock, mock_redis_client, sample_tick
    ) -> None:
        """save_tick が Redis の set コマンドを呼び出すこと。"""
        await cache_manager_with_mock.save_tick(sample_tick)
        mock_redis_client.set.assert_called_once()

    async def test_save_tick_uses_correct_key(
        self, cache_manager_with_mock, mock_redis_client, sample_tick
    ) -> None:
        """save_tick が正しいキーで Redis set を呼び出すこと。"""
        await cache_manager_with_mock.save_tick(sample_tick)
        args, kwargs = mock_redis_client.set.call_args
        assert args[0] == "tick:BTC:JPY:coincheck"

    async def test_save_tick_with_ttl_60_seconds(
        self, cache_manager_with_mock, mock_redis_client, sample_tick
    ) -> None:
        """save_tick が TTL 60秒で保存すること。"""
        await cache_manager_with_mock.save_tick(sample_tick)
        _, kwargs = mock_redis_client.set.call_args
        assert kwargs.get("ex") == 60

    async def test_save_tick_serializes_with_msgpack(
        self, cache_manager_with_mock, mock_redis_client, sample_tick
    ) -> None:
        """save_tick が msgpack 形式でシリアライズしたデータを保存すること。"""
        await cache_manager_with_mock.save_tick(sample_tick)
        args, _ = mock_redis_client.set.call_args
        data = args[1]
        assert isinstance(data, bytes)
        deserialized = msgpack.unpackb(data, raw=False)
        assert isinstance(deserialized, dict)

    async def test_save_tick_serializes_decimal_as_string(
        self, cache_manager_with_mock, mock_redis_client, sample_tick
    ) -> None:
        """save_tick が Decimal 値を文字列としてシリアライズすること。"""
        await cache_manager_with_mock.save_tick(sample_tick)
        args, _ = mock_redis_client.set.call_args
        deserialized = msgpack.unpackb(args[1], raw=False)
        assert deserialized["price"] == "7500000.50"
        assert deserialized["volume"] == "1.5"
        assert deserialized["bid"] == "7499000"
        assert deserialized["ask"] == "7501000"

    async def test_save_tick_serializes_datetime_as_iso(
        self, cache_manager_with_mock, mock_redis_client, sample_tick
    ) -> None:
        """save_tick が datetime を ISO 形式文字列としてシリアライズすること。"""
        await cache_manager_with_mock.save_tick(sample_tick)
        args, _ = mock_redis_client.set.call_args
        deserialized = msgpack.unpackb(args[1], raw=False)
        expected = datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc).isoformat()
        assert deserialized["timestamp"] == expected

    async def test_save_tick_serializes_currency_pair(
        self, cache_manager_with_mock, mock_redis_client, sample_tick
    ) -> None:
        """save_tick が CurrencyPair 情報をシリアライズすること。"""
        await cache_manager_with_mock.save_tick(sample_tick)
        args, _ = mock_redis_client.set.call_args
        deserialized = msgpack.unpackb(args[1], raw=False)
        assert deserialized["currency_pair"]["base"] == "BTC"
        assert deserialized["currency_pair"]["quote"] == "JPY"
        assert deserialized["currency_pair"]["exchange_id"] == "coincheck"

    async def test_save_tick_raises_when_client_not_connected(
        self, sample_tick
    ) -> None:
        """Redis クライアントが未接続の場合に例外が発生すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        mock_manager.client = None
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        with pytest.raises(ConnectionError):
            await cache_manager.save_tick(sample_tick)


class TestGetLatestTick:
    """get_latest_tick メソッドのテスト。"""

    @pytest.fixture
    def sample_pair(self):
        """テスト用の CurrencyPair を返す。"""
        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    @pytest.fixture
    def sample_tick_data(self):
        """テスト用のシリアライズ済みティックデータを返す。"""
        data = {
            "currency_pair": {
                "base": "BTC",
                "quote": "JPY",
                "exchange_id": "coincheck",
            },
            "price": "7500000.50",
            "volume": "1.5",
            "timestamp": "2026-02-09T12:00:00+00:00",
            "bid": "7499000",
            "ask": "7501000",
            "exchange_id": "coincheck",
        }
        return msgpack.packb(data, use_bin_type=True)

    async def test_get_latest_tick_returns_tick_when_found(
        self, sample_pair, sample_tick_data
    ) -> None:
        """キャッシュにデータがある場合に Tick を返すこと。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_tick_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        tick = await cache_manager.get_latest_tick(sample_pair)

        assert tick is not None
        assert isinstance(tick, Tick)

    async def test_get_latest_tick_returns_none_when_not_found(
        self, sample_pair
    ) -> None:
        """キャッシュにデータがない場合に None を返すこと。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=None)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        tick = await cache_manager.get_latest_tick(sample_pair)

        assert tick is None

    async def test_get_latest_tick_uses_correct_key(
        self, sample_pair, sample_tick_data
    ) -> None:
        """get_latest_tick が正しいキーで Redis get を呼び出すこと。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_tick_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        await cache_manager.get_latest_tick(sample_pair)

        mock_client.get.assert_called_once_with("tick:BTC:JPY:coincheck")

    async def test_get_latest_tick_deserializes_price_as_decimal(
        self, sample_pair, sample_tick_data
    ) -> None:
        """get_latest_tick が価格を Decimal に復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_tick_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        tick = await cache_manager.get_latest_tick(sample_pair)

        assert tick is not None
        assert isinstance(tick.price, Decimal)
        assert tick.price == Decimal("7500000.50")

    async def test_get_latest_tick_deserializes_volume_as_decimal(
        self, sample_pair, sample_tick_data
    ) -> None:
        """get_latest_tick が出来高を Decimal に復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_tick_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        tick = await cache_manager.get_latest_tick(sample_pair)

        assert tick is not None
        assert isinstance(tick.volume, Decimal)
        assert tick.volume == Decimal("1.5")

    async def test_get_latest_tick_deserializes_bid_ask_as_decimal(
        self, sample_pair, sample_tick_data
    ) -> None:
        """get_latest_tick が bid/ask を Decimal に復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_tick_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        tick = await cache_manager.get_latest_tick(sample_pair)

        assert tick is not None
        assert isinstance(tick.bid, Decimal)
        assert tick.bid == Decimal("7499000")
        assert isinstance(tick.ask, Decimal)
        assert tick.ask == Decimal("7501000")

    async def test_get_latest_tick_deserializes_timestamp_as_datetime(
        self, sample_pair, sample_tick_data
    ) -> None:
        """get_latest_tick が timestamp を datetime に復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_tick_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        tick = await cache_manager.get_latest_tick(sample_pair)

        assert tick is not None
        assert isinstance(tick.timestamp, datetime)
        assert tick.timestamp == datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc)

    async def test_get_latest_tick_deserializes_currency_pair(
        self, sample_pair, sample_tick_data
    ) -> None:
        """get_latest_tick が CurrencyPair を正しく復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_tick_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        tick = await cache_manager.get_latest_tick(sample_pair)

        assert tick is not None
        assert isinstance(tick.currency_pair, CurrencyPair)
        assert tick.currency_pair.base == "BTC"
        assert tick.currency_pair.quote == "JPY"
        assert tick.currency_pair.exchange_id == "coincheck"

    async def test_get_latest_tick_raises_when_client_not_connected(
        self, sample_pair
    ) -> None:
        """Redis クライアントが未接続の場合に例外が発生すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        mock_manager.client = None
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        with pytest.raises(ConnectionError):
            await cache_manager.get_latest_tick(sample_pair)


class TestSaveOrderBook:
    """save_orderbook メソッドのテスト。"""

    @pytest.fixture
    def mock_redis_client(self):
        """モック Redis クライアントを返す。"""
        client = AsyncMock()
        client.set = AsyncMock(return_value=True)
        return client

    @pytest.fixture
    def cache_manager_with_mock(self, mock_redis_client):
        """モック Redis クライアントを持つ RedisCacheManager を返す。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        return RedisCacheManager(connection_manager=mock_manager)

    @pytest.fixture
    def sample_orderbook(self):
        """テスト用の OrderBook を返す。"""
        return OrderBook(
            currency_pair=CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck"),
            bids=[
                OrderBookEntry(price=Decimal("7499000"), amount=Decimal("0.5")),
                OrderBookEntry(price=Decimal("7498000"), amount=Decimal("1.0")),
            ],
            asks=[
                OrderBookEntry(price=Decimal("7501000"), amount=Decimal("0.3")),
                OrderBookEntry(price=Decimal("7502000"), amount=Decimal("0.8")),
            ],
            timestamp=datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc),
            exchange_id="coincheck",
        )

    async def test_save_orderbook_calls_redis_set(
        self, cache_manager_with_mock, mock_redis_client, sample_orderbook
    ) -> None:
        """save_orderbook が Redis の set コマンドを呼び出すこと。"""
        await cache_manager_with_mock.save_orderbook(sample_orderbook)
        mock_redis_client.set.assert_called_once()

    async def test_save_orderbook_uses_correct_key(
        self, cache_manager_with_mock, mock_redis_client, sample_orderbook
    ) -> None:
        """save_orderbook が正しいキーで Redis set を呼び出すこと。"""
        await cache_manager_with_mock.save_orderbook(sample_orderbook)
        args, kwargs = mock_redis_client.set.call_args
        assert args[0] == "orderbook:BTC:JPY:coincheck"

    async def test_save_orderbook_with_ttl_30_seconds(
        self, cache_manager_with_mock, mock_redis_client, sample_orderbook
    ) -> None:
        """save_orderbook が TTL 30秒で保存すること。"""
        await cache_manager_with_mock.save_orderbook(sample_orderbook)
        _, kwargs = mock_redis_client.set.call_args
        assert kwargs.get("ex") == 30

    async def test_save_orderbook_serializes_with_msgpack(
        self, cache_manager_with_mock, mock_redis_client, sample_orderbook
    ) -> None:
        """save_orderbook が msgpack 形式でシリアライズしたデータを保存すること。"""
        await cache_manager_with_mock.save_orderbook(sample_orderbook)
        args, _ = mock_redis_client.set.call_args
        data = args[1]
        assert isinstance(data, bytes)
        deserialized = msgpack.unpackb(data, raw=False)
        assert isinstance(deserialized, dict)

    async def test_save_orderbook_serializes_bids(
        self, cache_manager_with_mock, mock_redis_client, sample_orderbook
    ) -> None:
        """save_orderbook が bids を正しくシリアライズすること。"""
        await cache_manager_with_mock.save_orderbook(sample_orderbook)
        args, _ = mock_redis_client.set.call_args
        deserialized = msgpack.unpackb(args[1], raw=False)
        assert len(deserialized["bids"]) == 2
        assert deserialized["bids"][0]["price"] == "7499000"
        assert deserialized["bids"][0]["amount"] == "0.5"
        assert deserialized["bids"][1]["price"] == "7498000"
        assert deserialized["bids"][1]["amount"] == "1.0"

    async def test_save_orderbook_serializes_asks(
        self, cache_manager_with_mock, mock_redis_client, sample_orderbook
    ) -> None:
        """save_orderbook が asks を正しくシリアライズすること。"""
        await cache_manager_with_mock.save_orderbook(sample_orderbook)
        args, _ = mock_redis_client.set.call_args
        deserialized = msgpack.unpackb(args[1], raw=False)
        assert len(deserialized["asks"]) == 2
        assert deserialized["asks"][0]["price"] == "7501000"
        assert deserialized["asks"][0]["amount"] == "0.3"
        assert deserialized["asks"][1]["price"] == "7502000"
        assert deserialized["asks"][1]["amount"] == "0.8"

    async def test_save_orderbook_raises_when_client_not_connected(
        self, sample_orderbook
    ) -> None:
        """Redis クライアントが未接続の場合に例外が発生すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        mock_manager.client = None
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        with pytest.raises(ConnectionError):
            await cache_manager.save_orderbook(sample_orderbook)


class TestGetOrderBook:
    """get_orderbook メソッドのテスト。"""

    @pytest.fixture
    def sample_pair(self):
        """テスト用の CurrencyPair を返す。"""
        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    @pytest.fixture
    def sample_orderbook_data(self):
        """テスト用のシリアライズ済み板情報データを返す。"""
        data = {
            "currency_pair": {
                "base": "BTC",
                "quote": "JPY",
                "exchange_id": "coincheck",
            },
            "bids": [
                {"price": "7499000", "amount": "0.5"},
                {"price": "7498000", "amount": "1.0"},
            ],
            "asks": [
                {"price": "7501000", "amount": "0.3"},
                {"price": "7502000", "amount": "0.8"},
            ],
            "timestamp": "2026-02-09T12:00:00+00:00",
            "exchange_id": "coincheck",
        }
        return msgpack.packb(data, use_bin_type=True)

    async def test_get_orderbook_returns_orderbook_when_found(
        self, sample_pair, sample_orderbook_data
    ) -> None:
        """キャッシュにデータがある場合に OrderBook を返すこと。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_orderbook_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        orderbook = await cache_manager.get_orderbook(sample_pair)

        assert orderbook is not None
        assert isinstance(orderbook, OrderBook)

    async def test_get_orderbook_returns_none_when_not_found(
        self, sample_pair
    ) -> None:
        """キャッシュにデータがない場合に None を返すこと。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=None)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        orderbook = await cache_manager.get_orderbook(sample_pair)

        assert orderbook is None

    async def test_get_orderbook_uses_correct_key(
        self, sample_pair, sample_orderbook_data
    ) -> None:
        """get_orderbook が正しいキーで Redis get を呼び出すこと。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_orderbook_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        await cache_manager.get_orderbook(sample_pair)

        mock_client.get.assert_called_once_with("orderbook:BTC:JPY:coincheck")

    async def test_get_orderbook_deserializes_bids(
        self, sample_pair, sample_orderbook_data
    ) -> None:
        """get_orderbook が bids を OrderBookEntry リストに復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_orderbook_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        orderbook = await cache_manager.get_orderbook(sample_pair)

        assert orderbook is not None
        assert len(orderbook.bids) == 2
        assert isinstance(orderbook.bids[0], OrderBookEntry)
        assert orderbook.bids[0].price == Decimal("7499000")
        assert orderbook.bids[0].amount == Decimal("0.5")
        assert orderbook.bids[1].price == Decimal("7498000")
        assert orderbook.bids[1].amount == Decimal("1.0")

    async def test_get_orderbook_deserializes_asks(
        self, sample_pair, sample_orderbook_data
    ) -> None:
        """get_orderbook が asks を OrderBookEntry リストに復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_orderbook_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        orderbook = await cache_manager.get_orderbook(sample_pair)

        assert orderbook is not None
        assert len(orderbook.asks) == 2
        assert isinstance(orderbook.asks[0], OrderBookEntry)
        assert orderbook.asks[0].price == Decimal("7501000")
        assert orderbook.asks[0].amount == Decimal("0.3")

    async def test_get_orderbook_deserializes_timestamp(
        self, sample_pair, sample_orderbook_data
    ) -> None:
        """get_orderbook が timestamp を datetime に復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_orderbook_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        orderbook = await cache_manager.get_orderbook(sample_pair)

        assert orderbook is not None
        assert isinstance(orderbook.timestamp, datetime)
        assert orderbook.timestamp == datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc)

    async def test_get_orderbook_deserializes_currency_pair(
        self, sample_pair, sample_orderbook_data
    ) -> None:
        """get_orderbook が CurrencyPair を正しく復元すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=sample_orderbook_data)
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        orderbook = await cache_manager.get_orderbook(sample_pair)

        assert orderbook is not None
        assert isinstance(orderbook.currency_pair, CurrencyPair)
        assert orderbook.currency_pair.base == "BTC"
        assert orderbook.currency_pair.quote == "JPY"
        assert orderbook.currency_pair.exchange_id == "coincheck"

    async def test_get_orderbook_raises_when_client_not_connected(
        self, sample_pair
    ) -> None:
        """Redis クライアントが未接続の場合に例外が発生すること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        mock_manager = MagicMock()
        mock_manager.client = None
        cache_manager = RedisCacheManager(connection_manager=mock_manager)
        with pytest.raises(ConnectionError):
            await cache_manager.get_orderbook(sample_pair)


class TestRoundTrip:
    """save -> get の往復テスト。"""

    async def test_tick_save_and_get_roundtrip(self) -> None:
        """save_tick で保存したデータを get_latest_tick で正しく復元できること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        stored_data = {}

        async def mock_set(key, value, **kwargs):
            stored_data[key] = value
            return True

        async def mock_get(key):
            return stored_data.get(key)

        mock_client = AsyncMock()
        mock_client.set = mock_set
        mock_client.get = mock_get
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)

        original_tick = Tick(
            currency_pair=CurrencyPair(base="ETH", quote="JPY", exchange_id="coincheck"),
            price=Decimal("450000.123"),
            volume=Decimal("10.5"),
            timestamp=datetime(2026, 2, 9, 15, 30, 0, tzinfo=timezone.utc),
            bid=Decimal("449900"),
            ask=Decimal("450100"),
            exchange_id="coincheck",
        )

        await cache_manager.save_tick(original_tick)
        pair = CurrencyPair(base="ETH", quote="JPY", exchange_id="coincheck")
        restored_tick = await cache_manager.get_latest_tick(pair)

        assert restored_tick is not None
        assert restored_tick.price == original_tick.price
        assert restored_tick.volume == original_tick.volume
        assert restored_tick.timestamp == original_tick.timestamp
        assert restored_tick.bid == original_tick.bid
        assert restored_tick.ask == original_tick.ask
        assert restored_tick.exchange_id == original_tick.exchange_id
        assert restored_tick.currency_pair == original_tick.currency_pair

    async def test_orderbook_save_and_get_roundtrip(self) -> None:
        """save_orderbook で保存したデータを get_orderbook で正しく復元できること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        stored_data = {}

        async def mock_set(key, value, **kwargs):
            stored_data[key] = value
            return True

        async def mock_get(key):
            return stored_data.get(key)

        mock_client = AsyncMock()
        mock_client.set = mock_set
        mock_client.get = mock_get
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)

        original_orderbook = OrderBook(
            currency_pair=CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck"),
            bids=[
                OrderBookEntry(price=Decimal("7499000.50"), amount=Decimal("0.12345")),
                OrderBookEntry(price=Decimal("7498000"), amount=Decimal("2.0")),
            ],
            asks=[
                OrderBookEntry(price=Decimal("7501000"), amount=Decimal("0.5")),
            ],
            timestamp=datetime(2026, 2, 9, 15, 30, 0, tzinfo=timezone.utc),
            exchange_id="coincheck",
        )

        await cache_manager.save_orderbook(original_orderbook)
        pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        restored = await cache_manager.get_orderbook(pair)

        assert restored is not None
        assert restored.currency_pair == original_orderbook.currency_pair
        assert restored.timestamp == original_orderbook.timestamp
        assert restored.exchange_id == original_orderbook.exchange_id
        assert len(restored.bids) == 2
        assert restored.bids[0].price == Decimal("7499000.50")
        assert restored.bids[0].amount == Decimal("0.12345")
        assert len(restored.asks) == 1
        assert restored.asks[0].price == Decimal("7501000")

    async def test_orderbook_empty_bids_asks_roundtrip(self) -> None:
        """空の bids/asks を持つ OrderBook を正しく往復できること。"""
        from src.frameworks.redis.cache import RedisCacheManager

        stored_data = {}

        async def mock_set(key, value, **kwargs):
            stored_data[key] = value
            return True

        async def mock_get(key):
            return stored_data.get(key)

        mock_client = AsyncMock()
        mock_client.set = mock_set
        mock_client.get = mock_get
        mock_manager = MagicMock()
        mock_manager.client = mock_client

        cache_manager = RedisCacheManager(connection_manager=mock_manager)

        original_orderbook = OrderBook(
            currency_pair=CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck"),
            bids=[],
            asks=[],
            timestamp=datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc),
            exchange_id="coincheck",
        )

        await cache_manager.save_orderbook(original_orderbook)
        pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        restored = await cache_manager.get_orderbook(pair)

        assert restored is not None
        assert len(restored.bids) == 0
        assert len(restored.asks) == 0
