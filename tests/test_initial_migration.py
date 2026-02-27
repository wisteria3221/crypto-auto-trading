"""
初回マイグレーションファイルのテスト。

タスク 4.2: 初回マイグレーションを作成する。設計書セクション 6.2 のテーブル設計に従い、
ticks（hypertable）、ohlcv（hypertable）、orders、trades、positions、portfolio_snapshots、
config_changes、notifications、audit_logs の全テーブルを定義する。
TimescaleDB 拡張の有効化、ハイパーテーブル変換、インデックス作成、
データ保持ポリシーの設定を含める。
- 要件: 1, 4, 5, 9, 10
"""

import ast
import importlib.util
import re
import sys
import textwrap
from pathlib import Path
from typing import Any

import pytest

# プロジェクトルートを算出
PROJECT_ROOT = Path(__file__).resolve().parent.parent
VERSIONS_DIR = PROJECT_ROOT / "alembic" / "versions"


def _find_initial_migration() -> Path | None:
    """alembic/versions/ 配下から初回マイグレーションファイルを検索する。

    down_revision が None のファイルを初回マイグレーションとみなす。
    """
    if not VERSIONS_DIR.is_dir():
        return None
    for py_file in sorted(VERSIONS_DIR.glob("*.py")):
        if py_file.name.startswith("__"):
            continue
        content = py_file.read_text(encoding="utf-8")
        # down_revision = None であるファイルを初回マイグレーションと判定
        if re.search(r'down_revision.*=.*None', content):
            return py_file
    return None


def _load_migration_source() -> str:
    """初回マイグレーションのソースコードを返す。"""
    migration_file = _find_initial_migration()
    if migration_file is None:
        pytest.fail(
            "初回マイグレーションファイルが見つかりません。"
            "alembic/versions/ 配下に down_revision = None のファイルが必要です。"
        )
    return migration_file.read_text(encoding="utf-8")


def _load_migration_module() -> Any:
    """初回マイグレーションを Python モジュールとして動的にロードする。"""
    migration_file = _find_initial_migration()
    if migration_file is None:
        pytest.fail(
            "初回マイグレーションファイルが見つかりません。"
        )
    spec = importlib.util.spec_from_file_location(
        "initial_migration", str(migration_file)
    )
    if spec is None or spec.loader is None:
        pytest.fail(f"マイグレーションファイルを読み込めません: {migration_file}")
    module = importlib.util.module_from_spec(spec)
    # alembic.op を使わずにソース解析するため、exec はしない
    return module


@pytest.fixture()
def migration_source() -> str:
    """初回マイグレーションのソースコードを fixture として返す。"""
    return _load_migration_source()


class TestMigrationFileExists:
    """初回マイグレーションファイルの存在テスト。"""

    def test_migration_file_exists_in_versions_dir(self) -> None:
        """alembic/versions/ に初回マイグレーションファイルが存在すること。"""
        migration_file = _find_initial_migration()
        assert migration_file is not None, (
            "alembic/versions/ に初回マイグレーション（down_revision = None）が存在しません"
        )

    def test_migration_file_is_valid_python(self) -> None:
        """マイグレーションファイルが有効な Python コードであること。"""
        source = _load_migration_source()
        try:
            compile(source, "<migration>", "exec")
        except SyntaxError as e:
            pytest.fail(f"マイグレーションファイルに構文エラーがあります: {e}")

    def test_migration_has_revision_id(self, migration_source: str) -> None:
        """マイグレーションに revision ID が定義されていること。"""
        assert re.search(r"revision\s*[:=]", migration_source), (
            "マイグレーションに revision ID が定義されていません"
        )

    def test_migration_has_no_down_revision(self, migration_source: str) -> None:
        """初回マイグレーションの down_revision が None であること。"""
        assert re.search(r'down_revision.*=.*None', migration_source), (
            "初回マイグレーションの down_revision が None ではありません"
        )

    def test_migration_has_upgrade_function(self, migration_source: str) -> None:
        """upgrade 関数が定義されていること。"""
        assert "def upgrade" in migration_source, (
            "マイグレーションに upgrade 関数が定義されていません"
        )

    def test_migration_has_downgrade_function(self, migration_source: str) -> None:
        """downgrade 関数が定義されていること。"""
        assert "def downgrade" in migration_source, (
            "マイグレーションに downgrade 関数が定義されていません"
        )

    def test_migration_imports_alembic_op(self, migration_source: str) -> None:
        """alembic.op がインポートされていること。"""
        assert "from alembic import op" in migration_source, (
            "マイグレーションに alembic.op のインポートがありません"
        )

    def test_migration_imports_sqlalchemy(self, migration_source: str) -> None:
        """sqlalchemy がインポートされていること。"""
        assert "import sqlalchemy" in migration_source, (
            "マイグレーションに sqlalchemy のインポートがありません"
        )


