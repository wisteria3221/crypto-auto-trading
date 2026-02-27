"""
MarketData Repository の単体テスト。

タスク 7.1: マーケットデータ Repository (pg_market_data_repo.py) を実装する。
save_tick, save_ohlcv, save_orderbook, get_ohlcv, get_latest_tick, get_ticks を
asyncpg で実装し、TimescaleDB ハイパーテーブルへの効率的な書き込みを行う。
(要件: 1)

asyncpg のコネクションプールをモックして、実際のデータベースなしでテストを行う。
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.domain.entities.market_data import (
    CurrencyPair,
    OHLCV,
    OrderBook,
    OrderBookEntry,
    Tick,
)
from src.domain.value_objects.timeframe import Timeframe

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pair() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")


def _make_tick(ts: datetime | None = None) -> Tick:
    return Tick(
        currency_pair=_make_pair(),
        price=Decimal("50000.12345678"),
        volume=Decimal("1.5"),
        timestamp=ts or datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        bid=Decimal("49999.0"),
        ask=Decimal("50001.0"),
        exchange_id="coincheck",
    )


def _make_ohlcv() -> OHLCV:
    return OHLCV(
        currency_pair=_make_pair(),
        timeframe=Timeframe.H1,
        open=Decimal("50000.0"),
        high=Decimal("51000.0"),
        low=Decimal("49500.0"),
        close=Decimal("50500.0"),
        volume=Decimal("100.0"),
        timestamp=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        is_closed=True,
    )


def _make_orderbook() -> OrderBook:
    return OrderBook(
        currency_pair=_make_pair(),
        bids=[
            OrderBookEntry(price=Decimal("49999.0"), amount=Decimal("1.0")),
            OrderBookEntry(price=Decimal("49998.0"), amount=Decimal("2.0")),
        ],
        asks=[
            OrderBookEntry(price=Decimal("50001.0"), amount=Decimal("0.5")),
            OrderBookEntry(price=Decimal("50002.0"), amount=Decimal("1.5")),
        ],
        timestamp=datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
        exchange_id="coincheck",
    )


def _mock_pool() -> MagicMock:
    """asyncpg.Pool のモックを作成する。"""
    pool = MagicMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


# ---------------------------------------------------------------------------
# Module existence / import
# ---------------------------------------------------------------------------

class TestMarketDataRepoModuleExists:
    """pg_market_data_repo.py モジュールの存在確認テスト。"""

    def test_module_file_exists(self) -> None:
        module_path = (
            PROJECT_ROOT
            / "src"
            / "frameworks"
            / "database"
            / "repositories"
            / "pg_market_data_repo.py"
        )
        assert module_path.is_file(), "pg_market_data_repo.py が存在しません"

    def test_module_is_importable(self) -> None:
        from src.frameworks.database.repositories import pg_market_data_repo  # noqa: F401

        assert pg_market_data_repo is not None


class TestPgMarketDataRepoClass:
    """PgMarketDataRepository クラスの定義テスト。"""

    def test_class_exists(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        assert PgMarketDataRepository is not None

    def test_implements_market_data_repository(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )
        from src.use_cases.interfaces.repositories import MarketDataRepository

        assert issubclass(PgMarketDataRepository, MarketDataRepository)

    def test_constructor_accepts_pool(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool = MagicMock()
        repo = PgMarketDataRepository(pool)
        assert repo is not None


# ---------------------------------------------------------------------------
# save_tick
# ---------------------------------------------------------------------------

class TestSaveTick:
    """save_tick メソッドのテスト。"""

    async def test_save_tick_executes_insert(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        repo = PgMarketDataRepository(pool)
        tick = _make_tick()

        await repo.save_tick(tick)

        conn.execute.assert_called_once()
        call_args = conn.execute.call_args
        sql = call_args[0][0]
        assert "INSERT INTO ticks" in sql

    async def test_save_tick_passes_correct_values(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        repo = PgMarketDataRepository(pool)
        tick = _make_tick()

        await repo.save_tick(tick)

        call_args = conn.execute.call_args
        args = call_args[0]
        # SQL + 8 positional parameters (timestamp, exchange_id, base, quote, price, volume, bid, ask)
        assert len(args) == 9


# ---------------------------------------------------------------------------
# save_ohlcv
# ---------------------------------------------------------------------------

class TestSaveOhlcv:
    """save_ohlcv メソッドのテスト。"""

    async def test_save_ohlcv_executes_upsert(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        repo = PgMarketDataRepository(pool)
        ohlcv = _make_ohlcv()

        await repo.save_ohlcv(ohlcv)

        conn.execute.assert_called_once()
        call_args = conn.execute.call_args
        sql = call_args[0][0]
        # OHLCV はユニーク制約があるので UPSERT (ON CONFLICT) を使う
        assert "INSERT INTO ohlcv" in sql
        assert "ON CONFLICT" in sql

    async def test_save_ohlcv_passes_correct_values(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        repo = PgMarketDataRepository(pool)
        ohlcv = _make_ohlcv()

        await repo.save_ohlcv(ohlcv)

        call_args = conn.execute.call_args
        args = call_args[0]
        # sql + timestamp, exchange_id, base, quote, timeframe, open, high, low, close, volume, is_closed
        assert len(args) == 12


# ---------------------------------------------------------------------------
# save_orderbook
# ---------------------------------------------------------------------------

class TestSaveOrderbook:
    """save_orderbook メソッドのテスト。"""

    async def test_save_orderbook_saves_bids_and_asks(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        repo = PgMarketDataRepository(pool)
        ob = _make_orderbook()

        await repo.save_orderbook(ob)

        # orderbook は JSON として保存する (ticks テーブルとは別に)
        # あるいは最新ティック相当として保存する実装でもよい
        assert conn.execute.called


# ---------------------------------------------------------------------------
# get_ohlcv
# ---------------------------------------------------------------------------

class TestGetOhlcv:
    """get_ohlcv メソッドのテスト。"""

    async def test_get_ohlcv_returns_list_of_ohlcv(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        # asyncpg Record 風のモックを作成
        record = {
            "timestamp": datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
            "exchange_id": "coincheck",
            "base_currency": "BTC",
            "quote_currency": "USDT",
            "timeframe": "1h",
            "open": Decimal("50000.0"),
            "high": Decimal("51000.0"),
            "low": Decimal("49500.0"),
            "close": Decimal("50500.0"),
            "volume": Decimal("100.0"),
            "is_closed": True,
        }
        conn.fetch.return_value = [record]

        repo = PgMarketDataRepository(pool)
        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)

        result = await repo.get_ohlcv(_make_pair(), Timeframe.H1, start, end)

        assert isinstance(result, list)
        assert len(result) == 1
        assert isinstance(result[0], OHLCV)
        assert result[0].close == Decimal("50500.0")
        assert result[0].timeframe == Timeframe.H1

    async def test_get_ohlcv_queries_with_correct_filters(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        conn.fetch.return_value = []

        repo = PgMarketDataRepository(pool)
        pair = _make_pair()
        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)

        await repo.get_ohlcv(pair, Timeframe.M5, start, end)

        conn.fetch.assert_called_once()
        call_args = conn.fetch.call_args
        sql = call_args[0][0]
        assert "SELECT" in sql
        assert "ohlcv" in sql

    async def test_get_ohlcv_returns_empty_list_when_no_data(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        conn.fetch.return_value = []

        repo = PgMarketDataRepository(pool)
        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)

        result = await repo.get_ohlcv(_make_pair(), Timeframe.H1, start, end)
        assert result == []


# ---------------------------------------------------------------------------
# get_latest_tick
# ---------------------------------------------------------------------------

class TestGetLatestTick:
    """get_latest_tick メソッドのテスト。"""

    async def test_get_latest_tick_returns_tick(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        record = {
            "timestamp": datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
            "exchange_id": "coincheck",
            "base_currency": "BTC",
            "quote_currency": "USDT",
            "price": Decimal("50000.0"),
            "volume": Decimal("1.5"),
            "bid": Decimal("49999.0"),
            "ask": Decimal("50001.0"),
        }
        conn.fetchrow.return_value = record

        repo = PgMarketDataRepository(pool)
        result = await repo.get_latest_tick(_make_pair())

        assert isinstance(result, Tick)
        assert result.price == Decimal("50000.0")

    async def test_get_latest_tick_returns_none_when_no_data(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        conn.fetchrow.return_value = None

        repo = PgMarketDataRepository(pool)
        result = await repo.get_latest_tick(_make_pair())

        assert result is None

    async def test_get_latest_tick_orders_by_timestamp_desc(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        conn.fetchrow.return_value = None

        repo = PgMarketDataRepository(pool)
        await repo.get_latest_tick(_make_pair())

        call_args = conn.fetchrow.call_args
        sql = call_args[0][0]
        assert "ORDER BY" in sql
        assert "DESC" in sql


# ---------------------------------------------------------------------------
# get_ticks
# ---------------------------------------------------------------------------

class TestGetTicks:
    """get_ticks メソッドのテスト。"""

    async def test_get_ticks_returns_list_of_ticks(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        records = [
            {
                "timestamp": datetime(2026, 2, 10, 12, 0, 0, tzinfo=timezone.utc),
                "exchange_id": "coincheck",
                "base_currency": "BTC",
                "quote_currency": "USDT",
                "price": Decimal("50000.0"),
                "volume": Decimal("1.5"),
                "bid": Decimal("49999.0"),
                "ask": Decimal("50001.0"),
            },
        ]
        conn.fetch.return_value = records

        repo = PgMarketDataRepository(pool)
        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)

        result = await repo.get_ticks(_make_pair(), start, end)

        assert isinstance(result, list)
        assert len(result) == 1
        assert isinstance(result[0], Tick)

    async def test_get_ticks_returns_empty_list_when_no_data(self) -> None:
        from src.frameworks.database.repositories.pg_market_data_repo import (
            PgMarketDataRepository,
        )

        pool, conn = _mock_pool()
        conn.fetch.return_value = []

        repo = PgMarketDataRepository(pool)
        start = datetime(2026, 2, 10, 0, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)

        result = await repo.get_ticks(_make_pair(), start, end)
        assert result == []
