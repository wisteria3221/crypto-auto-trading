"""
Tests for market data entities and Timeframe value object.
TDD Phase: RED -> GREEN for Task 2.1.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest


class TestTimeframe:
    """Test Timeframe value object."""

    def test_timeframe_enum_members(self):
        from src.domain.value_objects.timeframe import Timeframe

        assert hasattr(Timeframe, "M1")
        assert hasattr(Timeframe, "M5")
        assert hasattr(Timeframe, "M15")
        assert hasattr(Timeframe, "H1")
        assert hasattr(Timeframe, "H4")
        assert hasattr(Timeframe, "D1")

    def test_timeframe_values_are_distinct(self):
        from src.domain.value_objects.timeframe import Timeframe

        values = [tf.value for tf in Timeframe]
        assert len(values) == len(set(values))

    def test_timeframe_has_six_members(self):
        from src.domain.value_objects.timeframe import Timeframe

        assert len(Timeframe) == 6


class TestCurrencyPair:
    """Test CurrencyPair entity."""

    def test_creation(self):
        from src.domain.entities.market_data import CurrencyPair

        pair = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        assert pair.base == "BTC"
        assert pair.quote == "JPY"
        assert pair.exchange_id == "coincheck"

    def test_symbol_property(self):
        from src.domain.entities.market_data import CurrencyPair

        pair = CurrencyPair(base="BTC", quote="USDT", exchange_id="binance")
        assert pair.symbol == "BTC/USDT"

    def test_equality(self):
        from src.domain.entities.market_data import CurrencyPair

        p1 = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        p2 = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        assert p1 == p2

    def test_inequality_different_quote(self):
        from src.domain.entities.market_data import CurrencyPair

        p1 = CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")
        p2 = CurrencyPair(base="BTC", quote="USDT", exchange_id="coincheck")
        assert p1 != p2


class TestTick:
    """Test Tick entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.market_data import Tick

        tick = Tick(
            currency_pair=pair,
            price=Decimal("5000000"),
            volume=Decimal("0.5"),
            timestamp=datetime.now(timezone.utc),
            bid=Decimal("4999000"),
            ask=Decimal("5001000"),
            exchange_id="coincheck",
        )
        assert tick.price == Decimal("5000000")
        assert tick.volume == Decimal("0.5")

    def test_decimal_types(self, pair):
        from src.domain.entities.market_data import Tick

        tick = Tick(
            currency_pair=pair,
            price=Decimal("5000000.123"),
            volume=Decimal("0.00001"),
            timestamp=datetime.now(timezone.utc),
            bid=Decimal("4999000"),
            ask=Decimal("5001000"),
            exchange_id="coincheck",
        )
        assert isinstance(tick.price, Decimal)
        assert isinstance(tick.volume, Decimal)
        assert isinstance(tick.bid, Decimal)
        assert isinstance(tick.ask, Decimal)


class TestOHLCV:
    """Test OHLCV entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.market_data import OHLCV
        from src.domain.value_objects.timeframe import Timeframe

        ohlcv = OHLCV(
            currency_pair=pair,
            timeframe=Timeframe.H1,
            open=Decimal("5000000"),
            high=Decimal("5100000"),
            low=Decimal("4900000"),
            close=Decimal("5050000"),
            volume=Decimal("10.5"),
            timestamp=datetime.now(timezone.utc),
            is_closed=True,
        )
        assert ohlcv.open == Decimal("5000000")
        assert ohlcv.timeframe == Timeframe.H1
        assert ohlcv.is_closed is True

    def test_decimal_types(self, pair):
        from src.domain.entities.market_data import OHLCV
        from src.domain.value_objects.timeframe import Timeframe

        ohlcv = OHLCV(
            currency_pair=pair,
            timeframe=Timeframe.M5,
            open=Decimal("100"),
            high=Decimal("110"),
            low=Decimal("90"),
            close=Decimal("105"),
            volume=Decimal("1000"),
            timestamp=datetime.now(timezone.utc),
            is_closed=False,
        )
        for field in [ohlcv.open, ohlcv.high, ohlcv.low, ohlcv.close, ohlcv.volume]:
            assert isinstance(field, Decimal)


class TestOrderBookEntry:
    """Test OrderBookEntry entity."""

    def test_creation(self):
        from src.domain.entities.market_data import OrderBookEntry

        entry = OrderBookEntry(
            price=Decimal("5000000"),
            amount=Decimal("0.1"),
        )
        assert entry.price == Decimal("5000000")
        assert entry.amount == Decimal("0.1")


class TestOrderBook:
    """Test OrderBook entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.market_data import OrderBook, OrderBookEntry

        bids = [OrderBookEntry(price=Decimal("5000000"), amount=Decimal("0.1"))]
        asks = [OrderBookEntry(price=Decimal("5001000"), amount=Decimal("0.2"))]
        book = OrderBook(
            currency_pair=pair,
            bids=bids,
            asks=asks,
            timestamp=datetime.now(timezone.utc),
            exchange_id="coincheck",
        )
        assert len(book.bids) == 1
        assert len(book.asks) == 1

    def test_empty_orderbook(self, pair):
        from src.domain.entities.market_data import OrderBook

        book = OrderBook(
            currency_pair=pair,
            bids=[],
            asks=[],
            timestamp=datetime.now(timezone.utc),
            exchange_id="coincheck",
        )
        assert len(book.bids) == 0
        assert len(book.asks) == 0