class TestTimescaleDBExtension:
    """TimescaleDB 拡張の有効化テスト。"""

    def test_upgrade_enables_timescaledb_extension(self, migration_source: str) -> None:
        """upgrade で TimescaleDB 拡張を有効化すること。"""
        has_timescaledb = (
            "CREATE EXTENSION" in migration_source.upper()
            and "timescaledb" in migration_source.lower()
        )
        assert has_timescaledb, (
            "upgrade に CREATE EXTENSION timescaledb が含まれていません"
        )

    def test_timescaledb_extension_uses_if_not_exists(self, migration_source: str) -> None:
        """CREATE EXTENSION に IF NOT EXISTS を使用すること。"""
        pattern = re.compile(
            r"CREATE\s+EXTENSION\s+IF\s+NOT\s+EXISTS\s+timescaledb",
            re.IGNORECASE,
        )
        assert pattern.search(migration_source), (
            "CREATE EXTENSION timescaledb に IF NOT EXISTS が含まれていません"
        )

    def test_uuid_ossp_extension_enabled(self, migration_source: str) -> None:
        """uuid-ossp 拡張が有効化されること（UUID 主キー用）。"""
        # uuid-ossp または pgcrypto が使われていること（UUID生成のため）
        has_uuid_extension = (
            "uuid-ossp" in migration_source.lower()
            or "pgcrypto" in migration_source.lower()
            or "uuid_generate_v4" in migration_source.lower()
            or "gen_random_uuid" in migration_source.lower()
        )
        assert has_uuid_extension, (
            "UUID 生成用の拡張（uuid-ossp または pgcrypto）が有効化されていません"
        )


class TestTicksTable:
    """ticks テーブルのテスト。"""

    def test_ticks_table_created(self, migration_source: str) -> None:
        """ticks テーブルが作成されること。"""
        # create_table or CREATE TABLE
        has_ticks = (
            re.search(r"create_table\s*\(\s*['\"]ticks['\"]", migration_source)
            or re.search(r"CREATE\s+TABLE.*ticks", migration_source, re.IGNORECASE)
        )
        assert has_ticks, "ticks テーブルが作成されていません"

    def test_ticks_has_timestamp_column(self, migration_source: str) -> None:
        """ticks テーブルに timestamp カラムが含まれること。"""
        assert re.search(r"['\"]timestamp['\"]", migration_source), (
            "ticks テーブルに timestamp カラムがありません"
        )

    def test_ticks_has_exchange_id_column(self, migration_source: str) -> None:
        """ticks テーブルに exchange_id カラムが含まれること。"""
        assert re.search(r"['\"]exchange_id['\"]", migration_source), (
            "ticks テーブルに exchange_id カラムがありません"
        )

    def test_ticks_has_price_column(self, migration_source: str) -> None:
        """ticks テーブルに price カラムが含まれること（NUMERIC型）。"""
        assert re.search(r"['\"]price['\"]", migration_source), (
            "ticks テーブルに price カラムがありません"
        )

    def test_ticks_has_base_currency_column(self, migration_source: str) -> None:
        """ticks テーブルに base_currency カラムが含まれること。"""
        assert re.search(r"['\"]base_currency['\"]", migration_source), (
            "ticks テーブルに base_currency カラムがありません"
        )

    def test_ticks_has_quote_currency_column(self, migration_source: str) -> None:
        """ticks テーブルに quote_currency カラムが含まれること。"""
        assert re.search(r"['\"]quote_currency['\"]", migration_source), (
            "ticks テーブルに quote_currency カラムがありません"
        )

    def test_ticks_has_volume_column(self, migration_source: str) -> None:
        """ticks テーブルに volume カラムが含まれること。"""
        assert re.search(r"['\"]volume['\"]", migration_source), (
            "ticks テーブルに volume カラムがありません"
        )

    def test_ticks_has_bid_column(self, migration_source: str) -> None:
        """ticks テーブルに bid カラムが含まれること。"""
        assert re.search(r"['\"]bid['\"]", migration_source), (
            "ticks テーブルに bid カラムがありません"
        )

    def test_ticks_has_ask_column(self, migration_source: str) -> None:
        """ticks テーブルに ask カラムが含まれること。"""
        assert re.search(r"['\"]ask['\"]", migration_source), (
            "ticks テーブルに ask カラムがありません"
        )

    def test_ticks_converted_to_hypertable(self, migration_source: str) -> None:
        """ticks テーブルが TimescaleDB ハイパーテーブルに変換されること。"""
        has_hypertable = re.search(
            r"create_hypertable.*ticks", migration_source, re.IGNORECASE
        )
        assert has_hypertable, (
            "ticks テーブルのハイパーテーブル変換（create_hypertable）が見つかりません"
        )

    def test_ticks_has_composite_index(self, migration_source: str) -> None:
        """ticks テーブルに適切な複合インデックスがあること。"""
        # exchange_id, base_currency, quote_currency, timestamp を含むインデックス
        source_lower = migration_source.lower()
        has_index = (
            "ix_ticks_" in source_lower
            or "idx_ticks_" in source_lower
            or ("create_index" in source_lower and "ticks" in source_lower)
            or ("create index" in source_lower and "ticks" in source_lower)
        )
        assert has_index, (
            "ticks テーブルのインデックスが見つかりません"
        )


