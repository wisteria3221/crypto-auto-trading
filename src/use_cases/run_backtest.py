"""RunBacktestUseCase - バックテスト実行ユースケース (タスク 20.3).

このユースケースは以下の責務を持つ:
- MarketDataRepository から過去の OHLCV データを取得する
- シミュレーション環境を初期化し (仮想残高・手数料・スリッページ)、
  時系列順に取引戦略を評価して仮想取引を実行する
- 手数料・スリッページを適用した現実的な約定処理を行う
- 総損益・勝率・最大ドローダウン・シャープレシオ・プロフィットファクターを算出する
- BacktestResult を永続化して返す
- run_parameter_optimization() で複数パラメータセットの結果を比較する
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from src.domain.entities.backtest import (
    BacktestConfig,
    BacktestResult,
    BacktestTrade,
    EquityPoint,
)
from src.domain.entities.market_data import OHLCV
from src.domain.entities.strategy import Signal, SignalType
from src.domain.value_objects.order_types import OrderSide
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator
from src.use_cases.interfaces.repositories import (
    BacktestResultRepository,
    MarketDataRepository,
)
from src.use_cases.interfaces.strategy_registry import StrategyRegistry

logger = logging.getLogger(__name__)


class RunBacktestUseCase:
    """バックテスト実行ユースケース.

    過去データに対して取引戦略をシミュレーション実行し、
    パフォーマンス指標を算出した BacktestResult を返す。

    処理フロー:
    1. MarketDataRepository から指定期間の OHLCV データを取得する
    2. シミュレーション環境を初期化する (仮想残高・手数料率・スリッページ率)
    3. 時系列順にデータを走査:
       a. IndicatorCalculator で指標算出 (任意)
       b. strategy.evaluate() でシグナル生成
       c. シグナルに基づく仮想注文を生成
       d. 手数料・スリッページを適用した約定処理
       e. ポジション・残高を更新
       f. EquityPoint を記録
    4. パフォーマンス指標を算出する
    5. BacktestResult を生成・保存する
    """

    def __init__(
        self,
        market_data_repository: MarketDataRepository,
        indicator_calculator: IndicatorCalculator,
        strategy_registry: StrategyRegistry,
        backtest_result_repository: BacktestResultRepository,
    ) -> None:
        """ユースケースを初期化する.

        Args:
            market_data_repository: 過去マーケットデータの取得リポジトリ
            indicator_calculator: テクニカル指標の計算機
            strategy_registry: 戦略の取得レジストリ
            backtest_result_repository: バックテスト結果の永続化リポジトリ
        """
        self._market_repo = market_data_repository
        self._indicator_calculator = indicator_calculator
        self._strategy_registry = strategy_registry
        self._result_repo = backtest_result_repository

    # ------------------------------------------------------------------
    # run
    # ------------------------------------------------------------------

    async def run(self, config: BacktestConfig) -> BacktestResult:
        """バックテストを実行してパフォーマンスレポートを返す.

        Args:
            config: バックテスト実行設定

        Returns:
            シミュレーション結果を含む BacktestResult
        """
        logger.info(
            f"バックテストを開始します: config_id={config.config_id},"
            f" strategy_id={config.strategy.strategy_id},"
            f" period={config.start_date.date()} ~ {config.end_date.date()}"
        )

        # 1. 過去 OHLCV データを取得する
        ohlcv_data = await self._fetch_ohlcv_data(config)

        # 2. シミュレーション環境を初期化する
        simulator = _BacktestSimulator(
            config=config,
            ohlcv_data=ohlcv_data,
        )

        # 3. 時系列順にシミュレーションを実行する
        await simulator.run(config.strategy)

        # 4. パフォーマンス指標を算出してBacktestResultを生成する
        result = simulator.build_result()

        # 5. BacktestResult を保存する
        await self._result_repo.save(result)

        logger.info(
            f"バックテストが完了しました: result_id={result.result_id},"
            f" total_trades={result.total_trades},"
            f" total_pnl={result.total_pnl},"
            f" win_rate={result.win_rate:.3f}"
        )

        return result

    # ------------------------------------------------------------------
    # run_parameter_optimization
    # ------------------------------------------------------------------

    async def run_parameter_optimization(
        self, config: BacktestConfig
    ) -> list[BacktestResult]:
        """複数のパラメータセットでバックテストを実行して結果を返す.

        config.parameter_sets に設定された各パラメータ組み合わせに対して
        run() を実行し、全結果を返す。

        Args:
            config: parameter_sets が設定された BacktestConfig

        Returns:
            各パラメータセットの BacktestResult のリスト
        """
        if not config.parameter_sets:
            logger.info("parameter_sets が未設定のためパラメータ最適化をスキップします。")
            return []

        logger.info(
            f"パラメータ最適化を開始します: "
            f"{len(config.parameter_sets)} 件のパラメータセットを評価します。"
        )

        results: list[BacktestResult] = []

        for i, param_set in enumerate(config.parameter_sets):
            logger.info(f"パラメータセット {i + 1}/{len(config.parameter_sets)}: {param_set}")

            # 戦略パラメータを一時的に更新する
            original_params = {
                key: param.value
                for key, param in config.strategy.parameters.items()
            }
            for key, value in param_set.items():
                if key in config.strategy.parameters:
                    config.strategy.parameters[key].value = value

            try:
                result = await self.run(config)
                results.append(result)
            finally:
                # 戦略パラメータを元に戻す
                for key, value in original_params.items():
                    if key in config.strategy.parameters:
                        config.strategy.parameters[key].value = value

        logger.info(
            f"パラメータ最適化が完了しました: {len(results)} 件の結果を返します。"
        )

        return results

    # ------------------------------------------------------------------
    # private helpers
    # ------------------------------------------------------------------

    async def _fetch_ohlcv_data(self, config: BacktestConfig) -> list[OHLCV]:
        """指定期間の OHLCV データをすべての通貨ペア・タイムフレームで取得する."""
        all_ohlcv: list[OHLCV] = []

        for pair in config.currency_pairs:
            for timeframe in config.strategy.target_timeframes:
                try:
                    data = await self._market_repo.get_ohlcv(
                        pair=pair,
                        timeframe=timeframe,
                        start=config.start_date,
                        end=config.end_date,
                    )
                    all_ohlcv.extend(data)
                    logger.debug(
                        f"OHLCVデータを取得しました: pair={pair.symbol},"
                        f" timeframe={timeframe}, count={len(data)}"
                    )
                except Exception as exc:
                    logger.error(
                        f"OHLCVデータ取得中にエラー: pair={pair.symbol},"
                        f" timeframe={timeframe}: {exc}",
                        exc_info=True,
                    )

        # タイムスタンプ昇順に並べ替える
        all_ohlcv.sort(key=lambda o: o.timestamp)
        return all_ohlcv


# ---------------------------------------------------------------------------
# バックテストシミュレーター (内部クラス)
# ---------------------------------------------------------------------------


class _BacktestSimulator:
    """バックテストのシミュレーション環境.

    時系列順に OHLCV データを走査し、戦略を評価して仮想取引を実行する。
    手数料・スリッページを適用した現実的なシミュレーションを提供する。
    """

    def __init__(
        self,
        config: BacktestConfig,
        ohlcv_data: list[OHLCV],
    ) -> None:
        self._config = config
        self._ohlcv_data = ohlcv_data

        # 仮想残高
        self._capital = config.initial_capital
        # 現在保有ポジション (通貨ペアシンボル -> 数量)
        self._position: Decimal = Decimal("0")
        self._position_entry_price: Decimal = Decimal("0")
        self._position_side: OrderSide | None = None

        # 記録
        self._trades: list[BacktestTrade] = []
        self._equity_curve: list[EquityPoint] = []

        # 初期状態を資本曲線に記録する
        if ohlcv_data:
            self._equity_curve.append(
                EquityPoint(
                    timestamp=ohlcv_data[0].timestamp,
                    equity=self._capital,
                )
            )

    async def run(self, strategy: Any) -> None:
        """時系列順に OHLCV データを走査して戦略を評価する.

        Args:
            strategy: 評価対象の TradingStrategy (evaluate() を持つ)
        """
        accumulated_data: list[OHLCV] = []

        for ohlcv in self._ohlcv_data:
            accumulated_data.append(ohlcv)

            # 戦略を評価してシグナルを取得する
            try:
                signal = await strategy.evaluate(accumulated_data)
            except Exception as exc:
                logger.warning(f"戦略評価中にエラー: {exc}")
                signal = None

            if signal is not None and signal.is_valid():
                await self._process_signal(signal, ohlcv)

            # 資本曲線を更新する
            current_equity = self._calculate_current_equity(ohlcv.close)
            self._equity_curve.append(
                EquityPoint(timestamp=ohlcv.timestamp, equity=current_equity)
            )

    async def _process_signal(self, signal: Signal, ohlcv: OHLCV) -> None:
        """シグナルに基づいて仮想注文を処理する.

        BUY シグナル: ポジションがなければ新規エントリー
        SELL シグナル: ポジションがあれば決済
        """
        if signal.signal_type == SignalType.BUY:
            if self._position <= Decimal("0"):
                self._enter_position(signal, ohlcv, OrderSide.BUY)
        elif signal.signal_type == SignalType.SELL:
            if self._position > Decimal("0"):
                self._exit_position(signal, ohlcv)

    def _enter_position(
        self, signal: Signal, ohlcv: OHLCV, side: OrderSide
    ) -> None:
        """ポジションをエントリーする.

        スリッページを適用した約定価格で数量を計算する。
        """
        # スリッページを適用した約定価格
        slip_factor = Decimal("1") + self._config.slippage_rate
        entry_price = ohlcv.close * slip_factor

        # 発注数量を計算する (利用可能資本の一部を使用)
        quantity = signal.recommended_quantity
        if quantity <= Decimal("0"):
            return

        # 手数料を計算する
        order_value = entry_price * quantity
        fee = order_value * self._config.fee_rate

        # 資本が不足している場合はスキップ
        if order_value + fee > self._capital:
            logger.debug("資本不足のためエントリーをスキップします。")
            return

        self._capital -= order_value + fee
        self._position = quantity
        self._position_entry_price = entry_price
        self._position_side = side

        logger.debug(
            f"エントリー: side={side.value}, price={entry_price},"
            f" qty={quantity}, fee={fee}"
        )

    def _exit_position(self, signal: Signal, ohlcv: OHLCV) -> None:
        """ポジションを決済してトレードを記録する.

        スリッページ・手数料を適用した損益を計算する。
        """
        if self._position <= Decimal("0") or self._position_side is None:
            return

        # スリッページを適用した約定価格
        slip_factor = Decimal("1") - self._config.slippage_rate
        exit_price = ohlcv.close * slip_factor

        quantity = self._position
        entry_price = self._position_entry_price

        # 手数料を計算する
        order_value = exit_price * quantity
        fee = order_value * self._config.fee_rate
        entry_fee = entry_price * quantity * self._config.fee_rate

        # スリッページ額を算出する
        slippage_amount = (
            abs(ohlcv.close - exit_price) * quantity
            + abs(ohlcv.close - entry_price) * quantity * self._config.slippage_rate
        )

        # 損益を計算する (BUY の場合: 売値 - 買値)
        gross_pnl = (exit_price - entry_price) * quantity
        total_fee = fee + entry_fee
        net_pnl = gross_pnl - total_fee

        # 資本を更新する
        self._capital += order_value - fee

        # トレードを記録する
        trade = BacktestTrade(
            entry_time=self._equity_curve[-1].timestamp if self._equity_curve else ohlcv.timestamp,
            exit_time=ohlcv.timestamp,
            side=self._position_side,
            entry_price=entry_price,
            exit_price=exit_price,
            quantity=quantity,
            pnl=net_pnl,
            fee=total_fee,
            slippage=slippage_amount,
        )
        self._trades.append(trade)

        logger.debug(
            f"決済: side={self._position_side.value}, price={exit_price},"
            f" qty={quantity}, pnl={net_pnl}, fee={total_fee}"
        )

        # ポジションをリセットする
        self._position = Decimal("0")
        self._position_entry_price = Decimal("0")
        self._position_side = None

    def _calculate_current_equity(self, current_price: Decimal) -> Decimal:
        """現在の仮想資本 (現金 + 未実現評価) を計算する."""
        unrealized = Decimal("0")
        if self._position > Decimal("0") and self._position_side == OrderSide.BUY:
            unrealized = (current_price - self._position_entry_price) * self._position
        return self._capital + unrealized

    def build_result(self) -> BacktestResult:
        """シミュレーション結果から BacktestResult を生成する."""
        result_id = str(uuid.uuid4())

        trades = self._trades
        total_trades = len(trades)

        winning_trades = sum(1 for t in trades if t.pnl > Decimal("0"))
        losing_trades = sum(1 for t in trades if t.pnl <= Decimal("0"))

        win_rate = winning_trades / total_trades if total_trades > 0 else 0.0

        total_pnl = sum((t.pnl for t in trades), Decimal("0"))

        max_drawdown = self._calculate_max_drawdown()
        sharpe_ratio = self._calculate_sharpe_ratio()
        profit_factor = self._calculate_profit_factor(trades)

        # strategy_parameters を構築する
        strategy_params: dict[str, Any] = {
            "strategy_id": self._config.strategy.strategy_id,
        }
        for key, param in self._config.strategy.parameters.items():
            strategy_params[key] = param.value

        return BacktestResult(
            result_id=result_id,
            config_id=self._config.config_id,
            strategy_parameters=strategy_params,
            total_pnl=total_pnl,
            win_rate=win_rate,
            max_drawdown=max_drawdown,
            sharpe_ratio=sharpe_ratio,
            profit_factor=profit_factor,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            trades=trades,
            equity_curve=self._equity_curve,
        )

    def _calculate_max_drawdown(self) -> Decimal:
        """最大ドローダウン (資本曲線のピークからの最大下落額) を算出する."""
        if not self._equity_curve:
            return Decimal("0")

        peak = self._equity_curve[0].equity
        max_dd = Decimal("0")

        for point in self._equity_curve:
            if point.equity > peak:
                peak = point.equity
            drawdown = peak - point.equity
            if drawdown > max_dd:
                max_dd = drawdown

        return max_dd

    def _calculate_sharpe_ratio(self) -> float:
        """シャープレシオを算出する.

        日次リターン (equity_curve の変化率) の平均 / 標準偏差 * √252 で計算する。
        データが不足する場合は 0.0 を返す。
        """
        if len(self._equity_curve) < 2:
            return 0.0

        returns: list[float] = []
        for i in range(1, len(self._equity_curve)):
            prev = float(self._equity_curve[i - 1].equity)
            curr = float(self._equity_curve[i].equity)
            if prev > 0:
                returns.append((curr - prev) / prev)

        if len(returns) < 2:
            return 0.0

        mean = sum(returns) / len(returns)
        variance = sum((r - mean) ** 2 for r in returns) / len(returns)
        std = variance ** 0.5

        if std == 0.0:
            return 0.0

        # 年率換算 (252営業日)
        annualized = mean / std * (252 ** 0.5)
        return float(annualized)

    @staticmethod
    def _calculate_profit_factor(trades: list[BacktestTrade]) -> float:
        """プロフィットファクター (総利益 / 総損失の絶対値) を算出する.

        損失がない場合は 0.0 を返す (定義上の慣例として)。
        """
        gross_profit = sum(
            float(t.pnl) for t in trades if t.pnl > Decimal("0")
        )
        gross_loss = abs(
            sum(float(t.pnl) for t in trades if t.pnl < Decimal("0"))
        )

        if gross_loss == 0.0:
            return float(gross_profit) if gross_profit > 0 else 0.0

        return gross_profit / gross_loss
