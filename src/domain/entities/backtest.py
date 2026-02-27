"""バックテストエンティティ: BacktestConfig, BacktestResult, BacktestTrade, EquityPoint.

要件トレーサビリティ: 3 (バックテスト)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from src.domain.entities.market_data import CurrencyPair
from src.domain.entities.strategy import TradingStrategy
from src.domain.value_objects.order_types import OrderSide


@dataclass
class EquityPoint:
    """資本曲線上の1ポイント (タイムスタンプ + 資本残高).

    バックテストのシミュレーション中、各時点における仮想資本の推移を記録する。
    """

    timestamp: datetime
    equity: Decimal


@dataclass
class BacktestTrade:
    """バックテスト中に発生した仮想トレードの記録.

    手数料・スリッページを含む現実的なシミュレーション結果を保持する。
    """

    entry_time: datetime
    exit_time: datetime
    side: OrderSide
    entry_price: Decimal
    exit_price: Decimal
    quantity: Decimal
    pnl: Decimal
    fee: Decimal
    slippage: Decimal


@dataclass
class BacktestConfig:
    """バックテスト実行設定.

    シミュレーション対象の戦略・通貨ペア・期間・資本・手数料・スリッページを定義する。
    parameter_sets が設定された場合はパラメータ最適化モードで実行される。
    """

    config_id: str
    strategy: TradingStrategy
    currency_pairs: list[CurrencyPair]
    start_date: datetime
    end_date: datetime
    initial_capital: Decimal
    fee_rate: Decimal
    slippage_rate: Decimal
    parameter_sets: Optional[list[dict[str, Any]]] = None


@dataclass
class BacktestReport:
    """バックテスト結果のサマリーレポート.

    BacktestResult.generate_report() によって生成され、
    パフォーマンス指標と取引履歴を包括的にまとめる。
    """

    result_id: str
    total_pnl: Decimal
    win_rate: float
    max_drawdown: Decimal
    sharpe_ratio: float
    profit_factor: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    equity_curve: list[EquityPoint]
    trades: list[BacktestTrade]
    strategy_parameters: dict[str, Any]


@dataclass
class BacktestResult:
    """バックテスト実行結果.

    シミュレーション完了後のパフォーマンス指標と取引履歴を保持する。
    generate_report() メソッドで読みやすいレポート形式に変換できる。
    """

    result_id: str
    config_id: str
    strategy_parameters: dict[str, Any]
    total_pnl: Decimal
    win_rate: float
    max_drawdown: Decimal
    sharpe_ratio: float
    profit_factor: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    trades: list[BacktestTrade] = field(default_factory=list)
    equity_curve: list[EquityPoint] = field(default_factory=list)

    def generate_report(self) -> BacktestReport:
        """バックテスト結果から読みやすいサマリーレポートを生成する.

        Returns:
            パフォーマンス指標・取引履歴をまとめた BacktestReport
        """
        return BacktestReport(
            result_id=self.result_id,
            total_pnl=self.total_pnl,
            win_rate=self.win_rate,
            max_drawdown=self.max_drawdown,
            sharpe_ratio=self.sharpe_ratio,
            profit_factor=self.profit_factor,
            total_trades=self.total_trades,
            winning_trades=self.winning_trades,
            losing_trades=self.losing_trades,
            equity_curve=list(self.equity_curve),
            trades=list(self.trades),
            strategy_parameters=dict(self.strategy_parameters),
        )