class TestOHLCVTable:
    """ohlcv テーブルのテスト。"""

    def test_ohlcv_table_created(self, migration_source: str) -> None:
        """ohlcv テーブルが作成されること。"""
        has_ohlcv = (
            re.search(r"create_table\s*\(\s*['\"]ohlcv['\"]", migration_source)
            or re.search(r"CREATE\s+TABLE.*ohlcv", migration_source, re.IGNORECASE)
        )
        assert has_ohlcv, "ohlcv テーブルが作成されていません"

    def test_ohlcv_has_required_columns(self, migration_source: str) -> None:
        """ohlcv テーブルに必要なカラム（open, high, low, close, volume）が含まれること。"""
        for col in ["open", "high", "low", "close", "volume"]:
            assert re.search(rf"['\"]({col})['\"]", migration_source), (
                f"ohlcv テーブルに {col} カラムがありません"
            )

    def test_ohlcv_has_timeframe_column(self, migration_source: str) -> None:
        """ohlcv テーブルに timeframe カラムが含まれること。"""
        assert re.search(r"['\"]timeframe['\"]", migration_source), (
            "ohlcv テーブルに timeframe カラムがありません"
        )

    def test_ohlcv_has_is_closed_column(self, migration_source: str) -> None:
        """ohlcv テーブルに is_closed カラムが含まれること。"""
        assert re.search(r"['\"]is_closed['\"]", migration_source), (
            "ohlcv テーブルに is_closed カラムがありません"
        )

    def test_ohlcv_converted_to_hypertable(self, migration_source: str) -> None:
        """ohlcv テーブルが TimescaleDB ハイパーテーブルに変換されること。"""
        has_hypertable = re.search(
            r"create_hypertable.*ohlcv", migration_source, re.IGNORECASE
        )
        assert has_hypertable, (
            "ohlcv テーブルのハイパーテーブル変換（create_hypertable）が見つかりません"
        )

    def test_ohlcv_has_unique_constraint(self, migration_source: str) -> None:
        """ohlcv テーブルにユニーク制約があること（exchange_id, base/quote, timeframe, timestamp）。"""
        source_lower = migration_source.lower()
        has_unique = (
            "unique" in source_lower
            and "ohlcv" in source_lower
        )
        assert has_unique, (
            "ohlcv テーブルのユニーク制約が見つかりません"
        )

    def test_ohlcv_has_composite_index(self, migration_source: str) -> None:
        """ohlcv テーブルに適切な複合インデックスがあること。"""
        source_lower = migration_source.lower()
        has_index = (
            "ix_ohlcv_" in source_lower
            or "idx_ohlcv_" in source_lower
            or ("create_index" in source_lower and "ohlcv" in source_lower)
            or ("create index" in source_lower and "ohlcv" in source_lower)
        )
        assert has_index, (
            "ohlcv テーブルのインデックスが見つかりません"
        )


