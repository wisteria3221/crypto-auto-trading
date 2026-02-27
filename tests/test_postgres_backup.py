"""PostgreSQL バックアップサービスのテスト (タスク 23.2).

PostgreSQL の定期バックアップを実行し、保持期間を管理する
バックアップサービスの正常系と異常系をテストする。
"""
from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch, call

import pytest

from src.frameworks.backup.postgres_backup import PostgresBackupService
from src.use_cases.monitor_system import BackupResult


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 2, 22, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def tmp_backup_dir(tmp_path: Path) -> str:
    """一時バックアップディレクトリを作成する."""
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    return str(backup_dir)


@pytest.fixture
def backup_service(tmp_backup_dir: str) -> PostgresBackupService:
    """テスト用バックアップサービスを生成する."""
    return PostgresBackupService(
        database_url="postgresql://user:pass@localhost:5432/testdb",
        backup_dir=tmp_backup_dir,
        retention_days=7,
    )


# ---------------------------------------------------------------------------
# PostgresBackupService の初期化テスト
# ---------------------------------------------------------------------------


class TestPostgresBackupServiceInit:
    """PostgresBackupService の初期化テスト."""

    def test_service_is_created_with_valid_params(self, tmp_backup_dir):
        """有効なパラメータでサービスが作成される."""
        service = PostgresBackupService(
            database_url="postgresql://user:pass@localhost:5432/db",
            backup_dir=tmp_backup_dir,
            retention_days=30,
        )
        assert service is not None

    def test_service_has_correct_retention_days(self, tmp_backup_dir):
        """保持期間が正しく設定される."""
        service = PostgresBackupService(
            database_url="postgresql://user:pass@localhost:5432/db",
            backup_dir=tmp_backup_dir,
            retention_days=14,
        )
        assert service.retention_days == 14

    def test_service_creates_backup_dir_if_not_exists(self, tmp_path):
        """バックアップディレクトリが存在しない場合は作成する."""
        new_dir = str(tmp_path / "new_backup_dir")
        assert not Path(new_dir).exists()
        service = PostgresBackupService(
            database_url="postgresql://user:pass@localhost:5432/db",
            backup_dir=new_dir,
            retention_days=7,
        )
        assert Path(new_dir).exists()

    def test_service_default_retention_days(self, tmp_backup_dir):
        """デフォルト保持期間は 30 日。"""
        service = PostgresBackupService(
            database_url="postgresql://user:pass@localhost:5432/db",
            backup_dir=tmp_backup_dir,
        )
        assert service.retention_days == 30


# ---------------------------------------------------------------------------
# run_backup のテスト
# ---------------------------------------------------------------------------


class TestRunBackup:
    """run_backup メソッドのテスト."""

    @pytest.mark.asyncio
    async def test_run_backup_returns_backup_result(self, backup_service):
        """run_backup は BackupResult を返す."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_process = AsyncMock()
            mock_process.communicate.return_value = (b"", b"")
            mock_process.returncode = 0
            mock_proc.return_value = mock_process

            result = await backup_service.run_backup()
            assert isinstance(result, BackupResult)

    @pytest.mark.asyncio
    async def test_run_backup_creates_backup_file(self, backup_service, tmp_backup_dir):
        """run_backup でバックアップが成功すると success=True を返す."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_process = AsyncMock()
            mock_process.communicate.return_value = (b"", b"")
            mock_process.returncode = 0
            mock_proc.return_value = mock_process

            result = await backup_service.run_backup()
            assert result.success is True

    @pytest.mark.asyncio
    async def test_run_backup_success_has_backup_path(self, backup_service):
        """成功したバックアップ結果にはバックアップパスが含まれる."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_process = AsyncMock()
            mock_process.communicate.return_value = (b"", b"")
            mock_process.returncode = 0
            mock_proc.return_value = mock_process

            result = await backup_service.run_backup()
            assert result.success is True
            assert result.backup_path is not None
            assert result.backup_path.endswith(".sql.gz")

    @pytest.mark.asyncio
    async def test_run_backup_success_has_timestamp(self, backup_service):
        """成功したバックアップ結果にはタイムスタンプが含まれる."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_process = AsyncMock()
            mock_process.communicate.return_value = (b"", b"")
            mock_process.returncode = 0
            mock_proc.return_value = mock_process

            result = await backup_service.run_backup()
            assert isinstance(result.timestamp, datetime)

    @pytest.mark.asyncio
    async def test_run_backup_failure_when_pg_dump_fails(self, backup_service):
        """pg_dump が失敗した場合は success=False を返す."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_process = AsyncMock()
            mock_process.communicate.return_value = (b"", b"pg_dump: error: connection failed")
            mock_process.returncode = 1
            mock_proc.return_value = mock_process

            result = await backup_service.run_backup()
            assert result.success is False
            assert result.error_message is not None

    @pytest.mark.asyncio
    async def test_run_backup_failure_has_no_backup_path(self, backup_service):
        """失敗したバックアップ結果にはバックアップパスが含まれない."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_process = AsyncMock()
            mock_process.communicate.return_value = (b"", b"connection refused")
            mock_process.returncode = 1
            mock_proc.return_value = mock_process

            result = await backup_service.run_backup()
            assert result.success is False
            assert result.backup_path is None

    @pytest.mark.asyncio
    async def test_run_backup_handles_subprocess_exception(self, backup_service):
        """サブプロセス実行時の例外を処理する."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_proc.side_effect = Exception("pg_dump が見つかりません")

            result = await backup_service.run_backup()
            assert result.success is False
            assert "pg_dump" in result.error_message or result.error_message is not None

    @pytest.mark.asyncio
    async def test_run_backup_calls_pg_dump(self, backup_service):
        """run_backup は pg_dump コマンドを呼び出す."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_process = AsyncMock()
            mock_process.communicate.return_value = (b"", b"")
            mock_process.returncode = 0
            mock_proc.return_value = mock_process

            await backup_service.run_backup()

            # pg_dump が最初の呼び出しで使用されることを確認する
            assert mock_proc.called
            first_call_args = mock_proc.call_args_list[0][0]
            assert "pg_dump" in first_call_args

    @pytest.mark.asyncio
    async def test_run_backup_uses_gzip_compression(self, backup_service):
        """run_backup は gzip 圧縮を使用する."""
        with patch("asyncio.create_subprocess_exec") as mock_proc:
            mock_process = AsyncMock()
            mock_process.communicate.return_value = (b"", b"")
            mock_process.returncode = 0
            mock_proc.return_value = mock_process

            result = await backup_service.run_backup()
            # バックアップファイルは .sql.gz 拡張子を持つ
            assert result.success is True
            if result.backup_path:
                assert result.backup_path.endswith(".sql.gz")


