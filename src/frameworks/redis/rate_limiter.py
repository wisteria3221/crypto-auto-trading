"""
Redis ベースの非同期レートリミッター。

RateLimiter インターフェースを実装し、取引所ごとの秒間・分間リクエスト数を
TTL 付きカウンターで制御する。

Redis キー形式:
  - 秒間: ratelimit:{exchange_id}:sec:{timestamp}    (TTL: 2秒)
  - 分間: ratelimit:{exchange_id}:min:{timestamp_minute}  (TTL: 62秒)

INCR + EXPIRE を用いたアトミックなカウンター操作で、
レートリミットの正確な制御を実現する。
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from src.domain.exceptions.domain_exceptions import RateLimitError
from src.use_cases.interfaces.rate_limiter import RateLimiter

if TYPE_CHECKING:
    from src.frameworks.redis.connection import RedisConnectionManager

logger = logging.getLogger(__name__)


class RedisRateLimiter(RateLimiter):
    """
    Redis ベースの非同期レートリミッター。

    取引所ごとに秒間・分間のリクエスト数を Redis の INCR カウンターで管理し、
    設定された上限を超えるリクエストを拒否する。

    Args:
        connection_manager: RedisConnectionManager インスタンス。
        exchange_id: 取引所の識別子。
        max_requests_per_second: 秒間の最大リクエスト数。
        max_requests_per_minute: 分間の最大リクエスト数。
    """

    _SECOND_TTL = 2
    _MINUTE_TTL = 62

    def __init__(
        self,
        connection_manager: RedisConnectionManager,
        exchange_id: str,
        max_requests_per_second: int,
        max_requests_per_minute: int,
    ) -> None:
        self._connection_manager = connection_manager
        self._exchange_id = exchange_id
        self._max_requests_per_second = max_requests_per_second
        self._max_requests_per_minute = max_requests_per_minute

    def _second_key(self, timestamp: int) -> str:
        """秒間レートリミット用の Redis キーを生成する。"""
        return f"ratelimit:{self._exchange_id}:sec:{timestamp}"

    def _minute_key(self, timestamp_minute: int) -> str:
        """分間レートリミット用の Redis キーを生成する。"""
        return f"ratelimit:{self._exchange_id}:min:{timestamp_minute}"

    def _get_client(self):
        """Redis クライアントを取得する。未接続の場合は ConnectionError を発生させる。"""
        client = self._connection_manager.client
        if client is None:
            raise ConnectionError(
                "Redis クライアントが未接続です。先に connect() を呼び出してください。"
            )
        return client

    async def acquire(self) -> None:
        """
        レートリミットカウンターをインクリメントし、上限チェックを行う。

        秒間・分間の各カウンターを Redis INCR で増加させ、
        設定された上限を超えた場合は RateLimitError を発生させる。
        新規キー作成時（INCR 戻り値が 1）には TTL を設定する。

        Raises:
            ConnectionError: Redis クライアントが未接続の場合、または Redis 操作に失敗した場合。
            RateLimitError: レートリミットを超過した場合。
        """
        client = self._get_client()

        now = int(time.time())
        sec_key = self._second_key(now)
        min_key = self._minute_key((now // 60) * 60)

        try:
            # 秒間カウンターをインクリメント
            sec_count = await client.incr(sec_key)
            if sec_count == 1:
                await client.expire(sec_key, self._SECOND_TTL)

            # 秒間制限チェック
            if sec_count > self._max_requests_per_second:
                logger.warning(
                    "秒間レートリミット超過: exchange=%s, count=%d, limit=%d",
                    self._exchange_id,
                    sec_count,
                    self._max_requests_per_second,
                )
                raise RateLimitError(
                    f"秒間レートリミット超過: {self._exchange_id} "
                    f"({sec_count}/{self._max_requests_per_second})"
                )

            # 分間カウンターをインクリメント
            min_count = await client.incr(min_key)
            if min_count == 1:
                await client.expire(min_key, self._MINUTE_TTL)

            # 分間制限チェック
            if min_count > self._max_requests_per_minute:
                logger.warning(
                    "分間レートリミット超過: exchange=%s, count=%d, limit=%d",
                    self._exchange_id,
                    min_count,
                    self._max_requests_per_minute,
                )
                raise RateLimitError(
                    f"分間レートリミット超過: {self._exchange_id} "
                    f"({min_count}/{self._max_requests_per_minute})"
                )

        except RateLimitError:
            raise
        except Exception as exc:
            logger.exception(
                "Redis レートリミッター操作に失敗しました: exchange=%s",
                self._exchange_id,
            )
            raise ConnectionError(
                f"Redis レートリミッター操作に失敗しました: {exc}"
            ) from exc

    async def is_limited(self) -> bool:
        """
        現在のリクエスト数が制限を超えているかどうかを確認する。

        カウンターをインクリメントせずに現在値を参照し、
        次の acquire() が失敗するかどうかを予測する。

        Returns:
            True: レートリミットに到達している場合。
            False: まだ余裕がある場合。

        Raises:
            ConnectionError: Redis クライアントが未接続の場合、または Redis 操作に失敗した場合。
        """
        client = self._get_client()

        now = int(time.time())
        sec_key = self._second_key(now)
        min_key = self._minute_key((now // 60) * 60)

        try:
            sec_count_raw = await client.get(sec_key)
            sec_count = int(sec_count_raw) if sec_count_raw is not None else 0

            min_count_raw = await client.get(min_key)
            min_count = int(min_count_raw) if min_count_raw is not None else 0

            if sec_count >= self._max_requests_per_second:
                return True
            if min_count >= self._max_requests_per_minute:
                return True

            return False

        except Exception as exc:
            logger.exception(
                "Redis レートリミッター確認に失敗しました: exchange=%s",
                self._exchange_id,
            )
            raise ConnectionError(
                f"Redis レートリミッター確認に失敗しました: {exc}"
            ) from exc