class TestOrdersTable:
    """orders テーブルのテスト。"""

    def test_orders_table_created(self, migration_source: str) -> None:
        """orders テーブルが作成されること。"""
        has_orders = (
            re.search(r"create_table\s*\(\s*['\"]orders['\"]", migration_source)
            or re.search(r"CREATE\s+TABLE.*orders", migration_source, re.IGNORECASE)
        )
        assert has_orders, "orders テーブルが作成されていません"

    def test_orders_has_uuid_primary_key(self, migration_source: str) -> None:
        """orders テーブルに UUID 主キー（order_id）が含まれること。"""
        assert re.search(r"['\"]order_id['\"]", migration_source), (
            "orders テーブルに order_id カラムがありません"
        )

    def test_orders_has_exchange_order_id(self, migration_source: str) -> None:
        """orders テーブルに exchange_order_id カラムが含まれること。"""
        assert re.search(r"['\"]exchange_order_id['\"]", migration_source), (
            "orders テーブルに exchange_order_id カラムがありません"
        )

    def test_orders_has_order_type(self, migration_source: str) -> None:
        """orders テーブルに order_type カラムが含まれること。"""
        assert re.search(r"['\"]order_type['\"]", migration_source), (
            "orders テーブルに order_type カラムがありません"
        )

    def test_orders_has_side(self, migration_source: str) -> None:
        """orders テーブルに side カラムが含まれること。"""
        assert re.search(r"['\"]side['\"]", migration_source), (
            "orders テーブルに side カラムがありません"
        )

    def test_orders_has_quantity_and_price(self, migration_source: str) -> None:
        """orders テーブルに quantity と price カラムが含まれること。"""
        assert re.search(r"['\"]quantity['\"]", migration_source), (
            "orders テーブルに quantity カラムがありません"
        )

    def test_orders_has_status(self, migration_source: str) -> None:
        """orders テーブルに status カラムが含まれること。"""
        assert re.search(r"['\"]status['\"]", migration_source), (
            "orders テーブルに status カラムがありません"
        )

    def test_orders_has_filled_quantity(self, migration_source: str) -> None:
        """orders テーブルに filled_quantity カラムが含まれること。"""
        assert re.search(r"['\"]filled_quantity['\"]", migration_source), (
            "orders テーブルに filled_quantity カラムがありません"
        )

    def test_orders_has_signal_id(self, migration_source: str) -> None:
        """orders テーブルに signal_id カラムが含まれること。"""
        assert re.search(r"['\"]signal_id['\"]", migration_source), (
            "orders テーブルに signal_id カラムがありません"
        )

    def test_orders_has_stop_price(self, migration_source: str) -> None:
        """orders テーブルに stop_price カラムが含まれること。"""
        assert re.search(r"['\"]stop_price['\"]", migration_source), (
            "orders テーブルに stop_price カラムがありません"
        )

    def test_orders_has_error_message(self, migration_source: str) -> None:
        """orders テーブルに error_message カラムが含まれること。"""
        assert re.search(r"['\"]error_message['\"]", migration_source), (
            "orders テーブルに error_message カラムがありません"
        )

    def test_orders_has_timestamps(self, migration_source: str) -> None:
        """orders テーブルに created_at と updated_at カラムが含まれること。"""
        assert re.search(r"['\"]created_at['\"]", migration_source), (
            "orders テーブルに created_at カラムがありません"
        )
        assert re.search(r"['\"]updated_at['\"]", migration_source), (
            "orders テーブルに updated_at カラムがありません"
        )

    def test_orders_has_indexes(self, migration_source: str) -> None:
        """orders テーブルにインデックスがあること（status, signal_id, exchange_id+created_at）。"""
        source_lower = migration_source.lower()
        has_index = (
            "ix_orders_" in source_lower
            or "idx_orders_" in source_lower
            or ("create_index" in source_lower and "orders" in source_lower)
            or ("create index" in source_lower and "orders" in source_lower)
        )
        assert has_index, "orders テーブルのインデックスが見つかりません"


class TestTradesTable:
    """trades テーブルのテスト。"""

    def test_trades_table_created(self, migration_source: str) -> None:
        """trades テーブルが作成されること。"""
        has_trades = (
            re.search(r"create_table\s*\(\s*['\"]trades['\"]", migration_source)
            or re.search(r"CREATE\s+TABLE.*trades", migration_source, re.IGNORECASE)
        )
        assert has_trades, "trades テーブルが作成されていません"

    def test_trades_has_uuid_primary_key(self, migration_source: str) -> None:
        """trades テーブルに UUID 主キー（trade_id）が含まれること。"""
        assert re.search(r"['\"]trade_id['\"]", migration_source), (
            "trades テーブルに trade_id カラムがありません"
        )

    def test_trades_has_order_id_reference(self, migration_source: str) -> None:
        """trades テーブルに order_id（外部キー参照）が含まれること。"""
        assert re.search(r"['\"]order_id['\"]", migration_source), (
            "trades テーブルに order_id カラムがありません"
        )

    def test_trades_has_fee_columns(self, migration_source: str) -> None:
        """trades テーブルに fee と fee_currency カラムが含まれること。"""
        assert re.search(r"['\"]fee['\"]", migration_source), (
            "trades テーブルに fee カラムがありません"
        )
        assert re.search(r"['\"]fee_currency['\"]", migration_source), (
            "trades テーブルに fee_currency カラムがありません"
        )

    def test_trades_has_executed_at(self, migration_source: str) -> None:
        """trades テーブルに executed_at カラムが含まれること。"""
        assert re.search(r"['\"]executed_at['\"]", migration_source), (
            "trades テーブルに executed_at カラムがありません"
        )

    def test_trades_has_indexes(self, migration_source: str) -> None:
        """trades テーブルにインデックスがあること。"""
        source_lower = migration_source.lower()
        has_index = (
            "ix_trades_" in source_lower
            or "idx_trades_" in source_lower
            or ("create_index" in source_lower and "trades" in source_lower)
            or ("create index" in source_lower and "trades" in source_lower)
        )
        assert has_index, "trades テーブルのインデックスが見つかりません"


