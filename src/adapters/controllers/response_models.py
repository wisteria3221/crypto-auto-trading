"""
REST API レスポンスモデル定義 (タスク 18.1)。

FastAPI Pydantic モデルを使用して、全エンティティのレスポンスモデルを定義する。
ドメインエンティティからの変換メソッド (from_domain) を提供する。
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


# ---------------------------------------------------------------------------
# マーケットデータ レスポンスモデル
# ---------------------------------------------------------------------------


class TickResponse(BaseModel):
    """ティックデータのレスポンスモデル。"""

    model_config = ConfigDict(from_attributes=True)

    exchange_id: str
    symbol: str
    price: Decimal
    volume: Decimal
    bid: Decimal
    ask: Decimal
    timestamp: datetime

    @classmethod
    def from_domain(cls, tick: Any) -> "TickResponse":
        """Tick エンティティから TickResponse を生成する。"""
        return cls(
            exchange_id=tick.exchange_id,
            symbol=tick.currency_pair.symbol,
            price=tick.price,
            volume=tick.volume,
            bid=tick.bid,
            ask=tick.ask,
            timestamp=tick.timestamp,
        )


class OHLCVResponse(BaseModel):
    """OHLCV キャンドルスティックのレスポンスモデル。"""

    model_config = ConfigDict(from_attributes=True)

    exchange_id: str
    symbol: str
    timeframe: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    timestamp: datetime
    is_closed: bool

    @classmethod
    def from_domain(cls, ohlcv: Any) -> "OHLCVResponse":
        """OHLCV エンティティから OHLCVResponse を生成する。"""
        return cls(
            exchange_id=ohlcv.currency_pair.exchange_id,
            symbol=ohlcv.currency_pair.symbol,
            timeframe=ohlcv.timeframe.value,
            open=ohlcv.open,
            high=ohlcv.high,
            low=ohlcv.low,
            close=ohlcv.close,
            volume=ohlcv.volume,
            timestamp=ohlcv.timestamp,
            is_closed=ohlcv.is_closed,
        )


class OrderBookEntryResponse(BaseModel):
    """板情報の1エントリーのレスポンスモデル。"""

    price: Decimal
    amount: Decimal


class OrderBookResponse(BaseModel):
    """板情報のレスポンスモデル。"""

    exchange_id: str
    symbol: str
    bids: list[OrderBookEntryResponse]
    asks: list[OrderBookEntryResponse]
    timestamp: datetime

    @classmethod
    def from_domain(cls, orderbook: Any) -> "OrderBookResponse":
        """OrderBook エンティティから OrderBookResponse を生成する。"""
        return cls(
            exchange_id=orderbook.exchange_id,
            symbol=orderbook.currency_pair.symbol,
            bids=[OrderBookEntryResponse(price=e.price, amount=e.amount) for e in orderbook.bids],
            asks=[OrderBookEntryResponse(price=e.price, amount=e.amount) for e in orderbook.asks],
            timestamp=orderbook.timestamp,
        )


# ---------------------------------------------------------------------------
# 注文 レスポンスモデル
# ---------------------------------------------------------------------------


class OrderResponse(BaseModel):
    """注文のレスポンスモデル。"""

    model_config = ConfigDict(from_attributes=True)

    order_id: str
    exchange_order_id: Optional[str]
    symbol: str
    order_type: str
    side: str
    quantity: Decimal
    price: Optional[Decimal]
    status: str
    filled_quantity: Decimal
    average_fill_price: Optional[Decimal]
    exchange_id: str
    created_at: datetime
    updated_at: datetime
    error_message: Optional[str] = None

    @classmethod
    def from_domain(cls, order: Any) -> "OrderResponse":
        """Order エンティティから OrderResponse を生成する。"""
        return cls(
            order_id=order.order_id,
            exchange_order_id=order.exchange_order_id,
            symbol=order.currency_pair.symbol,
            order_type=order.order_type.value,
            side=order.side.value,
            quantity=order.quantity,
            price=order.price,
            status=order.status.value,
            filled_quantity=order.filled_quantity,
            average_fill_price=order.average_fill_price,
            exchange_id=order.exchange_id,
            created_at=order.created_at,
            updated_at=order.updated_at,
            error_message=order.error_message,
        )


# ---------------------------------------------------------------------------
# 戦略 レスポンスモデル
# ---------------------------------------------------------------------------


class StrategyResponse(BaseModel):
    """取引戦略のレスポンスモデル。"""

    strategy_id: str
    name: str
    description: str
    parameters: dict[str, Any]
    is_active: bool
    target_pairs: list[str]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, strategy: Any) -> "StrategyResponse":
        """TradingStrategy エンティティから StrategyResponse を生成する。"""
        params = {
            k: v.value if hasattr(v, "value") else v
            for k, v in strategy.parameters.items()
        }
        return cls(
            strategy_id=strategy.strategy_id,
            name=strategy.name,
            description=strategy.description,
            parameters=params,
            is_active=strategy.is_active,
            target_pairs=[p.symbol for p in strategy.target_pairs],
            created_at=strategy.created_at,
            updated_at=strategy.updated_at,
        )


# ---------------------------------------------------------------------------
# リスク管理 レスポンスモデル
# ---------------------------------------------------------------------------


class RiskRuleResponse(BaseModel):
    """リスクルールのレスポンスモデル。"""

    rule_id: str
    rule_type: str
    scope: str
    threshold: Decimal
    is_active: bool
    currency_pair: Optional[str] = None
    exchange_id: Optional[str] = None

    @classmethod
    def from_domain(cls, rule: Any) -> "RiskRuleResponse":
        """RiskRule エンティティから RiskRuleResponse を生成する。"""
        return cls(
            rule_id=rule.rule_id,
            rule_type=rule.rule_type.value,
            scope=rule.scope.value,
            threshold=rule.threshold,
            is_active=rule.is_active,
            currency_pair=rule.currency_pair.symbol if rule.currency_pair else None,
            exchange_id=rule.exchange_id,
        )


class RiskStatusResponse(BaseModel):
    """リスク管理ステータスのレスポンスモデル。"""

    is_trading_halted: bool
    daily_pnl: Decimal
    active_rules_count: int
    violations: list[str]


# ---------------------------------------------------------------------------
# ポートフォリオ レスポンスモデル
# ---------------------------------------------------------------------------


class BalanceResponse(BaseModel):
    """残高のレスポンスモデル。"""

    exchange_id: str
    currency: str
    free: Decimal
    used: Decimal
    total: Decimal

    @classmethod
    def from_domain(cls, balance: Any) -> "BalanceResponse":
        """Balance エンティティから BalanceResponse を生成する。"""
        return cls(
            exchange_id=balance.exchange_id,
            currency=balance.currency,
            free=balance.free,
            used=balance.used,
            total=balance.total,
        )


class PositionResponse(BaseModel):
    """ポジションのレスポンスモデル。"""

    position_id: str
    symbol: str
    exchange_id: str
    side: str
    quantity: Decimal
    entry_price: Decimal
    current_price: Decimal
    unrealized_pnl: Decimal
    stop_loss_price: Optional[Decimal]

    @classmethod
    def from_domain(cls, position: Any) -> "PositionResponse":
        """Position エンティティから PositionResponse を生成する。"""
        return cls(
            position_id=position.position_id,
            symbol=position.currency_pair.symbol,
            exchange_id=position.exchange_id,
            side=position.side,
            quantity=position.quantity,
            entry_price=position.entry_price,
            current_price=position.current_price,
            unrealized_pnl=position.unrealized_pnl,
            stop_loss_price=position.stop_loss_price,
        )


class PortfolioResponse(BaseModel):
    """ポートフォリオのレスポンスモデル。"""

    portfolio_id: str
    total_equity: Decimal
    positions: list[PositionResponse]
    balances: dict[str, BalanceResponse]
    base_currency: str

    @classmethod
    def from_domain(cls, portfolio: Any) -> "PortfolioResponse":
        """Portfolio エンティティから PortfolioResponse を生成する。"""
        return cls(
            portfolio_id=portfolio.portfolio_id,
            total_equity=portfolio.total_equity(),
            positions=[PositionResponse.from_domain(p) for p in portfolio.positions],
            balances={k: BalanceResponse.from_domain(v) for k, v in portfolio.balances.items()},
            base_currency=portfolio.base_currency,
        )


class PortfolioSnapshotResponse(BaseModel):
    """ポートフォリオスナップショットのレスポンスモデル。"""

    snapshot_id: str
    portfolio_id: str
    total_equity: Decimal
    positions_summary: dict[str, Decimal]
    timestamp: datetime
    period: str

    @classmethod
    def from_domain(cls, snapshot: Any) -> "PortfolioSnapshotResponse":
        """PortfolioSnapshot エンティティから PortfolioSnapshotResponse を生成する。"""
        return cls(
            snapshot_id=snapshot.snapshot_id,
            portfolio_id=snapshot.portfolio_id,
            total_equity=snapshot.total_equity,
            positions_summary=snapshot.positions_summary,
            timestamp=snapshot.timestamp,
            period=snapshot.period.value,
        )


class PerformanceResponse(BaseModel):
    """パフォーマンス指標のレスポンスモデル。"""

    roi: Decimal
    annualized_return: Decimal
    max_drawdown: Decimal
    period: str

    @classmethod
    def from_domain(cls, metrics: Any) -> "PerformanceResponse":
        """PerformanceMetrics から PerformanceResponse を生成する。"""
        return cls(
            roi=metrics.roi,
            annualized_return=metrics.annualized_return,
            max_drawdown=metrics.max_drawdown,
            period=metrics.period.value,
        )


class PnLResponse(BaseModel):
    """損益レコードのレスポンスモデル。"""

    record_id: str
    symbol: str
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    period: str
    start_date: datetime
    end_date: datetime

    @classmethod
    def from_domain(cls, record: Any) -> "PnLResponse":
        """PnLRecord エンティティから PnLResponse を生成する。"""
        return cls(
            record_id=record.record_id,
            symbol=record.currency_pair.symbol,
            realized_pnl=record.realized_pnl,
            unrealized_pnl=record.unrealized_pnl,
            period=record.period.value,
            start_date=record.start_date,
            end_date=record.end_date,
        )


# ---------------------------------------------------------------------------
# 設定管理 レスポンスモデル
# ---------------------------------------------------------------------------


class ConfigResponse(BaseModel):
    """設定のレスポンスモデル。"""

    config_id: str
    target_pairs: list[str]
    active_strategies: list[str]
    version: int
    updated_at: datetime
    updated_by: str

    @classmethod
    def from_domain(cls, config: Any) -> "ConfigResponse":
        """TradingConfig エンティティから ConfigResponse を生成する。"""
        return cls(
            config_id=config.config_id,
            target_pairs=[p.symbol for p in config.target_pairs],
            active_strategies=config.active_strategies,
            version=config.version,
            updated_at=config.updated_at,
            updated_by=config.updated_by,
        )


# ---------------------------------------------------------------------------
# システム管理 レスポンスモデル
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    """ヘルスチェックのレスポンスモデル。"""

    status: str
    components: dict[str, str]
    timestamp: datetime


class MetricsResponse(BaseModel):
    """システムメトリクスのレスポンスモデル。"""

    api_response_time_ms: Optional[float] = None
    order_latency_ms: Optional[float] = None
    data_collection_rate_per_min: Optional[int] = None
    timestamp: datetime


class SystemStatusResponse(BaseModel):
    """システムステータスのレスポンスモデル。"""

    is_running: bool
    message: str


# ---------------------------------------------------------------------------
# 認証 レスポンスモデル
# ---------------------------------------------------------------------------


class AuthTokenResponse(BaseModel):
    """認証トークンのレスポンスモデル。"""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


# ---------------------------------------------------------------------------
# エラー レスポンスモデル
# ---------------------------------------------------------------------------


class ErrorResponse(BaseModel):
    """エラーのレスポンスモデル。"""

    detail: str
    error_code: Optional[str] = None
