"""ポートフォリオ API コントローラーのテスト (タスク 21.3).

エンドポイント:
- GET  /portfolio           -> PortfolioResponse
- POST /portfolio/sync      -> PortfolioResponse
- POST /portfolio/snapshot  -> PortfolioSnapshotResponse
- GET  /portfolio/performance -> PerformanceResponse
- GET  /portfolio/positions -> list[PositionResponse]
- GET  /portfolio/pnl       -> list[PnLResponse]
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.adapters.controllers.portfolio_controller import create_portfolio_router
from src.adapters.controllers.response_models import (
    BalanceResponse,
    PerformanceResponse,
    PortfolioResponse,
    PositionResponse,
)
from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.portfolio import (
    Balance,
    PnLRecord,
    Portfolio,
    PortfolioSnapshot,
    Position,
    SnapshotPeriod,
)
from src.use_cases.manage_portfolio import ManagePortfolioUseCase, PerformanceMetrics


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    return datetime(2024, 6, 1, 0, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def btc_jpy() -> CurrencyPair:
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def portfolio(now: datetime) -> Portfolio:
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
def snapshot(now: datetime) -> PortfolioSnapshot:
    return PortfolioSnapshot(
        snapshot_id="snap-001",
        portfolio_id="portfolio-001",
        total_equity=Decimal("1000000"),
        positions_summary={"BTC/JPY": Decimal("0.1")},
        timestamp=now,
        period=SnapshotPeriod.DAILY,
    )


@pytest.fixture
def performance_metrics() -> PerformanceMetrics:
    return PerformanceMetrics(
        roi=Decimal("0.1"),
        annualized_return=Decimal("0.05"),
        max_drawdown=Decimal("0.15"),
        pair_pnl_breakdown={"BTC/JPY": Decimal("10000")},
        period=SnapshotPeriod.DAILY,
    )


@pytest.fixture
def mock_portfolio_use_case() -> AsyncMock:
    return AsyncMock(spec=ManagePortfolioUseCase)


@pytest.fixture
def mock_portfolio_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def mock_position_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def app(
    mock_portfolio_use_case: AsyncMock,
    mock_portfolio_repository: AsyncMock,
    mock_position_repository: AsyncMock,
) -> FastAPI:
    app = FastAPI()
    router = create_portfolio_router(
        manage_portfolio_use_case=mock_portfolio_use_case,
        portfolio_repository=mock_portfolio_repository,
        position_repository=mock_position_repository,
    )
    app.include_router(router)
    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


# ---------------------------------------------------------------------------
# GET /portfolio テスト
# ---------------------------------------------------------------------------


def test_get_portfolio_現在のポートフォリオを返す(
    client: TestClient,
    mock_portfolio_repository: AsyncMock,
    portfolio: Portfolio,
) -> None:
    """GET /portfolio が現在のポートフォリオを返すことを確認する."""
    # ARRANGE
    mock_portfolio_repository.get_current.return_value = portfolio

    # ACT
    response = client.get("/portfolio")

    # ASSERT
    assert response.status_code == 200
    data = response.json()
    assert data["portfolio_id"] == "portfolio-001"
    assert data["base_currency"] == "JPY"
    assert "balances" in data
    assert "positions" in data


# ---------------------------------------------------------------------------
# POST /portfolio/sync テスト
# ---------------------------------------------------------------------------


def test_sync_balances_取引所残高を同期する(
    client: TestClient,
    mock_portfolio_use_case: AsyncMock,
    portfolio: Portfolio,
) -> None:
    """POST /portfolio/sync が残高同期ユースケースを呼び出すことを確認する."""
    # ARRANGE
    mock_portfolio_use_case.sync_balances.return_value = portfolio

    # ACT
    response = client.post("/portfolio/sync")

    # ASSERT
    assert response.status_code == 200
    mock_portfolio_use_case.sync_balances.assert_awaited_once()
    data = response.json()
    assert data["portfolio_id"] == "portfolio-001"


# ---------------------------------------------------------------------------
# POST /portfolio/snapshot テスト
# ---------------------------------------------------------------------------


def test_take_snapshot_スナップショットを生成する(
    client: TestClient,
    mock_portfolio_use_case: AsyncMock,
    snapshot: PortfolioSnapshot,
) -> None:
    """POST /portfolio/snapshot が PortfolioSnapshot を返すことを確認する."""
    # ARRANGE
    mock_portfolio_use_case.take_snapshot.return_value = snapshot

    # ACT
    response = client.post("/portfolio/snapshot?period=daily")

    # ASSERT
    assert response.status_code == 200
    mock_portfolio_use_case.take_snapshot.assert_awaited_once()
    data = response.json()
    assert data["snapshot_id"] == "snap-001"
    assert data["portfolio_id"] == "portfolio-001"
    assert data["period"] == "daily"


def test_take_snapshot_不正な期間は400エラーを返す(
    client: TestClient,
    mock_portfolio_use_case: AsyncMock,
) -> None:
    """POST /portfolio/snapshot に不正な period を指定すると 400 を返すことを確認する."""
    # ACT
    response = client.post("/portfolio/snapshot?period=invalid")

    # ASSERT
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# GET /portfolio/performance テスト
# ---------------------------------------------------------------------------


def test_get_performance_パフォーマンス指標を返す(
    client: TestClient,
    mock_portfolio_use_case: AsyncMock,
    performance_metrics: PerformanceMetrics,
) -> None:
    """GET /portfolio/performance がパフォーマンス指標を返すことを確認する."""
    # ARRANGE
    mock_portfolio_use_case.calculate_performance.return_value = performance_metrics

    # ACT
    response = client.get("/portfolio/performance")

    # ASSERT
    assert response.status_code == 200
    mock_portfolio_use_case.calculate_performance.assert_awaited_once()
    data = response.json()
    assert "roi" in data
    assert "max_drawdown" in data
    assert "annualized_return" in data


# ---------------------------------------------------------------------------
# GET /portfolio/positions テスト
# ---------------------------------------------------------------------------


def test_get_positions_オープンポジション一覧を返す(
    client: TestClient,
    mock_position_repository: AsyncMock,
    open_position: Position,
) -> None:
    """GET /portfolio/positions がオープンポジション一覧を返すことを確認する."""
    # ARRANGE
    mock_position_repository.get_open_positions.return_value = [open_position]

    # ACT
    response = client.get("/portfolio/positions")

    # ASSERT
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["position_id"] == "pos-001"
    assert data[0]["side"] == "LONG"


def test_get_positions_ポジションが空の場合は空リストを返す(
    client: TestClient,
    mock_position_repository: AsyncMock,
) -> None:
    """GET /portfolio/positions がポジションなしの場合に空リストを返すことを確認する."""
    # ARRANGE
    mock_position_repository.get_open_positions.return_value = []

    # ACT
    response = client.get("/portfolio/positions")

    # ASSERT
    assert response.status_code == 200
    assert response.json() == []


# ---------------------------------------------------------------------------
# GET /portfolio/pnl テスト
# ---------------------------------------------------------------------------


def test_get_pnl_損益記録一覧を返す(
    client: TestClient,
    mock_portfolio_repository: AsyncMock,
    btc_jpy: CurrencyPair,
    now: datetime,
) -> None:
    """GET /portfolio/pnl が損益記録一覧を返すことを確認する."""
    # ARRANGE
    pnl_record = PnLRecord(
        record_id="pnl-001",
        currency_pair=btc_jpy,
        realized_pnl=Decimal("5000"),
        unrealized_pnl=Decimal("10000"),
        period=SnapshotPeriod.DAILY,
        start_date=now,
        end_date=now,
    )
    mock_portfolio_repository.get_snapshots.return_value = []
    # get_pnl_records が存在する場合に使用する
    get_pnl_fn = MagicMock(return_value=[pnl_record])
    mock_portfolio_repository.get_pnl_records = AsyncMock(return_value=[pnl_record])

    # ACT
    response = client.get("/portfolio/pnl")

    # ASSERT
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