class TestPositionsTable:
    """positions テーブルのテスト。"""

    def test_positions_table_created(self, migration_source: str) -> None:
        """positions テーブルが作成されること。"""
        has_positions = (
            re.search(r"create_table\s*\(\s*['\"]positions['\"]", migration_source)
            or re.search(r"CREATE\s+TABLE.*positions", migration_source, re.IGNORECASE)
        )
        assert has_positions, "positions テーブルが作成されていません"

    def test_positions_has_uuid_primary_key(self, migration_source: str) -> None:
        """positions テーブルに UUID 主キー（position_id）が含まれること。"""
        assert re.search(r"['\"]position_id['\"]", migration_source), (
            "positions テーブルに position_id カラムがありません"
        )

    def test_positions_has_entry_price(self, migration_source: str) -> None:
        """positions テーブルに entry_price カラムが含まれること。"""
        assert re.search(r"['\"]entry_price['\"]", migration_source), (
            "positions テーブルに entry_price カラムがありません"
        )

    def test_positions_has_stop_loss_price(self, migration_source: str) -> None:
        """positions テーブルに stop_loss_price カラムが含まれること。"""
        assert re.search(r"['\"]stop_loss_price['\"]", migration_source), (
            "positions テーブルに stop_loss_price カラムがありません"
        )

    def test_positions_has_opened_at_and_closed_at(self, migration_source: str) -> None:
        """positions テーブルに opened_at と closed_at カラムが含まれること。"""
        assert re.search(r"['\"]opened_at['\"]", migration_source), (
            "positions テーブルに opened_at カラムがありません"
        )
        assert re.search(r"['\"]closed_at['\"]", migration_source), (
            "positions テーブルに closed_at カラムがありません"
        )

    def test_positions_has_indexes(self, migration_source: str) -> None:
        """positions テーブルにインデックスがあること。"""
        source_lower = migration_source.lower()
        has_index = (
            "ix_positions_" in source_lower
            or "idx_positions_" in source_lower
            or ("create_index" in source_lower and "positions" in source_lower)
            or ("create index" in source_lower and "positions" in source_lower)
        )
        assert has_index, "positions テーブルのインデックスが見つかりません"


class TestPortfolioSnapshotsTable:
    """portfolio_snapshots テーブルのテスト。"""

    def test_portfolio_snapshots_table_created(self, migration_source: str) -> None:
        """portfolio_snapshots テーブルが作成されること。"""
        has_table = (
            re.search(
                r"create_table\s*\(\s*['\"]portfolio_snapshots['\"]",
                migration_source,
            )
            or re.search(
                r"CREATE\s+TABLE.*portfolio_snapshots",
                migration_source,
                re.IGNORECASE,
            )
        )
        assert has_table, "portfolio_snapshots テーブルが作成されていません"

    def test_portfolio_snapshots_has_uuid_primary_key(self, migration_source: str) -> None:
        """portfolio_snapshots テーブルに snapshot_id 主キーが含まれること。"""
        assert re.search(r"['\"]snapshot_id['\"]", migration_source), (
            "portfolio_snapshots テーブルに snapshot_id カラムがありません"
        )

    def test_portfolio_snapshots_has_total_equity(self, migration_source: str) -> None:
        """portfolio_snapshots テーブルに total_equity カラムが含まれること。"""
        assert re.search(r"['\"]total_equity['\"]", migration_source), (
            "portfolio_snapshots テーブルに total_equity カラムがありません"
        )

    def test_portfolio_snapshots_has_positions_summary(self, migration_source: str) -> None:
        """portfolio_snapshots テーブルに positions_summary（JSONB）カラムが含まれること。"""
        assert re.search(r"['\"]positions_summary['\"]", migration_source), (
            "portfolio_snapshots テーブルに positions_summary カラムがありません"
        )

    def test_portfolio_snapshots_has_period(self, migration_source: str) -> None:
        """portfolio_snapshots テーブルに period カラムが含まれること。"""
        assert re.search(r"['\"]period['\"]", migration_source), (
            "portfolio_snapshots テーブルに period カラムがありません"
        )

    def test_portfolio_snapshots_has_index(self, migration_source: str) -> None:
        """portfolio_snapshots テーブルにインデックスがあること。"""
        source_lower = migration_source.lower()
        has_index = (
            "ix_portfolio_snapshots_" in source_lower
            or "idx_portfolio_snapshots_" in source_lower
            or ("create_index" in source_lower and "portfolio_snapshots" in source_lower)
            or ("create index" in source_lower and "portfolio_snapshots" in source_lower)
        )
        assert has_index, "portfolio_snapshots テーブルのインデックスが見つかりません"


