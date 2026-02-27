"""
Alembic マイグレーション環境設定。

asyncpg (PostgreSQL非同期ドライバ) を使用した非同期マイグレーションに対応。
データベース接続URLは src/config/settings.py の Settings クラスから動的に取得する。
"""

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config, create_async_engine

# プロジェクトルートを sys.path に追加し、src モジュールをインポート可能にする
project_root = str(Path(__file__).resolve().parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.config.settings import Settings

# Alembic Config オブジェクト（alembic.ini の値にアクセス可能）
config = context.config

# Python ロギング設定
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# マイグレーション対象の MetaData
# 将来的にモデルの MetaData をここに設定する
# from src.frameworks.database.models import Base
# target_metadata = Base.metadata
target_metadata = None


def _get_database_url() -> str:
    """Settings から DATABASE_URL を取得し、postgresql+asyncpg:// 形式に変換する。

    Settings.database_url は以下のいずれかの形式を想定:
      - postgresql://user:pass@host:port/dbname
      - postgresql+asyncpg://user:pass@host:port/dbname
      - postgres://user:pass@host:port/dbname

    Returns:
        postgresql+asyncpg:// 形式の接続URL文字列。
    """
    settings = Settings()
    url = settings.database_url

    # postgres:// -> postgresql:// への変換（Heroku等の互換性）
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    # postgresql:// -> postgresql+asyncpg:// への変換
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    return url


def run_migrations_offline() -> None:
    """オフラインモードでマイグレーションを実行する。

    データベースに接続せず、SQL文のみを生成する。
    URL を直接設定して context を構成する。
    """
    url = _get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """同期コネクション上でマイグレーションを実行するヘルパー関数。"""
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """非同期エンジンを使用してマイグレーションを実行する。

    asyncpg ドライバによる非同期接続を確立し、
    同期コールバック内でマイグレーションを実行する。
    """
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = _get_database_url()

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """オンラインモードでマイグレーションを実行する。

    asyncpg を使用した非同期エンジンでデータベースに接続し、
    マイグレーションを実行する。
    """
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
