"""
Redis キャッシュ管理モジュール。

最新ティックデータ（TTL: 60秒）、板情報スナップショット（TTL: 30秒）の
読み書き機能を提供する。msgpack によるシリアライズを使用。
"""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Optional

import msgpack

from src.domain.entities.market_data import (
    CurrencyPair,
    OrderBook,
    OrderBookEntry,
    Tick,
)

if TYPE_CHECKING:
    from src.frameworks.redis.connection import RedisConnectionManager

logger = logging.getLogger(__name__)

# キャッシュ TTL 定数（秒）
TICK_TTL_SECONDS = 60
ORDERBOOK_TTL_SECONDS = 30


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


class RedisCacheManager:
    """
    Redis を用いたキャッシュ管理クラス。

    最新ティックデータと板情報スナップショットのキャッシュ読み書きを提供する。
    シリアライズには msgpack を使用し、Decimal は文字列、datetime は ISO 形式で保存する。

    Args:
        connection_manager: Redis 接続管理インスタンス。
    """

    def __init__(self, connection_manager: RedisConnectionManager) -> None:
        self._connection_manager = connection_manager

    def _get_client(self):
        """Redis クライアントを取得する。未接続の場合は ConnectionError を送出する。"""
        client = self._connection_manager.client
        if client is None:
            raise ConnectionError(
                "Redis クライアントが未接続です。先に connect() を呼び出してください。"
            )
        return client

    @staticmethod
    def _tick_key(pair: CurrencyPair) -> str:
        """ティックデータのキャッシュキーを生成する。

        Args:
            pair: 通貨ペア。

        Returns:
            ``tick:{base}:{quote}:{exchange_id}`` 形式のキー。
        """
        return f"tick:{pair.base}:{pair.quote}:{pair.exchange_id}"

    @staticmethod
    def _orderbook_key(pair: CurrencyPair) -> str:
        """板情報のキャッシュキーを生成する。

        Args:
            pair: 通貨ペア。

        Returns:
            ``orderbook:{base}:{quote}:{exchange_id}`` 形式のキー。
        """
        return f"orderbook:{pair.base}:{pair.quote}:{pair.exchange_id}"

    def _serialize_tick(self, tick: Tick) -> bytes:
        """Tick をシリアライズする。

        Args:
            tick: シリアライズ対象の Tick。

        Returns:
            msgpack 形式のバイト列。
        """
        data = {
            "currency_pair": {
                "base": tick.currency_pair.base,
                "quote": tick.currency_pair.quote,
                "exchange_id": tick.currency_pair.exchange_id,
            },
            "price": str(tick.price),
            "volume": str(tick.volume),
            "timestamp": tick.timestamp.isoformat(),
            "bid": str(tick.bid),
            "ask": str(tick.ask),
            "exchange_id": tick.exchange_id,
        }
        return msgpack.packb(data, use_bin_type=True)

    def _deserialize_tick(self, data: bytes) -> Tick:
        """バイト列から Tick をデシリアライズする。

        Args:
            data: msgpack 形式のバイト列。

        Returns:
            復元された Tick インスタンス。
        """
        unpacked = msgpack.unpackb(data, raw=False)
        cp = unpacked["currency_pair"]
        return Tick(
            currency_pair=CurrencyPair(
                base=cp["base"],
                quote=cp["quote"],
                exchange_id=cp["exchange_id"],
            ),
            price=Decimal(unpacked["price"]),
            volume=Decimal(unpacked["volume"]),
            timestamp=datetime.fromisoformat(unpacked["timestamp"]),
            bid=Decimal(unpacked["bid"]),
            ask=Decimal(unpacked["ask"]),
            exchange_id=unpacked["exchange_id"],
        )

    def _serialize_orderbook(self, orderbook: OrderBook) -> bytes:
        """OrderBook をシリアライズする。

        Args:
            orderbook: シリアライズ対象の OrderBook。

        Returns:
            msgpack 形式のバイト列。
        """
        data = {
            "currency_pair": {
                "base": orderbook.currency_pair.base,
                "quote": orderbook.currency_pair.quote,
                "exchange_id": orderbook.currency_pair.exchange_id,
            },
            "bids": [
                {"price": str(entry.price), "amount": str(entry.amount)}
                for entry in orderbook.bids
            ],
            "asks": [
                {"price": str(entry.price), "amount": str(entry.amount)}
                for entry in orderbook.asks
            ],
            "timestamp": orderbook.timestamp.isoformat(),
            "exchange_id": orderbook.exchange_id,
        }
        return msgpack.packb(data, use_bin_type=True)

    def _deserialize_orderbook(self, data: bytes) -> OrderBook:
        """バイト列から OrderBook をデシリアライズする。

        Args:
            data: msgpack 形式のバイト列。

        Returns:
            復元された OrderBook インスタンス。
        """
        unpacked = msgpack.unpackb(data, raw=False)
        cp = unpacked["currency_pair"]
        return OrderBook(
            currency_pair=CurrencyPair(
                base=cp["base"],
                quote=cp["quote"],
                exchange_id=cp["exchange_id"],
            ),
            bids=[
                OrderBookEntry(
                    price=Decimal(entry["price"]),
                    amount=Decimal(entry["amount"]),
                )
                for entry in unpacked["bids"]
            ],
            asks=[
                OrderBookEntry(
                    price=Decimal(entry["price"]),
                    amount=Decimal(entry["amount"]),
                )
                for entry in unpacked["asks"]
            ],
            timestamp=datetime.fromisoformat(unpacked["timestamp"]),
            exchange_id=unpacked["exchange_id"],
        )

    async def save_tick(self, tick: Tick) -> None:
        """ティックデータをキャッシュに保存する。

        TTL は 60 秒。キー形式は ``tick:{base}:{quote}:{exchange_id}``。

        Args:
            tick: 保存対象の Tick。

        Raises:
            ConnectionError: Redis クライアントが未接続の場合。
        """
        client = self._get_client()
        key = self._tick_key(tick.currency_pair)
        serialized = self._serialize_tick(tick)

        logger.debug("ティックキャッシュを保存します: key=%s", key)
        await client.set(key, serialized, ex=TICK_TTL_SECONDS)

    async def get_latest_tick(self, pair: CurrencyPair) -> Optional[Tick]:
        """最新ティックデータをキャッシュから取得する。

        Args:
            pair: 取得対象の通貨ペア。

        Returns:
            キャッシュに存在する場合は Tick、存在しない場合は None。

        Raises:
            ConnectionError: Redis クライアントが未接続の場合。
        """
        client = self._get_client()
        key = self._tick_key(pair)

        logger.debug("ティックキャッシュを取得します: key=%s", key)
        data = await client.get(key)

        if data is None:
            return None

        return self._deserialize_tick(data)

    async def save_orderbook(self, orderbook: OrderBook) -> None:
        """板情報スナップショットをキャッシュに保存する。

        TTL は 30 秒。キー形式は ``orderbook:{base}:{quote}:{exchange_id}``。

        Args:
            orderbook: 保存対象の OrderBook。

        Raises:
            ConnectionError: Redis クライアントが未接続の場合。
        """
        client = self._get_client()
        key = self._orderbook_key(orderbook.currency_pair)
        serialized = self._serialize_orderbook(orderbook)

        logger.debug("板情報キャッシュを保存します: key=%s", key)
        await client.set(key, serialized, ex=ORDERBOOK_TTL_SECONDS)

    async def get_orderbook(self, pair: CurrencyPair) -> Optional[OrderBook]:
        """板情報スナップショットをキャッシュから取得する。

        Args:
            pair: 取得対象の通貨ペア。

        Returns:
            キャッシュに存在する場合は OrderBook、存在しない場合は None。

        Raises:
            ConnectionError: Redis クライアントが未接続の場合。
        """
        client = self._get_client()
        key = self._orderbook_key(pair)

        logger.debug("板情報キャッシュを取得します: key=%s", key)
        data = await client.get(key)

        if data is None:
            return None

        return self._deserialize_orderbook(data)