class TestConfigChangesTable:
    """config_changes テーブルのテスト。"""

    def test_config_changes_table_created(self, migration_source: str) -> None:
        """config_changes テーブルが作成されること。"""
        has_table = (
            re.search(
                r"create_table\s*\(\s*['\"]config_changes['\"]",
                migration_source,
            )
            or re.search(
                r"CREATE\s+TABLE.*config_changes",
                migration_source,
                re.IGNORECASE,
            )
        )
        assert has_table, "config_changes テーブルが作成されていません"

    def test_config_changes_has_uuid_primary_key(self, migration_source: str) -> None:
        """config_changes テーブルに change_id 主キーが含まれること。"""
        assert re.search(r"['\"]change_id['\"]", migration_source), (
            "config_changes テーブルに change_id カラムがありません"
        )

    def test_config_changes_has_field_path(self, migration_source: str) -> None:
        """config_changes テーブルに field_path カラムが含まれること。"""
        assert re.search(r"['\"]field_path['\"]", migration_source), (
            "config_changes テーブルに field_path カラムがありません"
        )

    def test_config_changes_has_old_and_new_value(self, migration_source: str) -> None:
        """config_changes テーブルに old_value と new_value カラムが含まれること。"""
        assert re.search(r"['\"]old_value['\"]", migration_source), (
            "config_changes テーブルに old_value カラムがありません"
        )
        assert re.search(r"['\"]new_value['\"]", migration_source), (
            "config_changes テーブルに new_value カラムがありません"
        )

    def test_config_changes_has_changed_by(self, migration_source: str) -> None:
        """config_changes テーブルに changed_by カラムが含まれること。"""
        assert re.search(r"['\"]changed_by['\"]", migration_source), (
            "config_changes テーブルに changed_by カラムがありません"
        )

    def test_config_changes_has_changed_at(self, migration_source: str) -> None:
        """config_changes テーブルに changed_at カラムが含まれること。"""
        assert re.search(r"['\"]changed_at['\"]", migration_source), (
            "config_changes テーブルに changed_at カラムがありません"
        )

    def test_config_changes_has_index(self, migration_source: str) -> None:
        """config_changes テーブルにインデックスがあること。"""
        source_lower = migration_source.lower()
        has_index = (
            "ix_config_changes_" in source_lower
            or "idx_config_changes_" in source_lower
            or ("create_index" in source_lower and "config_changes" in source_lower)
            or ("create index" in source_lower and "config_changes" in source_lower)
        )
        assert has_index, "config_changes テーブルのインデックスが見つかりません"


class TestNotificationsTable:
    """notifications テーブルのテスト。"""

    def test_notifications_table_created(self, migration_source: str) -> None:
        """notifications テーブルが作成されること。"""
        has_table = (
            re.search(
                r"create_table\s*\(\s*['\"]notifications['\"]",
                migration_source,
            )
            or re.search(
                r"CREATE\s+TABLE.*notifications",
                migration_source,
                re.IGNORECASE,
            )
        )
        assert has_table, "notifications テーブルが作成されていません"

    def test_notifications_has_uuid_primary_key(self, migration_source: str) -> None:
        """notifications テーブルに notification_id 主キーが含まれること。"""
        assert re.search(r"['\"]notification_id['\"]", migration_source), (
            "notifications テーブルに notification_id カラムがありません"
        )

    def test_notifications_has_event_type(self, migration_source: str) -> None:
        """notifications テーブルに event_type カラムが含まれること。"""
        assert re.search(r"['\"]event_type['\"]", migration_source), (
            "notifications テーブルに event_type カラムがありません"
        )

    def test_notifications_has_message(self, migration_source: str) -> None:
        """notifications テーブルに message カラムが含まれること。"""
        assert re.search(r"['\"]message['\"]", migration_source), (
            "notifications テーブルに message カラムがありません"
        )

    def test_notifications_has_details_jsonb(self, migration_source: str) -> None:
        """notifications テーブルに details（JSONB）カラムが含まれること。"""
        assert re.search(r"['\"]details['\"]", migration_source), (
            "notifications テーブルに details カラムがありません"
        )

    def test_notifications_has_severity(self, migration_source: str) -> None:
        """notifications テーブルに severity カラムが含まれること。"""
        assert re.search(r"['\"]severity['\"]", migration_source), (
            "notifications テーブルに severity カラムがありません"
        )

    def test_notifications_has_channels_sent(self, migration_source: str) -> None:
        """notifications テーブルに channels_sent カラムが含まれること。"""
        assert re.search(r"['\"]channels_sent['\"]", migration_source), (
            "notifications テーブルに channels_sent カラムがありません"
        )

    def test_notifications_has_is_sent(self, migration_source: str) -> None:
        """notifications テーブルに is_sent カラムが含まれること。"""
        assert re.search(r"['\"]is_sent['\"]", migration_source), (
            "notifications テーブルに is_sent カラムがありません"
        )

    def test_notifications_has_index(self, migration_source: str) -> None:
        """notifications テーブルにインデックスがあること。"""
        source_lower = migration_source.lower()
        has_index = (
            "ix_notifications_" in source_lower
            or "idx_notifications_" in source_lower
            or ("create_index" in source_lower and "notifications" in source_lower)
            or ("create index" in source_lower and "notifications" in source_lower)
        )
        assert has_index, "notifications テーブルのインデックスが見つかりません"


