"""ログ保持期間管理サービスのテスト (タスク 23.3).

ログの保持期間を管理し、古いログをアーカイブまたは削除する
サービスの正常系と異常系をテストする。
"""
from __future__ import annotations

import os
import gzip
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.frameworks.logging.log_retention import LogRetentionService


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 2, 22, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def tmp_log_dir(tmp_path: Path) -> str:
    """一時ログディレクトリを作成する."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    return str(log_dir)


@pytest.fixture
def tmp_archive_dir(tmp_path: Path) -> str:
    """一時アーカイブディレクトリを作成する."""
    archive_dir = tmp_path / "archives"
    archive_dir.mkdir()
    return str(archive_dir)


@pytest.fixture
def retention_service(tmp_log_dir: str, tmp_archive_dir: str) -> LogRetentionService:
    """テスト用ログ保持期間管理サービスを生成する."""
    return LogRetentionService(
        log_dir=tmp_log_dir,
        archive_dir=tmp_archive_dir,
        retention_days=7,
        archive_before_delete=True,
    )


@pytest.fixture
def delete_only_service(tmp_log_dir: str, tmp_archive_dir: str) -> LogRetentionService:
    """アーカイブなしの削除専用サービスを生成する."""
    return LogRetentionService(
        log_dir=tmp_log_dir,
        archive_dir=tmp_archive_dir,
        retention_days=7,
        archive_before_delete=False,
    )


# ---------------------------------------------------------------------------
# LogRetentionService の初期化テスト
# ---------------------------------------------------------------------------


class TestLogRetentionServiceInit:
    """LogRetentionService の初期化テスト."""

    def test_service_is_created_with_valid_params(self, tmp_log_dir, tmp_archive_dir):
        """有効なパラメータでサービスが作成される."""
        service = LogRetentionService(
            log_dir=tmp_log_dir,
            archive_dir=tmp_archive_dir,
            retention_days=30,
        )
        assert service is not None

    def test_service_has_correct_retention_days(self, tmp_log_dir, tmp_archive_dir):
        """保持期間が正しく設定される."""
        service = LogRetentionService(
            log_dir=tmp_log_dir,
            archive_dir=tmp_archive_dir,
            retention_days=14,
        )
        assert service.retention_days == 14

    def test_service_default_archive_before_delete(self, tmp_log_dir, tmp_archive_dir):
        """デフォルトではアーカイブしてから削除する."""
        service = LogRetentionService(
            log_dir=tmp_log_dir,
            archive_dir=tmp_archive_dir,
            retention_days=7,
        )
        assert service.archive_before_delete is True

    def test_service_creates_archive_dir_if_not_exists(self, tmp_path, tmp_log_dir):
        """アーカイブディレクトリが存在しない場合は作成する."""
        new_archive_dir = str(tmp_path / "new_archive_dir")
        assert not Path(new_archive_dir).exists()
        service = LogRetentionService(
            log_dir=tmp_log_dir,
            archive_dir=new_archive_dir,
            retention_days=7,
        )
        assert Path(new_archive_dir).exists()

    def test_service_default_retention_days(self, tmp_log_dir, tmp_archive_dir):
        """デフォルト保持期間は 30 日。"""
        service = LogRetentionService(
            log_dir=tmp_log_dir,
            archive_dir=tmp_archive_dir,
        )
        assert service.retention_days == 30


# ---------------------------------------------------------------------------
# process_old_logs のテスト
# ---------------------------------------------------------------------------


class TestProcessOldLogs:
    """process_old_logs メソッドのテスト."""

    def test_process_old_logs_returns_summary(self, retention_service, tmp_log_dir, now):
        """process_old_logs は処理サマリーを返す."""
        result = retention_service.process_old_logs()
        assert isinstance(result, dict)
        assert "archived" in result
        assert "deleted" in result

    def test_process_old_logs_archives_old_files(
        self, retention_service, tmp_log_dir, tmp_archive_dir, now
    ):
        """保持期間を超えた古いログファイルをアーカイブする."""
        # 古いログファイルを作成する
        old_log = Path(tmp_log_dir) / "app.log.20260210"
        old_log.write_text("古いログデータ")

        # ファイルの更新日時を8日前に設定する
        old_time = (now - timedelta(days=8)).timestamp()
        os.utime(str(old_log), (old_time, old_time))

        result = retention_service.process_old_logs()

        # アーカイブディレクトリにファイルが存在する
        archive_files = list(Path(tmp_archive_dir).glob("*.gz"))
        assert len(archive_files) >= 1 or result["archived"] >= 1

    def test_process_old_logs_deletes_old_files_without_archive(
        self, delete_only_service, tmp_log_dir, now
    ):
        """archive_before_delete=False の場合は直接削除する."""
        # 古いログファイルを作成する
        old_log = Path(tmp_log_dir) / "app.log.20260210"
        old_log.write_text("古いログデータ")

        # ファイルの更新日時を8日前に設定する
        old_time = (now - timedelta(days=8)).timestamp()
        os.utime(str(old_log), (old_time, old_time))

        result = delete_only_service.process_old_logs()

        # 元のファイルは削除されている
        assert not old_log.exists()
        assert result["deleted"] >= 1

    def test_process_old_logs_keeps_recent_files(
        self, retention_service, tmp_log_dir, now
    ):
        """保持期間内の新しいログファイルは削除しない."""
        # 新しいログファイルを作成する
        new_log = Path(tmp_log_dir) / "app.log.20260221"
        new_log.write_text("新しいログデータ")

        # ファイルの更新日時を3日前に設定する
        new_time = (now - timedelta(days=3)).timestamp()
        os.utime(str(new_log), (new_time, new_time))

        retention_service.process_old_logs()

        # 新しいファイルは残っている
        assert new_log.exists()

    def test_process_old_logs_handles_empty_directory(self, retention_service):
        """ログディレクトリが空の場合でも正常に動作する."""
        result = retention_service.process_old_logs()
        assert result["archived"] == 0
        assert result["deleted"] == 0

    def test_process_old_logs_returns_correct_counts(
        self, delete_only_service, tmp_log_dir, now
    ):
        """削除件数が正しく返される."""
        # 3 つの古いログファイルを作成する
        for i in range(3):
            old_log = Path(tmp_log_dir) / f"app.log.202601{i+1:02d}"
            old_log.write_text(f"古いログ {i}")
            old_time = (now - timedelta(days=10 + i)).timestamp()
            os.utime(str(old_log), (old_time, old_time))

        result = delete_only_service.process_old_logs()
        assert result["deleted"] == 3


# ---------------------------------------------------------------------------
# archive_log_file のテスト
# ---------------------------------------------------------------------------


class TestArchiveLogFile:
    """archive_log_file メソッドのテスト."""

    def test_archive_creates_gz_file(self, retention_service, tmp_log_dir, tmp_archive_dir):
        """archive_log_file は .gz ファイルを作成する."""
        log_file = Path(tmp_log_dir) / "app.log.20260210"
        log_file.write_text("ログデータ" * 100)

        success = retention_service.archive_log_file(str(log_file))

        assert success is True
        archive_files = list(Path(tmp_archive_dir).glob("*.gz"))
        assert len(archive_files) == 1

    def test_archive_removes_original_file(self, retention_service, tmp_log_dir, tmp_archive_dir):
        """archive_log_file はアーカイブ後に元ファイルを削除する."""
        log_file = Path(tmp_log_dir) / "app.log.20260210"
        log_file.write_text("ログデータ")

        retention_service.archive_log_file(str(log_file))

        assert not log_file.exists()

    def test_archive_creates_valid_gzip_content(
        self, retention_service, tmp_log_dir, tmp_archive_dir
    ):
        """アーカイブファイルは有効な gzip 形式である."""
        original_content = "これはテストログデータです。\n" * 10
        log_file = Path(tmp_log_dir) / "app.log.20260210"
        log_file.write_text(original_content)

        retention_service.archive_log_file(str(log_file))

        archive_files = list(Path(tmp_archive_dir).glob("*.gz"))
        assert len(archive_files) == 1

        # gzip ファイルを解凍して内容を確認する
        with gzip.open(str(archive_files[0]), "rt", encoding="utf-8") as f:
            content = f.read()
        assert content == original_content

    def test_archive_handles_nonexistent_file(self, retention_service):
        """存在しないファイルのアーカイブは False を返す."""
        result = retention_service.archive_log_file("/nonexistent/path/log.txt")
        assert result is False

    def test_archive_preserves_filename_in_archive(
        self, retention_service, tmp_log_dir, tmp_archive_dir
    ):
        """アーカイブファイルには元のファイル名が含まれる."""
        log_file = Path(tmp_log_dir) / "app.log.20260210"
        log_file.write_text("ログデータ")

        retention_service.archive_log_file(str(log_file))

        archive_files = list(Path(tmp_archive_dir).glob("*.gz"))
        assert len(archive_files) == 1
        # ファイル名に元のログファイル名が含まれる
        assert "app.log.20260210" in archive_files[0].name


# ---------------------------------------------------------------------------
# get_log_statistics のテスト
# ---------------------------------------------------------------------------


class TestGetLogStatistics:
    """get_log_statistics メソッドのテスト."""

    def test_get_statistics_returns_dict(self, retention_service, tmp_log_dir):
        """統計情報を辞書で返す."""
        result = retention_service.get_log_statistics()
        assert isinstance(result, dict)

    def test_get_statistics_includes_total_files(self, retention_service, tmp_log_dir):
        """統計情報にファイル総数が含まれる."""
        # ログファイルを作成する
        (Path(tmp_log_dir) / "app.log").write_text("ログ")
        (Path(tmp_log_dir) / "app.log.1").write_text("ログ")

        result = retention_service.get_log_statistics()
        assert "total_files" in result
        assert result["total_files"] >= 2

    def test_get_statistics_includes_total_size(self, retention_service, tmp_log_dir):
        """統計情報に合計サイズが含まれる."""
        log_file = Path(tmp_log_dir) / "app.log"
        log_file.write_text("ログデータ" * 100)

        result = retention_service.get_log_statistics()
        assert "total_size_bytes" in result
        assert result["total_size_bytes"] > 0

    def test_get_statistics_includes_oldest_file(self, retention_service, tmp_log_dir, now):
        """統計情報に最古のファイル情報が含まれる."""
        log_file = Path(tmp_log_dir) / "app.log.old"
        log_file.write_text("古いログ")
        old_time = (now - timedelta(days=20)).timestamp()
        os.utime(str(log_file), (old_time, old_time))

        result = retention_service.get_log_statistics()
        assert "oldest_file" in result

    def test_get_statistics_empty_dir_returns_zeros(self, retention_service):
        """空のディレクトリは 0 を返す."""
        result = retention_service.get_log_statistics()
        assert result["total_files"] == 0
        assert result["total_size_bytes"] == 0
