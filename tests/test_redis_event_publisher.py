"""
Redis Pub/Sub イベントパブリッシャーのテスト。

タスク 5.2: Redis Pub/Sub イベントパブリッシャー（src/frameworks/redis/event_publisher.py）を実装する。
EventPublisher インターフェースを実装し、msgpack シリアライズによるドメインイベントの発行・購読を行う。
チャネル名は `events:{event_type}` 形式とする。
(要件: 1, 2, 4, 5)

Redis をモックして、実際の Redis サーバーなしでテストを行う。
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import msgpack
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestEventPublisherModuleExists:
    """event_publisher.py モジュールの存在確認テスト。"""

    def test_module_file_exists(self) -> None:
        """src/frameworks/redis/event_publisher.py ファイルが存在すること。"""
        module_path = PROJECT_ROOT / "src" / "frameworks" / "redis" / "event_publisher.py"
        assert module_path.is_file(), "src/frameworks/redis/event_publisher.py が存在しません"

    def test_module_is_importable(self) -> None:
        """event_publisher モジュールがインポート可能であること。"""
        from src.frameworks.redis import event_publisher  # noqa: F401

        assert event_publisher is not None


class TestRedisEventPublisherClass:
    """RedisEventPublisher クラスの定義テスト。"""

    def test_class_exists(self) -> None:
        """RedisEventPublisher クラスが定義されていること。"""
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        assert RedisEventPublisher is not None

    def test_implements_event_publisher_interface(self) -> None:
        """RedisEventPublisher が EventPublisher ABC を実装していること。"""
        from src.frameworks.redis.event_publisher import RedisEventPublisher
        from src.use_cases.interfaces.event_publisher import EventPublisher

        assert issubclass(RedisEventPublisher, EventPublisher)

    def test_constructor_accepts_connection_manager(self) -> None:
        """コンストラクタが RedisConnectionManager を受け取ること。"""
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        assert publisher._connection_manager is mock_manager

    def test_has_publish_method(self) -> None:
        """publish メソッドが定義されていること。"""
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        assert hasattr(RedisEventPublisher, "publish")
        assert callable(getattr(RedisEventPublisher, "publish"))

    def test_has_subscribe_method(self) -> None:
        """subscribe メソッドが定義されていること。"""
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        assert hasattr(RedisEventPublisher, "subscribe")
        assert callable(getattr(RedisEventPublisher, "subscribe"))

    def test_handlers_dict_initialized_empty(self) -> None:
        """初期化時にハンドラー辞書が空であること。"""
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        assert publisher._handlers == {}


class TestChannelNaming:
    """チャネル名生成のテスト。"""

    def test_channel_name_format(self) -> None:
        """チャネル名が events:{event_type} 形式であること。"""
        from src.domain.events.domain_events import MarketDataUpdated
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        channel = publisher._get_channel_name(MarketDataUpdated)
        assert channel == "events:MarketDataUpdated"

    def test_channel_name_for_order_placed(self) -> None:
        """OrderPlaced イベントのチャネル名が正しいこと。"""
        from src.domain.events.domain_events import OrderPlaced
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        channel = publisher._get_channel_name(OrderPlaced)
        assert channel == "events:OrderPlaced"

    def test_channel_name_for_anomaly_detected(self) -> None:
        """AnomalyDetected イベントのチャネル名が正しいこと。"""
        from src.domain.events.domain_events import AnomalyDetected
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        channel = publisher._get_channel_name(AnomalyDetected)
        assert channel == "events:AnomalyDetected"

    def test_channel_name_for_instance(self) -> None:
        """イベントインスタンスからもチャネル名を生成できること。"""
        from src.domain.events.domain_events import TradingHalted
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        channel = publisher._get_channel_name(type(TradingHalted(reason="test")))
        assert channel == "events:TradingHalted"


class TestEventSerialization:
    """イベントのシリアライズ・デシリアライズテスト。"""

    def test_serialize_base_domain_event(self) -> None:
        """基本的な DomainEvent をシリアライズできること。"""
        from src.domain.events.domain_events import DomainEvent
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = DomainEvent(
            event_id="test-id-123",
            occurred_at=datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc),
        )
        serialized = publisher._serialize_event(event)
        assert isinstance(serialized, bytes)

    def test_serialize_contains_event_id(self) -> None:
        """シリアライズ結果に event_id が含まれること。"""
        from src.domain.events.domain_events import DomainEvent
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = DomainEvent(
            event_id="test-id-456",
            occurred_at=datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc),
        )
        serialized = publisher._serialize_event(event)
        deserialized = msgpack.unpackb(serialized, raw=False)
        assert deserialized["event_id"] == "test-id-456"

    def test_serialize_contains_occurred_at_as_iso_string(self) -> None:
        """シリアライズ結果に occurred_at が ISO 形式文字列で含まれること。"""
        from src.domain.events.domain_events import DomainEvent
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        dt = datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc)
        event = DomainEvent(event_id="test-id", occurred_at=dt)
        serialized = publisher._serialize_event(event)
        deserialized = msgpack.unpackb(serialized, raw=False)
        assert deserialized["occurred_at"] == dt.isoformat()

    def test_serialize_contains_event_type(self) -> None:
        """シリアライズ結果にイベント型名が含まれること。"""
        from src.domain.events.domain_events import TradingHalted
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = TradingHalted(reason="flash crash")
        serialized = publisher._serialize_event(event)
        deserialized = msgpack.unpackb(serialized, raw=False)
        assert deserialized["event_type"] == "TradingHalted"

    def test_serialize_trading_halted_includes_reason(self) -> None:
        """TradingHalted のシリアライズ結果に reason フィールドが含まれること。"""
        from src.domain.events.domain_events import TradingHalted
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = TradingHalted(reason="anomaly detected")
        serialized = publisher._serialize_event(event)
        deserialized = msgpack.unpackb(serialized, raw=False)
        assert deserialized["reason"] == "anomaly detected"

    def test_serialize_daily_loss_limit_includes_decimal_fields(self) -> None:
        """DailyLossLimitReached のシリアライズ結果に Decimal フィールドが文字列で含まれること。"""
        from src.domain.events.domain_events import DailyLossLimitReached
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = DailyLossLimitReached(
            daily_pnl=Decimal("-15000.50"),
            limit=Decimal("10000"),
        )
        serialized = publisher._serialize_event(event)
        deserialized = msgpack.unpackb(serialized, raw=False)
        assert deserialized["daily_pnl"] == "-15000.50"
        assert deserialized["limit"] == "10000"

    def test_serialize_config_updated_includes_fields(self) -> None:
        """ConfigUpdated のシリアライズ結果にフィールドが含まれること。"""
        from src.domain.events.domain_events import ConfigUpdated
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = ConfigUpdated(
            field_path="risk.max_daily_loss",
            old_value="10000",
            new_value="15000",
        )
        serialized = publisher._serialize_event(event)
        deserialized = msgpack.unpackb(serialized, raw=False)
        assert deserialized["field_path"] == "risk.max_daily_loss"
        assert deserialized["old_value"] == "10000"
        assert deserialized["new_value"] == "15000"

    def test_deserialize_basic_event(self) -> None:
        """バイト列から DomainEvent をデシリアライズできること。"""
        from src.domain.events.domain_events import DomainEvent
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        dt = datetime(2026, 2, 9, 12, 0, 0, tzinfo=timezone.utc)
        original = DomainEvent(event_id="test-id", occurred_at=dt)
        serialized = publisher._serialize_event(original)
        deserialized = publisher._deserialize_event(serialized)
        assert isinstance(deserialized, dict)
        assert deserialized["event_id"] == "test-id"
        assert deserialized["event_type"] == "DomainEvent"

    def test_serialize_handles_none_fields(self) -> None:
        """None フィールドをシリアライズできること。"""
        from src.domain.events.domain_events import MarketDataUpdated
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = MarketDataUpdated(pair=None, timeframe=None, timestamp=None)
        serialized = publisher._serialize_event(event)
        deserialized = msgpack.unpackb(serialized, raw=False)
        assert deserialized["pair"] is None
        assert deserialized["timeframe"] is None
        assert deserialized["timestamp"] is None

    def test_serialize_uses_msgpack_format(self) -> None:
        """シリアライズ結果が msgpack 形式であること。"""
        from src.domain.events.domain_events import DomainEvent
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = DomainEvent()
        serialized = publisher._serialize_event(event)
        # msgpack でデシリアライズ可能であること
        result = msgpack.unpackb(serialized, raw=False)
        assert isinstance(result, dict)


class TestPublish:
    """publish メソッドのテスト。"""

    @pytest.fixture
    def mock_redis_client(self):
        """モック Redis クライアントを返す。"""
        client = AsyncMock()
        client.publish = AsyncMock(return_value=1)
        return client

    @pytest.fixture
    def publisher_with_mock_client(self, mock_redis_client):
        """モック Redis クライアントを持つ RedisEventPublisher を返す。"""
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        mock_manager.client = mock_redis_client
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        return publisher

    @pytest.mark.asyncio
    async def test_publish_calls_redis_publish(
        self, publisher_with_mock_client, mock_redis_client
    ) -> None:
        """publish が Redis の publish コマンドを呼び出すこと。"""
        from src.domain.events.domain_events import TradingHalted

        event = TradingHalted(reason="test")
        await publisher_with_mock_client.publish(event)
        mock_redis_client.publish.assert_called_once()

    @pytest.mark.asyncio
    async def test_publish_uses_correct_channel(
        self, publisher_with_mock_client, mock_redis_client
    ) -> None:
        """publish が正しいチャネル名で Redis publish を呼び出すこと。"""
        from src.domain.events.domain_events import OrderPlaced

        event = OrderPlaced(order=None)
        await publisher_with_mock_client.publish(event)
        args, kwargs = mock_redis_client.publish.call_args
        assert args[0] == "events:OrderPlaced"

    @pytest.mark.asyncio
    async def test_publish_sends_msgpack_serialized_data(
        self, publisher_with_mock_client, mock_redis_client
    ) -> None:
        """publish が msgpack シリアライズされたデータを送信すること。"""
        from src.domain.events.domain_events import TradingHalted

        event = TradingHalted(reason="test reason")
        await publisher_with_mock_client.publish(event)
        args, kwargs = mock_redis_client.publish.call_args
        data = args[1]
        assert isinstance(data, bytes)
        deserialized = msgpack.unpackb(data, raw=False)
        assert deserialized["event_type"] == "TradingHalted"
        assert deserialized["reason"] == "test reason"

    @pytest.mark.asyncio
    async def test_publish_raises_when_client_not_connected(self) -> None:
        """Redis クライアントが未接続の場合に例外が発生すること。"""
        from src.frameworks.redis.event_publisher import RedisEventPublisher
        from src.domain.events.domain_events import TradingHalted

        mock_manager = MagicMock()
        mock_manager.client = None
        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = TradingHalted(reason="test")
        with pytest.raises(ConnectionError):
            await publisher.publish(event)

    @pytest.mark.asyncio
    async def test_publish_multiple_events(
        self, publisher_with_mock_client, mock_redis_client
    ) -> None:
        """複数のイベントを連続して publish できること。"""
        from src.domain.events.domain_events import OrderPlaced, TradingHalted

        await publisher_with_mock_client.publish(TradingHalted(reason="test1"))
        await publisher_with_mock_client.publish(OrderPlaced(order=None))
        assert mock_redis_client.publish.call_count == 2

    @pytest.mark.asyncio
    async def test_publish_invokes_local_handlers(self) -> None:
        """publish がローカルに登録されたハンドラーも呼び出すこと。"""
        from src.domain.events.domain_events import TradingHalted
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        mock_client = AsyncMock()
        mock_client.publish = AsyncMock(return_value=1)
        mock_manager.client = mock_client

        publisher = RedisEventPublisher(connection_manager=mock_manager)

        handler_called = False
        received_event = None

        async def handler(event_data: dict) -> None:
            nonlocal handler_called, received_event
            handler_called = True
            received_event = event_data

        await publisher.subscribe(TradingHalted, handler)
        event = TradingHalted(reason="local handler test")
        await publisher.publish(event)

        assert handler_called, "ハンドラーが呼び出されるべきです"
        assert received_event is not None
        assert received_event["reason"] == "local handler test"


class TestSubscribe:
    """subscribe メソッドのテスト。"""

    @pytest.mark.asyncio
    async def test_subscribe_registers_handler(self) -> None:
        """subscribe がハンドラーを登録すること。"""
        from src.domain.events.domain_events import MarketDataUpdated
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)

        async def handler(event_data: dict) -> None:
            pass

        await publisher.subscribe(MarketDataUpdated, handler)
        assert "MarketDataUpdated" in publisher._handlers
        assert handler in publisher._handlers["MarketDataUpdated"]

    @pytest.mark.asyncio
    async def test_subscribe_multiple_handlers_for_same_event(self) -> None:
        """同じイベント型に複数のハンドラーを登録できること。"""
        from src.domain.events.domain_events import OrderPlaced
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)

        async def handler1(event_data: dict) -> None:
            pass

        async def handler2(event_data: dict) -> None:
            pass

        await publisher.subscribe(OrderPlaced, handler1)
        await publisher.subscribe(OrderPlaced, handler2)
        assert len(publisher._handlers["OrderPlaced"]) == 2

    @pytest.mark.asyncio
    async def test_subscribe_different_event_types(self) -> None:
        """異なるイベント型にそれぞれハンドラーを登録できること。"""
        from src.domain.events.domain_events import MarketDataUpdated, OrderPlaced
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        publisher = RedisEventPublisher(connection_manager=mock_manager)

        async def handler1(event_data: dict) -> None:
            pass

        async def handler2(event_data: dict) -> None:
            pass

        await publisher.subscribe(MarketDataUpdated, handler1)
        await publisher.subscribe(OrderPlaced, handler2)
        assert "MarketDataUpdated" in publisher._handlers
        assert "OrderPlaced" in publisher._handlers

    @pytest.mark.asyncio
    async def test_subscribe_handler_receives_deserialized_data(self) -> None:
        """ハンドラーがデシリアライズされたイベントデータを受け取ること。"""
        from src.domain.events.domain_events import ConfigUpdated
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        mock_client = AsyncMock()
        mock_client.publish = AsyncMock(return_value=1)
        mock_manager.client = mock_client

        publisher = RedisEventPublisher(connection_manager=mock_manager)
        received_data = {}

        async def handler(event_data: dict) -> None:
            received_data.update(event_data)

        await publisher.subscribe(ConfigUpdated, handler)
        event = ConfigUpdated(field_path="test.path", old_value="old", new_value="new")
        await publisher.publish(event)

        assert received_data["event_type"] == "ConfigUpdated"
        assert received_data["field_path"] == "test.path"
        assert received_data["old_value"] == "old"
        assert received_data["new_value"] == "new"


class TestConnectionLostEvent:
    """ConnectionLost イベントの発行テスト。"""

    @pytest.mark.asyncio
    async def test_publish_connection_lost_event(self) -> None:
        """ConnectionLost イベントを正しく発行できること。"""
        from src.domain.events.domain_events import ConnectionLost
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        mock_client = AsyncMock()
        mock_client.publish = AsyncMock(return_value=1)
        mock_manager.client = mock_client

        publisher = RedisEventPublisher(connection_manager=mock_manager)
        dt = datetime(2026, 2, 9, 15, 30, 0, tzinfo=timezone.utc)
        event = ConnectionLost(exchange_id="coincheck", timestamp=dt)
        await publisher.publish(event)

        args, _ = mock_client.publish.call_args
        assert args[0] == "events:ConnectionLost"
        deserialized = msgpack.unpackb(args[1], raw=False)
        assert deserialized["exchange_id"] == "coincheck"
        assert deserialized["timestamp"] == dt.isoformat()


class TestHealthCheckFailedEvent:
    """HealthCheckFailed イベントの発行テスト。"""

    @pytest.mark.asyncio
    async def test_publish_health_check_failed_event(self) -> None:
        """HealthCheckFailed イベントを正しく発行できること。"""
        from src.domain.events.domain_events import HealthCheckFailed
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        mock_client = AsyncMock()
        mock_client.publish = AsyncMock(return_value=1)
        mock_manager.client = mock_client

        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = HealthCheckFailed(component="database", details="timeout")
        await publisher.publish(event)

        args, _ = mock_client.publish.call_args
        assert args[0] == "events:HealthCheckFailed"
        deserialized = msgpack.unpackb(args[1], raw=False)
        assert deserialized["component"] == "database"
        assert deserialized["details"] == "timeout"


class TestSignalGeneratedEvent:
    """SignalGenerated イベントの発行テスト。"""

    @pytest.mark.asyncio
    async def test_publish_signal_generated_with_none_signal(self) -> None:
        """signal=None の SignalGenerated イベントを発行できること。"""
        from src.domain.events.domain_events import SignalGenerated
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        mock_client = AsyncMock()
        mock_client.publish = AsyncMock(return_value=1)
        mock_manager.client = mock_client

        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = SignalGenerated(signal=None)
        await publisher.publish(event)

        args, _ = mock_client.publish.call_args
        assert args[0] == "events:SignalGenerated"
        deserialized = msgpack.unpackb(args[1], raw=False)
        assert deserialized["signal"] is None


class TestStopLossTriggeredEvent:
    """StopLossTriggered イベントの発行テスト。"""

    @pytest.mark.asyncio
    async def test_publish_stop_loss_triggered(self) -> None:
        """StopLossTriggered イベントを発行できること。"""
        from src.domain.events.domain_events import StopLossTriggered
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        mock_client = AsyncMock()
        mock_client.publish = AsyncMock(return_value=1)
        mock_manager.client = mock_client

        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = StopLossTriggered(position=None, order=None)
        await publisher.publish(event)

        args, _ = mock_client.publish.call_args
        assert args[0] == "events:StopLossTriggered"


class TestDailyLossLimitReachedEvent:
    """DailyLossLimitReached イベントの発行テスト。"""

    @pytest.mark.asyncio
    async def test_publish_daily_loss_limit_reached(self) -> None:
        """DailyLossLimitReached イベントを Decimal フィールド付きで発行できること。"""
        from src.domain.events.domain_events import DailyLossLimitReached
        from src.frameworks.redis.event_publisher import RedisEventPublisher

        mock_manager = MagicMock()
        mock_client = AsyncMock()
        mock_client.publish = AsyncMock(return_value=1)
        mock_manager.client = mock_client

        publisher = RedisEventPublisher(connection_manager=mock_manager)
        event = DailyLossLimitReached(
            daily_pnl=Decimal("-20000"),
            limit=Decimal("15000"),
        )
        await publisher.publish(event)

        args, _ = mock_client.publish.call_args
        assert args[0] == "events:DailyLossLimitReached"
        deserialized = msgpack.unpackb(args[1], raw=False)
        assert deserialized["daily_pnl"] == "-20000"
        assert deserialized["limit"] == "15000"