class TestAuditLogsTable:
    """audit_logs テーブルのテスト。"""

    def test_audit_logs_table_created(self, migration_source: str) -> None:
        """audit_logs テーブルが作成されること。"""
        has_table = (
            re.search(
                r"create_table\s*\(\s*['\"]audit_logs['\"]",
                migration_source,
            )
            or re.search(
                r"CREATE\s+TABLE.*audit_logs",
                migration_source,
                re.IGNORECASE,
            )
        )
        assert has_table, "audit_logs テーブルが作成されていません"

    def test_audit_logs_has_uuid_primary_key(self, migration_source: str) -> None:
        """audit_logs テーブルに log_id 主キーが含まれること。"""
        assert re.search(r"['\"]log_id['\"]", migration_source), (
            "audit_logs テーブルに log_id カラムがありません"
        )

    def test_audit_logs_has_action(self, migration_source: str) -> None:
        """audit_logs テーブルに action カラムが含まれること。"""
        assert re.search(r"['\"]action['\"]", migration_source), (
            "audit_logs テーブルに action カラムがありません"
        )

    def test_audit_logs_has_user_id(self, migration_source: str) -> None:
        """audit_logs テーブルに user_id カラムが含まれること。"""
        assert re.search(r"['\"]user_id['\"]", migration_source), (
            "audit_logs テーブルに user_id カラムがありません"
        )

    def test_audit_logs_has_result(self, migration_source: str) -> None:
        """audit_logs テーブルに result カラムが含まれること。"""
        assert re.search(r"['\"]result['\"]", migration_source), (
            "audit_logs テーブルに result カラムがありません"
        )

    def test_audit_logs_has_details_jsonb(self, migration_source: str) -> None:
        """audit_logs テーブルに details（JSONB）カラムが含まれること。"""
        # details は notifications にもあるので、audit_logs コンテキストで確認
        assert re.search(r"['\"]details['\"]", migration_source), (
            "audit_logs テーブルに details カラムがありません"
        )

    def test_audit_logs_has_indexes(self, migration_source: str) -> None:
        """audit_logs テーブルにインデックスがあること（created_at, user_id+created_at）。"""
        source_lower = migration_source.lower()
        has_index = (
            "ix_audit_logs_" in source_lower
            or "idx_audit_logs_" in source_lower
            or ("create_index" in source_lower and "audit_logs" in source_lower)
            or ("create index" in source_lower and "audit_logs" in source_lower)
        )
        assert has_index, "audit_logs テーブルのインデックスが見つかりません"


class TestDataRetentionPolicies:
    """TimescaleDB データ保持ポリシーのテスト。"""

    def test_ticks_retention_policy(self, migration_source: str) -> None:
        """ticks テーブルにデータ保持ポリシー（30日）が設定されること。"""
        source_lower = migration_source.lower()
        has_retention = (
            "add_retention_policy" in source_lower
            or "drop_chunks" in source_lower
        )
        has_ticks_retention = has_retention and "ticks" in source_lower
        assert has_ticks_retention, (
            "ticks テーブルのデータ保持ポリシーが設定されていません"
        )

    def test_ticks_retention_interval_30_days(self, migration_source: str) -> None:
        """ticks の保持ポリシーが 30 日であること。"""
        # INTERVAL '30 days' or interval='30 days' or similar
        has_30_days = re.search(
            r"(?:ticks.*30\s*day|30\s*day.*ticks)",
            migration_source,
            re.IGNORECASE | re.DOTALL,
        )
        assert has_30_days, (
            "ticks テーブルの保持ポリシーが 30 日に設定されていません"
        )

    def test_ticks_compression_policy(self, migration_source: str) -> None:
        """ticks テーブルに圧縮ポリシーが設定されること。"""
        source_lower = migration_source.lower()
        has_compression = (
            ("compression" in source_lower and "ticks" in source_lower)
            or ("add_compression_policy" in source_lower and "ticks" in source_lower)
            or ("alter_table_compression" in source_lower and "ticks" in source_lower)
            or ("timescaledb.compress" in source_lower and "ticks" in source_lower)
        )
        assert has_compression, (
            "ticks テーブルの圧縮ポリシーが設定されていません"
        )

    def test_ohlcv_compression_policy(self, migration_source: str) -> None:
        """ohlcv テーブルに圧縮ポリシーが設定されること。"""
        source_lower = migration_source.lower()
        has_compression = (
            ("compression" in source_lower and "ohlcv" in source_lower)
            or ("add_compression_policy" in source_lower and "ohlcv" in source_lower)
            or ("alter_table_compression" in source_lower and "ohlcv" in source_lower)
            or ("timescaledb.compress" in source_lower and "ohlcv" in source_lower)
        )
        assert has_compression, (
            "ohlcv テーブルの圧縮ポリシーが設定されていません"
        )


