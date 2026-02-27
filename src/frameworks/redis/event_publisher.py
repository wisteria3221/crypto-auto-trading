"""
Redis Pub/Sub イベントパブリッシャーモジュール。

EventPublisher インターフェースを実装し、msgpack シリアライズによる
ドメインイベントの発行・購読を行う。
チャネル名は `events:{event_type}` 形式。
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Callable, Type

import msgpack

from src.domain.events.domain_events import DomainEvent
from src.use_cases.interfaces.event_publisher import EventPublisher

if TYPE_CHECKING:
    from src.frameworks.redis.connection import RedisConnectionManager

logger = logging.getLogger(__name__)


def _serialize_value(value: Any) -> Any:
    """値を msgpack でシリアライズ可能な形式に変換する。"""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _serialize_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize_value(item) for item in value]
    return value


class RedisEventPublisher(EventPublisher):
    """
    Redis Pub/Sub を用いたイベントパブリッシャー。

    EventPublisher インターフェースを実装し、ドメインイベントを
    msgpack 形式でシリアライズして Redis Pub/Sub チャネルに発行する。

    チャネル名は ``events:{event_type}`` 形式（例: ``events:MarketDataUpdated``）。

    Args:
        connection_manager: Redis 接続管理インスタンス。
    """

    def __init__(self, connection_manager: RedisConnectionManager) -> None:
        self._connection_manager = connection_manager
        self._handlers: dict[str, list[Callable]] = {}

    @staticmethod
    def _get_channel_name(event_type: Type[DomainEvent]) -> str:
        """イベント型からチャネル名を生成する。

        Args:
            event_type: ドメインイベントのクラス。

        Returns:
            ``events:{クラス名}`` 形式のチャネル名。
        """
        return f"events:{event_type.__name__}"

    def _serialize_event(self, event: DomainEvent) -> bytes:
        """ドメインイベントを msgpack バイト列にシリアライズする。

        dataclasses.asdict でイベントを辞書に変換し、
        datetime は ISO 形式文字列、Decimal は文字列に変換した上で
        msgpack.packb でバイナリに変換する。

        Args:
            event: シリアライズ対象のドメインイベント。

        Returns:
            msgpack 形式のバイト列。
        """
        data = asdict(event)
        # イベント型名を追加
        data["event_type"] = type(event).__name__
        # 各値を msgpack 互換形式に変換
        serializable = {k: _serialize_value(v) for k, v in data.items()}
        return msgpack.packb(serializable, use_bin_type=True)

    def _deserialize_event(self, data: bytes) -> dict[str, Any]:
        """msgpack バイト列をイベントデータ辞書にデシリアライズする。

        Args:
            data: msgpack 形式のバイト列。

        Returns:
            イベントデータを含む辞書。
        """
        return msgpack.unpackb(data, raw=False)

    async def publish(self, event: DomainEvent) -> None:
        """ドメインイベントを Redis Pub/Sub チャネルに発行する。

        イベントを msgpack でシリアライズし、``events:{event_type}`` チャネルに
        publish する。ローカルに登録されたハンドラーも呼び出す。

        Args:
            event: 発行するドメインイベント。

        Raises:
            ConnectionError: Redis クライアントが未接続の場合。
        """
        client = self._connection_manager.client
        if client is None:
            raise ConnectionError(
                "Redis クライアントが未接続です。先に connect() を呼び出してください。"
            )

        channel = self._get_channel_name(type(event))
        serialized = self._serialize_event(event)

        logger.debug("イベントを発行します: channel=%s, event_type=%s", channel, type(event).__name__)
        await client.publish(channel, serialized)

        # ローカルハンドラーの呼び出し
        event_type_name = type(event).__name__
        handlers = self._handlers.get(event_type_name, [])
        if handlers:
            event_data = self._deserialize_event(serialized)
            for handler in handlers:
                try:
                    await handler(event_data)
                except Exception:
                    logger.exception(
                        "イベントハンドラーの実行中にエラーが発生しました: event_type=%s",
                        event_type_name,
                    )

    async def subscribe(
        self, event_type: Type[DomainEvent], handler: Callable
    ) -> None:
        """指定したイベント型にハンドラーコールバックを登録する。

        登録されたハンドラーは、publish 時にデシリアライズされたイベントデータ
        （辞書）を引数として呼び出される。

        Args:
            event_type: 購読対象のドメインイベントクラス。
            handler: イベントデータ辞書を受け取るコールバック関数。
        """
        event_type_name = event_type.__name__
        if event_type_name not in self._handlers:
            self._handlers[event_type_name] = []
        self._handlers[event_type_name].append(handler)
        logger.debug(
            "ハンドラーを登録しました: event_type=%s, handler=%s",
            event_type_name,
            handler.__name__ if hasattr(handler, "__name__") else str(handler),
        )
