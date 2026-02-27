"""ログ保持期間管理サービス (タスク 23.3).

ログファイルの保持期間を管理し、古いログをアーカイブまたは削除する。

処理フロー:
1. ログディレクトリ内のファイルをスキャンする
2. 保持期間を超えたファイルを特定する
3. archive_before_delete=True の場合: gzip 圧縮してアーカイブする
4. archive_before_delete=False の場合: 直接削除する
"""
from __future__ import annotations

import gzip
import logging
import shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class LogRetentionService:
    """ログファイルの保持期間を管理するサービス。

    ログディレクトリ内のファイルをスキャンして、保持期間を超えたファイルを
    gzip 圧縮してアーカイブするか、直接削除する。

    Attributes:
        retention_days: ログファイルの保持日数 (デフォルト: 30)
        archive_before_delete: 削除前にアーカイブするかどうか (デフォルト: True)

    Args:
        log_dir: ログファイルの保存先ディレクトリ
        archive_dir: アーカイブファイルの保存先ディレクトリ
        retention_days: ログファイルの保持日数 (デフォルト: 30)
        archive_before_delete: 削除前にアーカイブするかどうか (デフォルト: True)
    """

    def __init__(
        self,
        log_dir: str,
        archive_dir: str,
        retention_days: int = 30,
        archive_before_delete: bool = True,
    ) -> None:
        """サービスを初期化する。

        Args:
            log_dir: ログファイルの保存先ディレクトリ
            archive_dir: アーカイブファイルの保存先ディレクトリ
            retention_days: ログファイルの保持日数 (デフォルト: 30)
            archive_before_delete: 削除前にアーカイブするかどうか (デフォルト: True)
        """
        self._log_dir = Path(log_dir)
        self._archive_dir = Path(archive_dir)
        self.retention_days = retention_days
        self.archive_before_delete = archive_before_delete

        # アーカイブディレクトリが存在しない場合は作成する
        self._archive_dir.mkdir(parents=True, exist_ok=True)

    def process_old_logs(self) -> dict[str, int]:
        """保持期間を超えた古いログファイルを処理する。

        archive_before_delete が True の場合はアーカイブし、
        False の場合は直接削除する。

        Returns:
            処理サマリー辞書:
            - archived: アーカイブしたファイル数
            - deleted: 削除したファイル数
        """
        cutoff_time = datetime.now(timezone.utc) - timedelta(days=self.retention_days)
        archived_count = 0
        deleted_count = 0

        if not self._log_dir.exists():
            logger.warning(f"ログディレクトリが存在しません: {self._log_dir}")
            return {"archived": 0, "deleted": 0}

        for log_file in self._log_dir.iterdir():
            if not log_file.is_file():
                continue

            try:
                file_mtime = datetime.fromtimestamp(
                    log_file.stat().st_mtime, tz=timezone.utc
                )

                if file_mtime >= cutoff_time:
                    # 保持期間内のファイルはスキップする
                    continue

                if self.archive_before_delete:
                    # アーカイブしてから削除する
                    success = self.archive_log_file(str(log_file))
                    if success:
                        archived_count += 1
                        logger.info(f"ログファイルをアーカイブしました: {log_file.name}")
                    else:
                        logger.warning(
                            f"ログファイルのアーカイブに失敗しました: {log_file.name}"
                        )
                else:
                    # 直接削除する
                    log_file.unlink()
                    deleted_count += 1
                    logger.info(f"古いログファイルを削除しました: {log_file.name}")

            except Exception as exc:
                logger.error(
                    f"ログファイルの処理中にエラーが発生しました:"
                    f" {log_file.name}: {exc}"
                )

        if archived_count > 0 or deleted_count > 0:
            logger.info(
                f"ログファイルの処理が完了しました。"
                f" アーカイブ: {archived_count} 件, 削除: {deleted_count} 件"
            )
        else:
            logger.debug("処理対象の古いログファイルはありません。")

        return {"archived": archived_count, "deleted": deleted_count}

    def archive_log_file(self, file_path: str) -> bool:
        """ログファイルを gzip 圧縮してアーカイブディレクトリに移動する。

        アーカイブが成功した場合は元のファイルを削除する。

        Args:
            file_path: アーカイブ対象のログファイルパス

        Returns:
            アーカイブが成功した場合は True、失敗した場合は False
        """
        source_path = Path(file_path)

        if not source_path.exists():
            logger.error(f"アーカイブ対象のファイルが存在しません: {file_path}")
            return False

        # アーカイブファイルのパスを生成する (元のファイル名 + .gz)
        archive_filename = f"{source_path.name}.gz"
        archive_path = self._archive_dir / archive_filename

        try:
            # gzip 圧縮してアーカイブディレクトリに書き込む
            with source_path.open("rb") as f_in:
                with gzip.open(str(archive_path), "wb") as f_out:
                    shutil.copyfileobj(f_in, f_out)

            # 元のファイルを削除する
            source_path.unlink()

            logger.debug(f"アーカイブ完了: {source_path.name} -> {archive_path.name}")
            return True

        except Exception as exc:
            logger.error(
                f"ログファイルのアーカイブ中にエラーが発生しました:"
                f" {source_path.name}: {exc}"
            )
            # アーカイブファイルが作成されていた場合は削除する
            if archive_path.exists():
                archive_path.unlink()
            return False

    def get_log_statistics(self) -> dict[str, Any]:
        """ログファイルの統計情報を返す。

        ログディレクトリ内のファイルの総数、合計サイズ、
        最古のファイル情報などを返す。

        Returns:
            統計情報辞書:
            - total_files: ファイル総数
            - total_size_bytes: 合計サイズ (バイト)
            - oldest_file: 最古のファイル名 (ファイルが存在しない場合は None)
            - oldest_file_date: 最古のファイルの更新日時 (ファイルが存在しない場合は None)
        """
        if not self._log_dir.exists():
            return {
                "total_files": 0,
                "total_size_bytes": 0,
                "oldest_file": None,
                "oldest_file_date": None,
            }

        total_files = 0
        total_size_bytes = 0
        oldest_mtime: Optional[datetime] = None
        oldest_filename: Optional[str] = None

        for log_file in self._log_dir.iterdir():
            if not log_file.is_file():
                continue

            try:
                stat = log_file.stat()
                total_files += 1
                total_size_bytes += stat.st_size

                file_mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                if oldest_mtime is None or file_mtime < oldest_mtime:
                    oldest_mtime = file_mtime
                    oldest_filename = log_file.name

            except Exception as exc:
                logger.error(
                    f"ログファイル情報の取得中にエラーが発生しました:"
                    f" {log_file.name}: {exc}"
                )

        return {
            "total_files": total_files,
            "total_size_bytes": total_size_bytes,
            "oldest_file": oldest_filename,
            "oldest_file_date": oldest_mtime,
        }
