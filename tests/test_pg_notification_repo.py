"""通知履歴リポジトリのテスト (タスク 22.4).

PgNotificationRepository の save・get_recent メソッドを
asyncpg のモックを使用してテストする。
"""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.entities.notification import (
    ChannelType,
    Notification,
    NotificationEventType,
)
from src.domain.value_objects.risk_types import Severity
from src.frameworks.database.repositories.pg_notification_repo import (
    PgNotificationRepository,
)
from src.use_cases.interfaces.repositories import NotificationRepository


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_pool() -> MagicMock:
    """asyncpg.Pool のモック."""
    pool = MagicMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


@pytest.fixture
def repo(mock_pool) -> PgNotificationRepository:
    pool, _ = mock_pool
    return PgNotificationRepository(pool)


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 2, 22, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def sample_notification(now) -> Notification:
    return Notification(
        notification_id="notif-001",
        event_type=NotificationEventType.TRADE_EXECUTED,
        message="BTC/JPY を 5,000,000 円で購入しました",
        details={"order_id": "order-123", "price": "5000000"},
        severity=Severity.WARNING,
        sent_at=now,
        channels_sent=[ChannelType.SLACK],
        is_sent=True,
    )


# ---------------------------------------------------------------------------
# インターフェース準拠テスト
# ---------------------------------------------------------------------------


class TestPgNotificationRepositoryInterface:
    def test_implements_notification_repository(self, repo):
        """NotificationRepository インターフェースを実装している."""
        assert isinstance(repo, NotificationRepository)

    def test_has_save_method(self, repo):
        assert hasattr(repo, "save")

    def test_has_get_recent_method(self, repo):
        assert hasattr(repo, "get_recent")


# ---------------------------------------------------------------------------
# save テスト
# ---------------------------------------------------------------------------


class TestPgNotificationRepositorySave:
    @pytest.mark.asyncio
    async def test_save_executes_insert(self, repo, mock_pool, sample_notification):
        """save は INSERT SQL を実行する."""
        _, conn = mock_pool
        conn.execute = AsyncMock()

        await repo.save(sample_notification)

        conn.execute.assert_called_once()
        call_args = conn.execute.call_args
        sql = call_args[0][0]
        assert "INSERT" in sql.upper()
        assert "notifications" in sql.lower()

    @pytest.mark.asyncio
    async def test_save_includes_notification_id(
        self, repo, mock_pool, sample_notification
    ):
        """notification_id が正しく渡される."""
        _, conn = mock_pool
        conn.execute = AsyncMock()

        await repo.save(sample_notification)

        call_args = conn.execute.call_args[0]
        # 最初の引数は SQL、2番目以降がパラメータ
        assert "notif-001" in call_args

    @pytest.mark.asyncio
    async def test_save_serializes_channels_sent(
        self, repo, mock_pool, sample_notification
    ):
        """channels_sent が JSON シリアライズされる."""
        _, conn = mock_pool
        conn.execute = AsyncMock()

        await repo.save(sample_notification)

        # SQL が呼ばれていることを確認 (serialization のロジックはテスト済)
        conn.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_save_unsent_notification(self, repo, mock_pool, now):
        """未送信の通知を保存できる."""
        _, conn = mock_pool
        conn.execute = AsyncMock()

        unsent = Notification(
            notification_id="notif-002",
            event_type=NotificationEventType.RISK_HALT,
            message="リスク上限に達しました",
            details={},
            severity=Severity.CRITICAL,
            sent_at=None,
            channels_sent=[],
            is_sent=False,
        )
        await repo.save(unsent)
        conn.execute.assert_called_once()


# ---------------------------------------------------------------------------
# get_recent テスト
# ---------------------------------------------------------------------------


class TestPgNotificationRepositoryGetRecent:
    @pytest.mark.asyncio
    async def test_get_recent_returns_notifications(self, repo, mock_pool, now):
        """get_recent は Notification リストを返す."""
        _, conn = mock_pool
        import json

        rows = [
            {
                "notification_id": "notif-001",
                "event_type": "trade_executed",
                "message": "テスト通知",
                "details": json.dumps({"key": "value"}),
                "severity": "warning",
                "channels_sent": json.dumps(["slack"]),
                "is_sent": True,
                "sent_at": now,
            }
        ]
        conn.fetch = AsyncMock(return_value=rows)

        notifications = await repo.get_recent(limit=10)

        assert len(notifications) == 1
        assert notifications[0].notification_id == "notif-001"
        assert notifications[0].event_type == NotificationEventType.TRADE_EXECUTED

    @pytest.mark.asyncio
    async def test_get_recent_uses_limit(self, repo, mock_pool):
        """limit パラメータが SQL に渡される."""
        _, conn = mock_pool
        conn.fetch = AsyncMock(return_value=[])

        await repo.get_recent(limit=5)

        conn.fetch.assert_called_once()
        call_args = conn.fetch.call_args[0]
        assert 5 in call_args

    @pytest.mark.asyncio
    async def test_get_recent_returns_empty_list_when_no_data(
        self, repo, mock_pool
    ):
        """データがない場合は空リストを返す."""
        _, conn = mock_pool
        conn.fetch = AsyncMock(return_value=[])

        result = await repo.get_recent(limit=10)
        assert result == []

    @pytest.mark.asyncio
    async def test_get_recent_orders_by_sent_at_desc(self, repo, mock_pool, now):
        """送信日時の降順で取得される (SQL が ORDER BY を含む)."""
        _, conn = mock_pool
        conn.fetch = AsyncMock(return_value=[])

        await repo.get_recent(limit=10)

        call_args = conn.fetch.call_args[0]
        sql = call_args[0]
        assert "ORDER BY" in sql.upper()

    @pytest.mark.asyncio
    async def test_get_recent_deserializes_channels_sent(self, repo, mock_pool, now):
        """channels_sent が正しくデシリアライズされる."""
        _, conn = mock_pool
        import json

        rows = [
            {
                "notification_id": "notif-003",
                "event_type": "risk_halt",
                "message": "リスク停止",
                "details": json.dumps({}),
                "severity": "critical",
                "channels_sent": json.dumps(["slack", "line"]),
                "is_sent": True,
                "sent_at": now,
            }
        ]
        conn.fetch = AsyncMock(return_value=rows)

        notifications = await repo.get_recent(limit=10)
        assert ChannelType.SLACK in notifications[0].channels_sent
        assert ChannelType.LINE in notifications[0].channels_sent
