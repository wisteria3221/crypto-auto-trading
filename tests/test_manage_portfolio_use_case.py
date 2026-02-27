"""ManagePortfolioUseCase のテスト (タスク 21.2).

ポートフォリオ管理ユースケースの残高同期とパフォーマンス算出を網羅的にテストする。

テスト対象:
- sync_balances(): 各取引所から残高を取得してポートフォリオを更新する
- update_on_trade(): 約定時にポジション・残高・PnLRecordを更新する
- take_snapshot(): 日次/週次/月次スナップショットを保存する
- calculate_performance(): ROI・年率換算リターン・最大ドローダウンを算出する
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.order import Trade
from src.domain.entities.portfolio import (
    Balance,
    PnLRecord,
    Portfolio,
    PortfolioSnapshot,
    Position,
    SnapshotPeriod,
)
from src.domain.value_objects.order_types import OrderSide
from src.use_cases.manage_portfolio import ManagePortfolioUseCase, PerformanceMetrics


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def btc_jpy() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def now() -> datetime:
    return datetime(2024, 6, 1, 0, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def start_date() -> datetime:
    return datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def portfolio(btc_jpy: CurrencyPair, now: datetime) -> Portfolio:
    """テスト用ポートフォリオ (JPY残高のみ)."""
    balance = Balance(
        exchange_id="coincheck",
        currency="JPY",
        free=Decimal("1000000"),
        used=Decimal("0"),
        total=Decimal("1000000"),
        updated_at=now,
    )
    return Portfolio(
        portfolio_id="portfolio-001",
        positions=[],
        balances={"coincheck": balance},
        base_currency="JPY",
        initial_capital=Decimal("1000000"),
    )


@pytest.fixture
def open_position(btc_jpy: CurrencyPair, now: datetime) -> Position:
    """テスト用オープンポジション."""
    return Position(
        position_id="pos-001",
        currency_pair=btc_jpy,
        exchange_id="coincheck",
        side="LONG",
        quantity=Decimal("0.1"),
        entry_price=Decimal("5000000"),
        current_price=Decimal("5100000"),
        unrealized_pnl=Decimal("10000"),
        stop_loss_price=None,
        opened_at=now,
    )


@pytest.fixture
def trade(btc_jpy: CurrencyPair, now: datetime) -> Trade:
    """テスト用約定情報."""
    return Trade(
        trade_id="trade-001",
        order_id="order-001",
        currency_pair=btc_jpy,
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        price=Decimal("5000000"),
        fee=Decimal("500"),
        fee_currency="JPY",
        executed_at=now,
        exchange_id="coincheck",
    )


@pytest.fixture
def mock_exchange_gateway() -> AsyncMock:
    gw = AsyncMock()
    return gw


@pytest.fixture
def mock_portfolio_repository() -> AsyncMock:
    repo = AsyncMock()
    return repo


@pytest.fixture
def mock_position_repository() -> AsyncMock:
    repo = AsyncMock()
    return repo


@pytest.fixture
def mock_market_data_repository() -> AsyncMock:
    repo = AsyncMock()
    return repo


@pytest.fixture
def mock_event_publisher() -> AsyncMock:
    pub = AsyncMock()
    return pub


@pytest.fixture
def use_case(
    mock_exchange_gateway: AsyncMock,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    mock_market_data_repository: AsyncMock,
    mock_event_publisher: AsyncMock,
) -> ManagePortfolioUseCase:
    return ManagePortfolioUseCase(
        exchange_gateway=mock_exchange_gateway,
        portfolio_repository=mock_portfolio_repository,
        position_repository=mock_position_repository,
        market_data_repository=mock_market_data_repository,
        event_publisher=mock_event_publisher,
    )


# ---------------------------------------------------------------------------
# sync_balances テスト
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sync_balances_取引所から残高を取得してポートフォリオを更新する(
    use_case: ManagePortfolioUseCase,
    mock_exchange_gateway: AsyncMock,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    now: datetime,
) -> None:
    """残高同期時に取引所残高を取得してDBに保存することを確認する."""
    # ARRANGE
    new_balance = Balance(
        exchange_id="coincheck",
        currency="JPY",
        free=Decimal("900000"),
        used=Decimal("100000"),
        total=Decimal("1000000"),
        updated_at=now,
    )
    mock_exchange_gateway.fetch_balances.return_value = {"coincheck": new_balance}
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    result = await use_case.sync_balances()

    # ASSERT
    mock_exchange_gateway.fetch_balances.assert_awaited_once()
    mock_portfolio_repository.save.assert_awaited_once()
    assert isinstance(result, Portfolio)
    assert result.balances["coincheck"].free == Decimal("900000")


@pytest.mark.asyncio
async def test_sync_balances_ポジションの未実現損益を評価額に含める(
    use_case: ManagePortfolioUseCase,
    mock_exchange_gateway: AsyncMock,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    open_position: Position,
    now: datetime,
) -> None:
    """オープンポジションの未実現損益がポートフォリオ評価額に含まれることを確認する."""
    # ARRANGE
    balance = Balance(
        exchange_id="coincheck",
        currency="JPY",
        free=Decimal("500000"),
        used=Decimal("500000"),
        total=Decimal("1000000"),
        updated_at=now,
    )
    mock_exchange_gateway.fetch_balances.return_value = {"coincheck": balance}
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = [open_position]

    # ACT
    result = await use_case.sync_balances()

    # ASSERT
    # 残高 1000000 + 未実現損益 10000 = 1010000
    assert result.total_equity() == Decimal("1010000")


@pytest.mark.asyncio
async def test_sync_balances_残高取得失敗時はエラーをログして既存ポートフォリオを返す(
    use_case: ManagePortfolioUseCase,
    mock_exchange_gateway: AsyncMock,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
) -> None:
    """残高取得に失敗した場合は既存ポートフォリオを返すことを確認する."""
    # ARRANGE
    mock_exchange_gateway.fetch_balances.side_effect = Exception("APIエラー")
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    result = await use_case.sync_balances()

    # ASSERT
    assert isinstance(result, Portfolio)
    # save は呼ばれない (取得失敗のため)
    mock_portfolio_repository.save.assert_not_awaited()


# ---------------------------------------------------------------------------
# update_on_trade テスト
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_update_on_trade_BUY約定時にポジションを更新する(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    trade: Trade,
) -> None:
    """BUY約定時に新規ポジションが保存されることを確認する."""
    # ARRANGE
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    await use_case.update_on_trade(trade)

    # ASSERT
    # ポジションが新規保存または更新される
    assert (
        mock_position_repository.save.await_count > 0
        or mock_position_repository.update.await_count > 0
    )


@pytest.mark.asyncio
async def test_update_on_trade_PnLRecordを記録する(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    trade: Trade,
) -> None:
    """約定時にPnLRecordが保存されることを確認する."""
    # ARRANGE
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    await use_case.update_on_trade(trade)

    # ASSERT
    mock_portfolio_repository.save_pnl_record.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_on_trade_SELL約定時に既存ポジションを決済する(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    open_position: Position,
    btc_jpy: CurrencyPair,
    now: datetime,
) -> None:
    """SELL約定時に既存ポジションが更新(決済)されることを確認する."""
    # ARRANGE
    sell_trade = Trade(
        trade_id="trade-002",
        order_id="order-002",
        currency_pair=btc_jpy,
        side=OrderSide.SELL,
        quantity=Decimal("0.1"),
        price=Decimal("5100000"),
        fee=Decimal("510"),
        fee_currency="JPY",
        executed_at=now,
        exchange_id="coincheck",
    )
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = [open_position]

    # ACT
    await use_case.update_on_trade(sell_trade)

    # ASSERT
    # ポジションが更新される
    assert (
        mock_position_repository.update.await_count > 0
        or mock_position_repository.save.await_count > 0
    )
    # PnLRecord が保存される
    mock_portfolio_repository.save_pnl_record.assert_awaited_once()


# ---------------------------------------------------------------------------
# take_snapshot テスト
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_take_snapshot_スナップショットを生成して保存する(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
) -> None:
    """take_snapshot が PortfolioSnapshot を生成して保存することを確認する."""
    # ARRANGE
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    snapshot = await use_case.take_snapshot(SnapshotPeriod.DAILY)

    # ASSERT
    mock_portfolio_repository.save_snapshot.assert_awaited_once()
    assert isinstance(snapshot, PortfolioSnapshot)
    assert snapshot.period == SnapshotPeriod.DAILY
    assert snapshot.portfolio_id == portfolio.portfolio_id
    assert snapshot.total_equity == portfolio.total_equity()


@pytest.mark.asyncio
async def test_take_snapshot_週次スナップショットを生成する(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
) -> None:
    """WEEKLY 期間のスナップショットが正しい period で保存されることを確認する."""
    # ARRANGE
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    snapshot = await use_case.take_snapshot(SnapshotPeriod.WEEKLY)

    # ASSERT
    assert snapshot.period == SnapshotPeriod.WEEKLY


@pytest.mark.asyncio
async def test_take_snapshot_ポジションサマリーを含む(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    open_position: Position,
) -> None:
    """スナップショットにポジションサマリーが含まれることを確認する."""
    # ARRANGE
    portfolio.positions = [open_position]
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_position_repository.get_open_positions.return_value = [open_position]

    # ACT
    snapshot = await use_case.take_snapshot(SnapshotPeriod.DAILY)

    # ASSERT
    assert isinstance(snapshot.positions_summary, dict)


# ---------------------------------------------------------------------------
# calculate_performance テスト
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_calculate_performance_ROIを算出する(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    now: datetime,
    start_date: datetime,
) -> None:
    """calculate_performance が ROI を正しく算出することを確認する."""
    # ARRANGE
    # 初期資本 1000000 → 評価額 1100000 → ROI = 10%
    portfolio.initial_capital = Decimal("1000000")
    balance = Balance(
        exchange_id="coincheck",
        currency="JPY",
        free=Decimal("1100000"),
        used=Decimal("0"),
        total=Decimal("1100000"),
        updated_at=now,
    )
    portfolio.balances = {"coincheck": balance}

    snapshot1 = PortfolioSnapshot(
        snapshot_id="snap-001",
        portfolio_id="portfolio-001",
        total_equity=Decimal("1000000"),
        positions_summary={},
        timestamp=start_date,
        period=SnapshotPeriod.DAILY,
    )
    snapshot2 = PortfolioSnapshot(
        snapshot_id="snap-002",
        portfolio_id="portfolio-001",
        total_equity=Decimal("1100000"),
        positions_summary={},
        timestamp=now,
        period=SnapshotPeriod.DAILY,
    )
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_portfolio_repository.get_snapshots.return_value = [snapshot1, snapshot2]
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    metrics = await use_case.calculate_performance()

    # ASSERT
    assert isinstance(metrics, PerformanceMetrics)
    assert metrics.roi == Decimal("0.1")  # 10%


@pytest.mark.asyncio
async def test_calculate_performance_最大ドローダウンを算出する(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    now: datetime,
    start_date: datetime,
) -> None:
    """calculate_performance が最大ドローダウンを正しく算出することを確認する."""
    # ARRANGE
    # 1000000 -> 1200000 -> 900000: ドローダウン = (1200000 - 900000) / 1200000 = 25%
    snapshots = [
        PortfolioSnapshot(
            snapshot_id="snap-001",
            portfolio_id="portfolio-001",
            total_equity=Decimal("1000000"),
            positions_summary={},
            timestamp=start_date,
            period=SnapshotPeriod.DAILY,
        ),
        PortfolioSnapshot(
            snapshot_id="snap-002",
            portfolio_id="portfolio-001",
            total_equity=Decimal("1200000"),
            positions_summary={},
            timestamp=now,
            period=SnapshotPeriod.DAILY,
        ),
        PortfolioSnapshot(
            snapshot_id="snap-003",
            portfolio_id="portfolio-001",
            total_equity=Decimal("900000"),
            positions_summary={},
            timestamp=now,
            period=SnapshotPeriod.DAILY,
        ),
    ]
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_portfolio_repository.get_snapshots.return_value = snapshots
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    metrics = await use_case.calculate_performance()

    # ASSERT
    expected_drawdown = Decimal("0.25")  # 25%
    assert abs(metrics.max_drawdown - expected_drawdown) < Decimal("0.001")


@pytest.mark.asyncio
async def test_calculate_performance_スナップショットが空の場合ゼロを返す(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
) -> None:
    """スナップショット履歴が空の場合に全指標がゼロであることを確認する."""
    # ARRANGE
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_portfolio_repository.get_snapshots.return_value = []
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    metrics = await use_case.calculate_performance()

    # ASSERT
    assert metrics.roi == Decimal("0")
    assert metrics.max_drawdown == Decimal("0")


@pytest.mark.asyncio
async def test_calculate_performance_通貨ペア別損益内訳を集計する(
    use_case: ManagePortfolioUseCase,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
    portfolio: Portfolio,
    open_position: Position,
    btc_jpy: CurrencyPair,
) -> None:
    """calculate_performance が通貨ペア別損益内訳を含むことを確認する."""
    # ARRANGE
    portfolio.positions = [open_position]
    mock_portfolio_repository.get_current.return_value = portfolio
    mock_portfolio_repository.get_snapshots.return_value = []
    mock_position_repository.get_open_positions.return_value = [open_position]

    # ACT
    metrics = await use_case.calculate_performance()

    # ASSERT
    assert isinstance(metrics.pair_pnl_breakdown, dict)


# ---------------------------------------------------------------------------
# PerformanceMetrics 値オブジェクトのテスト
# ---------------------------------------------------------------------------


def test_performance_metrics_は正しい属性を持つ() -> None:
    """PerformanceMetrics が期待する属性を持つことを確認する."""
    metrics = PerformanceMetrics(
        roi=Decimal("0.1"),
        annualized_return=Decimal("0.05"),
        max_drawdown=Decimal("0.15"),
        pair_pnl_breakdown={"BTC/JPY": Decimal("10000")},
        period=SnapshotPeriod.DAILY,
    )
    assert metrics.roi == Decimal("0.1")
    assert metrics.annualized_return == Decimal("0.05")
    assert metrics.max_drawdown == Decimal("0.15")
    assert metrics.pair_pnl_breakdown == {"BTC/JPY": Decimal("10000")}
    assert metrics.period == SnapshotPeriod.DAILY