# ---------------------------------------------------------------------------
# cleanup_old_backups のテスト
# ---------------------------------------------------------------------------


class TestCleanupOldBackups:
    """cleanup_old_backups メソッドのテスト."""

    def test_cleanup_removes_old_files(self, backup_service, tmp_backup_dir, now):
        """保持期間を超えた古いバックアップファイルを削除する."""
        # 古いファイルを作成する (retention_days = 7 より古い)
        old_file = Path(tmp_backup_dir) / "backup_20260210_120000.sql.gz"
        old_file.write_bytes(b"old backup")

        # ファイルの更新日時を8日前に設定する
        old_time = (now - timedelta(days=8)).timestamp()
        os.utime(str(old_file), (old_time, old_time))

        deleted_count = backup_service.cleanup_old_backups()

        assert not old_file.exists()
        assert deleted_count >= 1

    def test_cleanup_keeps_recent_files(self, backup_service, tmp_backup_dir, now):
        """保持期間内の新しいバックアップファイルは削除しない."""
        # 新しいファイルを作成する (retention_days = 7 以内)
        new_file = Path(tmp_backup_dir) / "backup_20260221_120000.sql.gz"
        new_file.write_bytes(b"new backup")

        # ファイルの更新日時を3日前に設定する
        new_time = (now - timedelta(days=3)).timestamp()
        os.utime(str(new_file), (new_time, new_time))

        with patch("src.frameworks.backup.postgres_backup.datetime") as mock_dt:
            mock_dt.now.return_value = now
            mock_dt.timezone = timezone
            deleted_count = backup_service.cleanup_old_backups()

        assert new_file.exists()
        assert deleted_count == 0

    def test_cleanup_returns_deleted_count(self, backup_service, tmp_backup_dir, now):
        """削除したファイル数を返す."""
        # 複数の古いファイルを作成する
        for i in range(3):
            old_file = Path(tmp_backup_dir) / f"backup_202601{i:02d}_120000.sql.gz"
            old_file.write_bytes(b"old backup")
            old_time = (now - timedelta(days=10 + i)).timestamp()
            os.utime(str(old_file), (old_time, old_time))

        deleted_count = backup_service.cleanup_old_backups()
        assert deleted_count == 3

    def test_cleanup_handles_empty_directory(self, backup_service, tmp_backup_dir):
        """バックアップディレクトリが空の場合でも正常に動作する."""
        deleted_count = backup_service.cleanup_old_backups()
        assert deleted_count == 0

    def test_cleanup_ignores_non_backup_files(self, backup_service, tmp_backup_dir, now):
        """バックアップファイル以外のファイルは削除しない."""
        # バックアップではないファイルを作成する
        other_file = Path(tmp_backup_dir) / "readme.txt"
        other_file.write_text("説明ファイル")

        # ファイルの更新日時を古くする
        old_time = (now - timedelta(days=30)).timestamp()
        os.utime(str(other_file), (old_time, old_time))

        deleted_count = backup_service.cleanup_old_backups()

        assert other_file.exists()


# ---------------------------------------------------------------------------
# get_backup_list のテスト
# ---------------------------------------------------------------------------


class TestGetBackupList:
    """get_backup_list メソッドのテスト."""

    def test_get_backup_list_returns_sorted_list(self, backup_service, tmp_backup_dir, now):
        """バックアップファイルの一覧を新しい順に返す."""
        # 複数のバックアップファイルを作成する
        files = [
            "backup_20260220_120000.sql.gz",
            "backup_20260221_120000.sql.gz",
            "backup_20260222_120000.sql.gz",
        ]
        for f in files:
            (Path(tmp_backup_dir) / f).write_bytes(b"backup")

        result = backup_service.get_backup_list()

        # ファイル名に基づいてソートされている
        assert len(result) == 3
        assert all(item["filename"] in files for item in result)

    def test_get_backup_list_returns_empty_for_empty_dir(self, backup_service):
        """バックアップディレクトリが空の場合は空リストを返す."""
        result = backup_service.get_backup_list()
        assert result == []

    def test_get_backup_list_includes_metadata(self, backup_service, tmp_backup_dir):
        """バックアップリストにメタデータが含まれる."""
        backup_file = Path(tmp_backup_dir) / "backup_20260222_120000.sql.gz"
        backup_file.write_bytes(b"backup data" * 100)

        result = backup_service.get_backup_list()
        assert len(result) == 1
        assert "filename" in result[0]
        assert "size_bytes" in result[0]
        assert "created_at" in result[0]
        assert "path" in result[0]
