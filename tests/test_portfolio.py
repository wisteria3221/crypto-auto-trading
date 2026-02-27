"""
Tests for portfolio entities.
TDD Phase: RED -> GREEN for Task 2.5.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest


class TestBalance:
    """Test Balance value object."""

    def test_creation(self):
        from src.domain.entities.portfolio import Balance

        balance = Balance(
            exchange_id="coincheck",
            currency="JPY",
            free=Decimal("500000"),
            used=Decimal("100000"),
            total=Decimal("600000"),
            updated_at=datetime.now(timezone.utc),
        )
        assert balance.free == Decimal("500000")
        assert balance.total == Decimal("600000")


class TestPosition:
    """Test Position entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.portfolio import Position

        pos = Position(
            position_id="pos-001",
            currency_pair=pair,
            exchange_id="coincheck",
            side="LONG",
            quantity=Decimal("0.1"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("5100000"),
            unrealized_pnl=Decimal("10000"),
            stop_loss_price=Decimal("4800000"),
            opened_at=datetime.now(timezone.utc),
        )
        assert pos.position_id == "pos-001"
        assert pos.quantity == Decimal("0.1")

    def test_calculate_pnl_long_profit(self, pair):
        from src.domain.entities.portfolio import Position

        pos = Position(
            position_id="pos-002",
            currency_pair=pair,
            exchange_id="coincheck",
            side="LONG",
            quantity=Decimal("0.1"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("5000000"),
            unrealized_pnl=Decimal("0"),
            stop_loss_price=None,
            opened_at=datetime.now(timezone.utc),
        )
        pnl = pos.calculate_pnl(Decimal("5200000"))
        assert pnl == Decimal("20000")  # 0.1 * (5200000 - 5000000)

    def test_calculate_pnl_long_loss(self, pair):
        from src.domain.entities.portfolio import Position

        pos = Position(
            position_id="pos-003",
            currency_pair=pair,
            exchange_id="coincheck",
            side="LONG",
            quantity=Decimal("0.5"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("5000000"),
            unrealized_pnl=Decimal("0"),
            stop_loss_price=None,
            opened_at=datetime.now(timezone.utc),
        )
        pnl = pos.calculate_pnl(Decimal("4900000"))
        assert pnl == Decimal("-50000")  # 0.5 * (4900000 - 5000000)

    def test_calculate_pnl_short_profit(self, pair):
        from src.domain.entities.portfolio import Position

        pos = Position(
            position_id="pos-004",
            currency_pair=pair,
            exchange_id="coincheck",
            side="SHORT",
            quantity=Decimal("0.1"),
            entry_price=Decimal("5000000"),
            current_price=Decimal("5000000"),
            unrealized_pnl=Decimal("0"),
            stop_loss_price=None,
            opened_at=datetime.now(timezone.utc),
        )
        pnl = pos.calculate_pnl(Decimal("4800000"))
        assert pnl == Decimal("20000")  # 0.1 * (5000000 - 4800000)


class TestPortfolioSnapshot:
    """Test PortfolioSnapshot entity."""

    def test_creation(self):
        from src.domain.entities.portfolio import PortfolioSnapshot, SnapshotPeriod

        snapshot = PortfolioSnapshot(
            snapshot_id="snap-001",
            portfolio_id="port-001",
            total_equity=Decimal("1000000"),
            positions_summary={"BTC/JPY": Decimal("500000")},
            timestamp=datetime.now(timezone.utc),
            period=SnapshotPeriod.DAILY,
        )
        assert snapshot.total_equity == Decimal("1000000")

    def test_snapshot_period_enum(self):
        from src.domain.entities.portfolio import SnapshotPeriod

        assert hasattr(SnapshotPeriod, "DAILY")
        assert hasattr(SnapshotPeriod, "WEEKLY")
        assert hasattr(SnapshotPeriod, "MONTHLY")


class TestPnLRecord:
    """Test PnLRecord entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    def test_creation(self, pair):
        from src.domain.entities.portfolio import PnLRecord, SnapshotPeriod

        now = datetime.now(timezone.utc)
        record = PnLRecord(
            record_id="pnl-001",
            currency_pair=pair,
            realized_pnl=Decimal("5000"),
            unrealized_pnl=Decimal("3000"),
            period=SnapshotPeriod.DAILY,
            start_date=now - timedelta(days=1),
            end_date=now,
        )
        assert record.realized_pnl == Decimal("5000")


class TestPortfolio:
    """Test Portfolio entity."""

    @pytest.fixture
    def pair(self):
        from src.domain.entities.market_data import CurrencyPair

        return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")

    @pytest.fixture
    def portfolio_with_positions(self, pair):
        from src.domain.entities.portfolio import Balance, Portfolio, Position

        positions = [
            Position(
                position_id="pos-001",
                currency_pair=pair,
                exchange_id="coincheck",
                side="LONG",
                quantity=Decimal("0.1"),
                entry_price=Decimal("5000000"),
                current_price=Decimal("5100000"),
                unrealized_pnl=Decimal("10000"),
                stop_loss_price=None,
                opened_at=datetime.now(timezone.utc),
            ),
        ]
        balances = {
            "coincheck": Balance(
                exchange_id="coincheck",
                currency="JPY",
                free=Decimal("500000"),
                used=Decimal("500000"),
                total=Decimal("1000000"),
                updated_at=datetime.now(timezone.utc),
            ),
        }
        return Portfolio(
            portfolio_id="port-001",
            positions=positions,
            balances=balances,
            base_currency="JPY",
            initial_capital=Decimal("1000000"),
        )

    def test_creation(self, portfolio_with_positions):
        assert portfolio_with_positions.portfolio_id == "port-001"

    def test_total_equity(self, portfolio_with_positions):
        equity = portfolio_with_positions.total_equity()
        # balance total (1000000) + unrealized_pnl (10000)
        assert equity == Decimal("1010000")

    def test_roi(self, portfolio_with_positions):
        roi = portfolio_with_positions.roi()
        # (1010000 - 1000000) / 1000000 = 0.01
        assert roi == Decimal("0.01")

    def test_max_drawdown_empty_history(self, portfolio_with_positions):
        dd = portfolio_with_positions.max_drawdown([])
        assert dd == Decimal("0")

    def test_max_drawdown_with_history(self, portfolio_with_positions):
        from src.domain.entities.portfolio import PortfolioSnapshot, SnapshotPeriod

        now = datetime.now(timezone.utc)
        history = [
            PortfolioSnapshot(
                snapshot_id="s1", portfolio_id="port-001",
                total_equity=Decimal("1000000"),
                positions_summary={}, timestamp=now - timedelta(days=3),
                period=SnapshotPeriod.DAILY,
            ),
            PortfolioSnapshot(
                snapshot_id="s2", portfolio_id="port-001",
                total_equity=Decimal("1100000"),
                positions_summary={}, timestamp=now - timedelta(days=2),
                period=SnapshotPeriod.DAILY,
            ),
            PortfolioSnapshot(
                snapshot_id="s3", portfolio_id="port-001",
                total_equity=Decimal("900000"),
                positions_summary={}, timestamp=now - timedelta(days=1),
                period=SnapshotPeriod.DAILY,
            ),
            PortfolioSnapshot(
                snapshot_id="s4", portfolio_id="port-001",
                total_equity=Decimal("950000"),
                positions_summary={}, timestamp=now,
                period=SnapshotPeriod.DAILY,
            ),
        ]
        dd = portfolio_with_positions.max_drawdown(history)
        # Peak 1100000, trough 900000 -> drawdown = (1100000 - 900000) / 1100000
        expected = (Decimal("1100000") - Decimal("900000")) / Decimal("1100000")
        assert dd == expected

    def test_annualized_return(self, portfolio_with_positions):
        start = datetime.now(timezone.utc) - timedelta(days=365)
        ann_return = portfolio_with_positions.annualized_return(start)
        assert isinstance(ann_return, Decimal)
