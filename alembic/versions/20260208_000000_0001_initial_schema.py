"""初回マイグレーション: 全テーブルの作成

設計書セクション 6.2 のテーブル設計に従い、以下のテーブルを定義する:
- ticks (TimescaleDB hypertable)
- ohlcv (TimescaleDB hypertable)
- orders
- trades
- positions
- portfolio_snapshots
- config_changes
- notifications
- audit_logs

TimescaleDB 拡張の有効化、ハイパーテーブル変換、インデックス作成、
データ保持ポリシー（圧縮・自動 drop_chunks）の設定を含む。

Revision ID: 0001
Revises: None
Create Date: 2026-02-08 00:00:00.000000+09:00

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """マイグレーション: アップグレード.

    1. 拡張の有効化 (TimescaleDB, pgcrypto)
    2. テーブル作成 (ticks, ohlcv, orders, trades, positions,
       portfolio_snapshots, config_changes, notifications, audit_logs)
    3. ハイパーテーブル変換 (ticks, ohlcv)
    4. インデックス作成
    5. データ保持ポリシー設定 (圧縮, retention)
    """

    # =========================================================================
    # 1. 拡張の有効化
    # =========================================================================
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # =========================================================================
    # 2. テーブル作成
    # =========================================================================

    # --- ticks (TimescaleDB hypertable) ---
    op.create_table(
        "ticks",
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("exchange_id", sa.String(32), nullable=False),
        sa.Column("base_currency", sa.String(16), nullable=False),
        sa.Column("quote_currency", sa.String(16), nullable=False),
        sa.Column("price", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("volume", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("bid", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("ask", sa.Numeric(precision=20, scale=8), nullable=True),
    )

    # --- ohlcv (TimescaleDB hypertable) ---
    op.create_table(
        "ohlcv",
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("exchange_id", sa.String(32), nullable=False),
        sa.Column("base_currency", sa.String(16), nullable=False),
        sa.Column("quote_currency", sa.String(16), nullable=False),
        sa.Column("timeframe", sa.String(4), nullable=False),
        sa.Column("open", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("high", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("low", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("close", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("volume", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("is_closed", sa.Boolean(), server_default="false"),
    )

    # --- orders ---
    op.create_table(
        "orders",
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column("exchange_order_id", sa.String(128), nullable=True),
        sa.Column("exchange_id", sa.String(32), nullable=False),
        sa.Column("base_currency", sa.String(16), nullable=False),
        sa.Column("quote_currency", sa.String(16), nullable=False),
        sa.Column("order_type", sa.String(16), nullable=False),
        sa.Column("side", sa.String(4), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("price", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("stop_price", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "filled_quantity",
            sa.Numeric(precision=20, scale=8),
            server_default="0",
        ),
        sa.Column("average_fill_price", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("signal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )

    # --- trades ---
    op.create_table(
        "trades",
        sa.Column(
            "trade_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.order_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("exchange_id", sa.String(32), nullable=False),
        sa.Column("base_currency", sa.String(16), nullable=False),
        sa.Column("quote_currency", sa.String(16), nullable=False),
        sa.Column("side", sa.String(4), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("price", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("fee", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("fee_currency", sa.String(16), nullable=True),
        sa.Column(
            "executed_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
    )

    # --- positions ---
    op.create_table(
        "positions",
        sa.Column(
            "position_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column("exchange_id", sa.String(32), nullable=False),
        sa.Column("base_currency", sa.String(16), nullable=False),
        sa.Column("quote_currency", sa.String(16), nullable=False),
        sa.Column("side", sa.String(8), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("entry_price", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("stop_loss_price", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column(
            "opened_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- portfolio_snapshots ---
    op.create_table(
        "portfolio_snapshots",
        sa.Column(
            "snapshot_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column(
            "total_equity", sa.Numeric(precision=20, scale=8), nullable=False
        ),
        sa.Column("positions_summary", postgresql.JSONB(), nullable=True),
        sa.Column("period", sa.String(16), nullable=False),
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
    )

    # --- config_changes ---
    op.create_table(
        "config_changes",
        sa.Column(
            "change_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column("field_path", sa.String(256), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("changed_by", sa.String(64), nullable=True),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )

    # --- notifications ---
    op.create_table(
        "notifications",
        sa.Column(
            "notification_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=True),
        sa.Column("severity", sa.String(16), nullable=True),
        sa.Column("channels_sent", postgresql.JSONB(), nullable=True),
        sa.Column("is_sent", sa.Boolean(), server_default="false"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- audit_logs ---
    op.create_table(
        "audit_logs",
        sa.Column(
            "log_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=True),
        sa.Column("result", sa.String(16), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )

    # =========================================================================
    # 3. ハイパーテーブル変換 (TimescaleDB)
    # =========================================================================
    op.execute(
        "SELECT create_hypertable('ticks', 'timestamp', "
        "chunk_time_interval => INTERVAL '1 day', "
        "if_not_exists => TRUE)"
    )
    op.execute(
        "SELECT create_hypertable('ohlcv', 'timestamp', "
        "chunk_time_interval => INTERVAL '7 days', "
        "if_not_exists => TRUE)"
    )

    # =========================================================================
    # 4. インデックス作成
    # =========================================================================

    # -- ticks インデックス --
    op.create_index(
        "idx_ticks_exchange_pair_time",
        "ticks",
        ["exchange_id", "base_currency", "quote_currency", sa.text("timestamp DESC")],
    )

    # -- ohlcv インデックス --
    op.create_index(
        "idx_ohlcv_exchange_pair_tf_time",
        "ohlcv",
        [
            "exchange_id",
            "base_currency",
            "quote_currency",
            "timeframe",
            sa.text("timestamp DESC"),
        ],
    )
    # ohlcv ユニーク制約
    op.create_index(
        "uq_ohlcv_exchange_pair_tf_time",
        "ohlcv",
        ["exchange_id", "base_currency", "quote_currency", "timeframe", "timestamp"],
        unique=True,
    )

    # -- orders インデックス --
    op.create_index("idx_orders_status", "orders", ["status"])
    op.create_index("idx_orders_signal_id", "orders", ["signal_id"])
    op.create_index(
        "idx_orders_exchange_created",
        "orders",
        ["exchange_id", sa.text("created_at DESC")],
    )

    # -- trades インデックス --
    op.create_index("idx_trades_order_id", "trades", ["order_id"])
    op.create_index(
        "idx_trades_executed_at",
        "trades",
        [sa.text("executed_at DESC")],
    )

    # -- positions インデックス --
    op.create_index(
        "idx_positions_exchange_side",
        "positions",
        ["exchange_id", "side"],
    )
    op.create_index("idx_positions_closed_at", "positions", ["closed_at"])

    # -- portfolio_snapshots インデックス --
    op.create_index(
        "idx_portfolio_snapshots_period_time",
        "portfolio_snapshots",
        ["period", sa.text("timestamp DESC")],
    )

    # -- config_changes インデックス --
    op.create_index(
        "idx_config_changes_changed_at",
        "config_changes",
        [sa.text("changed_at DESC")],
    )

    # -- notifications インデックス --
    op.create_index(
        "idx_notifications_event_sent",
        "notifications",
        ["event_type", sa.text("sent_at DESC")],
    )

    # -- audit_logs インデックス --
    op.create_index(
        "idx_audit_logs_created_at",
        "audit_logs",
        [sa.text("created_at DESC")],
    )
    op.create_index(
        "idx_audit_logs_user_created",
        "audit_logs",
        ["user_id", sa.text("created_at DESC")],
    )

    # =========================================================================
    # 5. データ保持ポリシー (TimescaleDB 圧縮 + retention)
    # =========================================================================

    # -- ticks: 圧縮設定 --
    op.execute(
        "ALTER TABLE ticks SET ("
        "timescaledb.compress, "
        "timescaledb.compress_segmentby = 'exchange_id, base_currency, quote_currency'"
        ")"
    )
    op.execute(
        "SELECT add_compression_policy('ticks', INTERVAL '2 days', if_not_exists => true)"
    )

    # -- ticks: 30 日保持ポリシー (30 日経過後に自動 drop_chunks) --
    op.execute(
        "SELECT add_retention_policy('ticks', INTERVAL '30 days', if_not_exists => true)"
    )

    # -- ohlcv: 圧縮設定 --
    op.execute(
        "ALTER TABLE ohlcv SET ("
        "timescaledb.compress, "
        "timescaledb.compress_segmentby = 'exchange_id, base_currency, quote_currency, timeframe'"
        ")"
    )
    op.execute(
        "SELECT add_compression_policy('ohlcv', INTERVAL '14 days', if_not_exists => true)"
    )

    # -- ohlcv: 1m/5m は 90 日保持 (15m 以上は無期限のため retention 不要) --
    # 注: TimescaleDB の add_retention_policy はテーブル全体に適用されるため、
    # timeframe 別の保持ポリシーは別途アプリケーション側で制御する。
    # ここではテーブル全体には retention を設定しない（15m+ は無期限保持のため）。


def downgrade() -> None:
    """マイグレーション: ダウングレード.

    全テーブルと拡張を逆順に削除する。
    """

    # -- データ保持ポリシーの削除 --
    op.execute("SELECT remove_retention_policy('ticks', if_exists => true)")
    op.execute("SELECT remove_compression_policy('ticks', if_exists => true)")
    op.execute("SELECT remove_compression_policy('ohlcv', if_exists => true)")

    # -- インデックスの削除 (テーブル削除時に自動削除されるが明示的に) --
    op.drop_index("idx_audit_logs_user_created", table_name="audit_logs")
    op.drop_index("idx_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("idx_notifications_event_sent", table_name="notifications")
    op.drop_index("idx_config_changes_changed_at", table_name="config_changes")
    op.drop_index("idx_portfolio_snapshots_period_time", table_name="portfolio_snapshots")
    op.drop_index("idx_positions_closed_at", table_name="positions")
    op.drop_index("idx_positions_exchange_side", table_name="positions")
    op.drop_index("idx_trades_executed_at", table_name="trades")
    op.drop_index("idx_trades_order_id", table_name="trades")
    op.drop_index("idx_orders_exchange_created", table_name="orders")
    op.drop_index("idx_orders_signal_id", table_name="orders")
    op.drop_index("idx_orders_status", table_name="orders")
    op.drop_index("uq_ohlcv_exchange_pair_tf_time", table_name="ohlcv")
    op.drop_index("idx_ohlcv_exchange_pair_tf_time", table_name="ohlcv")
    op.drop_index("idx_ticks_exchange_pair_time", table_name="ticks")

    # -- テーブルの削除 (外部キー依存の逆順) --
    op.drop_table("audit_logs")
    op.drop_table("notifications")
    op.drop_table("config_changes")
    op.drop_table("portfolio_snapshots")
    op.drop_table("positions")
    op.drop_table("trades")
    op.drop_table("orders")
    op.drop_table("ohlcv")
    op.drop_table("ticks")

    # -- 拡張の削除 --
    # 注: TimescaleDB 拡張はテーブル削除後でないと DROP できない。
    # また、他のデータベースオブジェクトが依存している場合は CASCADE が必要。
    op.execute("DROP EXTENSION IF EXISTS pgcrypto")
    op.execute("DROP EXTENSION IF EXISTS timescaledb CASCADE")
