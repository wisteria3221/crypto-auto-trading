"""PostgreSQL バックアップサービス (タスク 23.2).

pg_dump コマンドを使用して PostgreSQL データベースのバックアップを実行し、
保持期間を超えた古いバックアップファイルを自動的に削除する。

処理フロー:
1. バックアップディレクトリを作成する (存在しない場合)
2. pg_dump で SQL ダンプを生成し、gzip で圧縮する
3. 保持期間を超えたバックアップファイルを削除する
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from src.use_cases.monitor_system import BackupResult

logger = logging.getLogger(__name__)

# バックアップファイルの拡張子パターン
_BACKUP_EXTENSION = ".sql.gz"


class PostgresBackupService:
    """PostgreSQL データベースのバックアップを管理するサービス。

    pg_dump コマンドで gzip 圧縮されたバックアップを作成し、
    保持期間を超えた古いファイルを自動的に削除する。

    Attributes:
        retention_days: バックアップファイルの保持日数 (デフォルト: 30)

    Args:
        database_url: PostgreSQL 接続 URL
        backup_dir: バックアップファイルの保存先ディレクトリ
        retention_days: バックアップファイルの保持日数 (デフォルト: 30)
    """

    def __init__(
        self,
        database_url: str,
        backup_dir: str,
        retention_days: int = 30,
    ) -> None:
        """サービスを初期化する。

        Args:
            database_url: PostgreSQL 接続 URL
            backup_dir: バックアップファイルの保存先ディレクトリ
            retention_days: バックアップファイルの保持日数 (デフォルト: 30)
        """
        self._database_url = database_url
        self._backup_dir = Path(backup_dir)
        self.retention_days = retention_days

        # バックアップディレクトリが存在しない場合は作成する
        self._backup_dir.mkdir(parents=True, exist_ok=True)

    async def run_backup(self) -> BackupResult:
        """PostgreSQL データベースのバックアップを実行する。

        pg_dump コマンドを使用して gzip 圧縮されたバックアップファイルを生成する。

        処理フロー:
        1. バックアップファイルパスを生成する
        2. pg_dump で SQL ダンプを生成する
        3. バックアップ結果を返す

        Returns:
            バックアップ実行結果 (BackupResult)
        """
        start_time = datetime.now(timezone.utc)
        timestamp_str = start_time.strftime("%Y%m%d_%H%M%S")
        backup_filename = f"backup_{timestamp_str}{_BACKUP_EXTENSION}"
        backup_path = self._backup_dir / backup_filename

        logger.info(f"PostgreSQL バックアップを開始します。出力先: {backup_path}")

        try:
            # pg_dump の接続引数を構築する
            pg_args = self._build_pg_dump_args()

            # pg_dump プロセスを起動する
            pg_dump_proc = await asyncio.create_subprocess_exec(
                *pg_args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            # pg_dump の出力を受け取る
            pg_stdout, pg_stderr = await pg_dump_proc.communicate()
            pg_returncode = pg_dump_proc.returncode

            if pg_returncode != 0:
                error_msg = pg_stderr.decode("utf-8", errors="replace").strip()
                if not error_msg:
                    error_msg = f"pg_dump が終了コード {pg_returncode} で失敗しました"
                logger.error(f"バックアップが失敗しました: {error_msg}")

                end_time = datetime.now(timezone.utc)
                duration = Decimal(str((end_time - start_time).total_seconds()))
                return BackupResult(
                    success=False,
                    backup_path=None,
                    size_bytes=0,
                    duration_seconds=duration,
                    timestamp=end_time,
                    error_message=error_msg,
                )

            # gzip 圧縮してファイルに書き込む
            gzip_proc = await asyncio.create_subprocess_exec(
                "gzip",
                "-c",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            gz_stdout, gz_stderr = await gzip_proc.communicate(input=pg_stdout)
            gzip_returncode = gzip_proc.returncode

            if gzip_returncode != 0:
                error_msg = gz_stderr.decode("utf-8", errors="replace").strip()
                if not error_msg:
                    error_msg = f"gzip が終了コード {gzip_returncode} で失敗しました"
                logger.error(f"gzip 圧縮が失敗しました: {error_msg}")

                end_time = datetime.now(timezone.utc)
                duration = Decimal(str((end_time - start_time).total_seconds()))
                return BackupResult(
                    success=False,
                    backup_path=None,
                    size_bytes=0,
                    duration_seconds=duration,
                    timestamp=end_time,
                    error_message=error_msg,
                )

            # 圧縮データをファイルに書き込む
            backup_path.write_bytes(gz_stdout)
            size_bytes = len(gz_stdout)

            end_time = datetime.now(timezone.utc)
            duration = Decimal(str((end_time - start_time).total_seconds()))

            logger.info(
                f"バックアップが完了しました。"
                f" ファイル: {backup_path},"
                f" サイズ: {size_bytes} バイト,"
                f" 所要時間: {duration} 秒"
            )

            return BackupResult(
                success=True,
                backup_path=str(backup_path),
                size_bytes=size_bytes,
                duration_seconds=duration,
                timestamp=end_time,
                error_message=None,
            )

        except Exception as exc:
            end_time = datetime.now(timezone.utc)
            duration = Decimal(str((end_time - start_time).total_seconds()))
            error_msg = str(exc)
            logger.error(f"バックアップ実行中に予期しないエラーが発生しました: {error_msg}")

            # 失敗したバックアップファイルを削除する
            if backup_path.exists():
                backup_path.unlink()

            return BackupResult(
                success=False,
                backup_path=None,
                size_bytes=0,
                duration_seconds=duration,
                timestamp=end_time,
                error_message=error_msg,
            )

    def cleanup_old_backups(self) -> int:
        """保持期間を超えた古いバックアップファイルを削除する。

        バックアップディレクトリ内の `.sql.gz` ファイルを対象に、
        最終更新日時が retention_days を超えたファイルを削除する。

        Returns:
            削除したファイル数
        """
        cutoff_time = datetime.now(timezone.utc) - timedelta(days=self.retention_days)
        deleted_count = 0

        if not self._backup_dir.exists():
            logger.warning(f"バックアップディレクトリが存在しません: {self._backup_dir}")
            return 0

        for backup_file in self._backup_dir.glob(f"*{_BACKUP_EXTENSION}"):
            try:
                # ファイルの最終更新日時を取得する
                file_mtime = datetime.fromtimestamp(
                    backup_file.stat().st_mtime, tz=timezone.utc
                )

                if file_mtime < cutoff_time:
                    backup_file.unlink()
                    deleted_count += 1
                    logger.info(
                        f"古いバックアップファイルを削除しました: {backup_file.name}"
                        f" (最終更新: {file_mtime.isoformat()})"
                    )
            except Exception as exc:
                logger.error(
                    f"バックアップファイルの削除中にエラーが発生しました:"
                    f" {backup_file.name}: {exc}"
                )

        if deleted_count > 0:
            logger.info(f"古いバックアップファイルを {deleted_count} 件削除しました。")
        else:
            logger.debug("削除対象の古いバックアップファイルはありません。")

        return deleted_count

    def get_backup_list(self) -> list[dict[str, Any]]:
        """バックアップファイルの一覧を返す。

        バックアップディレクトリ内のバックアップファイルの情報を
        新しい順 (ファイル名降順) にリストで返す。

        Returns:
            バックアップファイルの情報リスト
            各エントリには以下のキーが含まれる:
            - filename: ファイル名
            - path: ファイルの絶対パス
            - size_bytes: ファイルサイズ (バイト)
            - created_at: ファイルの作成日時 (datetime)
        """
        if not self._backup_dir.exists():
            return []

        backup_files = sorted(
            self._backup_dir.glob(f"*{_BACKUP_EXTENSION}"),
            key=lambda f: f.name,
            reverse=True,
        )

        result: list[dict[str, Any]] = []
        for backup_file in backup_files:
            try:
                stat = backup_file.stat()
                created_at = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                result.append(
                    {
                        "filename": backup_file.name,
                        "path": str(backup_file.absolute()),
                        "size_bytes": stat.st_size,
                        "created_at": created_at,
                    }
                )
            except Exception as exc:
                logger.error(
                    f"バックアップファイル情報の取得中にエラーが発生しました:"
                    f" {backup_file.name}: {exc}"
                )

        return result

    def _build_pg_dump_args(self) -> list[str]:
        """pg_dump コマンドの引数リストを構築する。

        DATABASE_URL を解析して pg_dump の接続引数を生成する。

        Returns:
            pg_dump コマンドと引数のリスト
        """
        url = self._database_url
        if url.startswith("postgresql://") or url.startswith("postgres://"):
            parsed = urlparse(url)
            args = ["pg_dump"]
            if parsed.username:
                args.extend(["-U", parsed.username])
            if parsed.hostname:
                args.extend(["-h", parsed.hostname])
            if parsed.port:
                args.extend(["-p", str(parsed.port)])
            if parsed.path and parsed.path.startswith("/"):
                args.append(parsed.path[1:])  # 先頭の "/" を除去する
            return args
        else:
            # シンプルなデータベース名として扱う
            return ["pg_dump", url]