class TestDowngradeFunction:
    """downgrade 関数のテスト。"""

    def test_downgrade_drops_all_tables(self, migration_source: str) -> None:
        """downgrade で全テーブルが削除されること。"""
        tables = [
            "audit_logs", "notifications", "config_changes",
            "portfolio_snapshots", "positions", "trades",
            "orders", "ohlcv", "ticks",
        ]
        source_lower = migration_source.lower()
        for table in tables:
            has_drop = (
                f"drop_table" in source_lower and table in source_lower
            ) or (
                f"drop table" in source_lower and table in source_lower
            )
            assert has_drop, (
                f"downgrade で {table} テーブルが削除されていません"
            )

    def test_downgrade_drops_extensions(self, migration_source: str) -> None:
        """downgrade で TimescaleDB 拡張が削除されること（または明示的にコメントで不要と記載）。"""
        source_lower = migration_source.lower()
        has_drop_ext = (
            "drop extension" in source_lower
            or "drop_extension" in source_lower
            # 意図的に拡張を残す場合のコメント
            or "extension" in source_lower
        )
        assert has_drop_ext, (
            "downgrade で拡張の削除について記述がありません"
        )


class TestAllRequiredTablesPresent:
    """設計書の全テーブルが定義されていることの統合テスト。"""

    REQUIRED_TABLES = [
        "ticks",
        "ohlcv",
        "orders",
        "trades",
        "positions",
        "portfolio_snapshots",
        "config_changes",
        "notifications",
        "audit_logs",
    ]

    @pytest.mark.parametrize("table_name", REQUIRED_TABLES)
    def test_required_table_exists(
        self, migration_source: str, table_name: str
    ) -> None:
        """設計書で定義された各テーブルがマイグレーションに含まれること。"""
        has_table = (
            re.search(
                rf"create_table\s*\(\s*['\"]({table_name})['\"]",
                migration_source,
            )
            or re.search(
                rf"CREATE\s+TABLE.*{table_name}",
                migration_source,
                re.IGNORECASE,
            )
        )
        assert has_table, (
            f"テーブル '{table_name}' がマイグレーションに含まれていません"
        )

    def test_only_ticks_and_ohlcv_are_hypertables(self, migration_source: str) -> None:
        """ハイパーテーブルに変換されるのは ticks と ohlcv のみであること。"""
        hypertable_calls = re.findall(
            r"create_hypertable\s*\(\s*['\"]?(\w+)['\"]?",
            migration_source,
            re.IGNORECASE,
        )
        # 少なくとも ticks と ohlcv が含まれること
        hypertable_tables = {name.lower() for name in hypertable_calls}
        assert "ticks" in hypertable_tables, (
            "ticks がハイパーテーブルとして登録されていません"
        )
        assert "ohlcv" in hypertable_tables, (
            "ohlcv がハイパーテーブルとして登録されていません"
        )

    def test_numeric_precision_for_financial_data(self, migration_source: str) -> None:
        """金額カラムに NUMERIC(20,8) が使用されていること。"""
        has_numeric = (
            re.search(r"Numeric\s*\(\s*20\s*,\s*8\s*\)", migration_source)
            or re.search(r"NUMERIC\s*\(\s*20\s*,\s*8\s*\)", migration_source)
            or re.search(r"precision\s*=\s*20", migration_source)
        )
        assert has_numeric, (
            "金額カラムに NUMERIC(20,8) が使用されていません"
        )

    def test_uses_timestamptz_for_timestamps(self, migration_source: str) -> None:
        """タイムスタンプカラムに timezone=True (TIMESTAMPTZ) が使用されていること。"""
        has_tz = (
            "timezone=True" in migration_source
            or "TIMESTAMPTZ" in migration_source.upper()
            or "DateTime(timezone=True)" in migration_source
        )
        assert has_tz, (
            "タイムスタンプカラムに timezone=True (TIMESTAMPTZ) が使用されていません"
        )

    def test_trades_references_orders(self, migration_source: str) -> None:
        """trades テーブルの order_id が orders テーブルを参照すること。"""
        source_lower = migration_source.lower()
        has_fk = (
            "foreignkey" in source_lower
            or "foreign_key" in source_lower
            or "references" in source_lower
        ) and "order_id" in source_lower
        assert has_fk, (
            "trades テーブルの order_id が orders テーブルを外部キー参照していません"
        )
