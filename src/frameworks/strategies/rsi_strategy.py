"""RSI（相対力指数）を用いた取引戦略実装 (タスク 26.1)."""
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import (
    IndicatorResult,
    Signal,
    SignalType,
    StrategyParameter,
    TradingStrategy,
)
from src.domain.value_objects.indicator_type import IndicatorType
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator


class RSIStrategy(TradingStrategy):
    """RSI（相対力指数）を用いた売買戦略.

    - RSI が oversold_threshold を下回ったとき → BUY シグナル
    - RSI が overbought_threshold を上回ったとき → SELL シグナル
    - それ以外（中立ゾーン） → シグナルなし
    """

    def __init__(
        self,
        strategy_id: str,
        currency_pair: CurrencyPair,
        timeframe: Timeframe,
        rsi_period: int,
        oversold_threshold: float,
        overbought_threshold: float,
        indicator_calculator: IndicatorCalculator,
        is_active: bool = True,
    ) -> None:
        """RSI 戦略を初期化する.

        Args:
            strategy_id: 戦略の一意識別子
            currency_pair: 対象通貨ペア
            timeframe: 対象タイムフレーム
            rsi_period: RSI の計算期間
            oversold_threshold: 売られすぎ閾値（この値を下回ったら BUY）
            overbought_threshold: 買われすぎ閾値（この値を上回ったら SELL）
            indicator_calculator: テクニカル指標計算機
            is_active: 戦略を有効にするかどうか
        """
        self._indicator_calculator = indicator_calculator
        self._currency_pair = currency_pair
        self._timeframe = timeframe

        now = datetime.now(timezone.utc)

        super().__init__(
            strategy_id=strategy_id,
            name="RSI Strategy",
            description=(
                f"RSI 戦略: 期間={rsi_period},"
                f" 売られすぎ={oversold_threshold},"
                f" 買われすぎ={overbought_threshold}"
            ),
            parameters={
                "rsi_period": StrategyParameter(
                    name="rsi_period",
                    value=rsi_period,
                    description="RSI 計算期間",
                    min_value=1.0,
                    max_value=200.0,
                ),
                "oversold_threshold": StrategyParameter(
                    name="oversold_threshold",
                    value=oversold_threshold,
                    description="売られすぎ閾値（この値を下回ったら BUY シグナル）",
                    min_value=0.0,
                    max_value=100.0,
                ),
                "overbought_threshold": StrategyParameter(
                    name="overbought_threshold",
                    value=overbought_threshold,
                    description="買われすぎ閾値（この値を上回ったら SELL シグナル）",
                    min_value=0.0,
                    max_value=100.0,
                ),
            },
            target_pairs=[currency_pair],
            target_timeframes=[timeframe],
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )

    def validate_parameters(self) -> bool:
        """戦略パラメータを検証する.

        Returns:
            True: パラメータが有効な場合
            False: 以下のいずれかに該当する場合
                - 親クラスの検証に失敗した場合
                - oversold_threshold >= overbought_threshold の場合
                - rsi_period < 1 の場合
        """
        if not super().validate_parameters():
            return False

        rsi_period = int(self.parameters["rsi_period"].value)
        oversold = float(self.parameters["oversold_threshold"].value)
        overbought = float(self.parameters["overbought_threshold"].value)

        if rsi_period < 1:
            return False

        if oversold >= overbought:
            return False

        return True

    async def evaluate(self, market_data: list[OHLCV]) -> Optional[Signal]:
        """マーケットデータから RSI シグナルを評価する.

        Args:
            market_data: OHLCV ローソク足データのリスト

        Returns:
            BUY または SELL のシグナル、またはシグナルなしの場合は None
        """
        rsi_period = int(self.parameters["rsi_period"].value)

        # データ不足チェック（RSI 計算に必要な最低データ数）
        if len(market_data) < rsi_period + 1:
            return None

        oversold = float(self.parameters["oversold_threshold"].value)
        overbought = float(self.parameters["overbought_threshold"].value)

        # RSI を計算する
        try:
            rsi_result: IndicatorResult = await self._indicator_calculator.calculate(
                indicator_type=IndicatorType.RSI,
                data=market_data,
                params={"period": rsi_period},
            )
        except Exception:
            return None

        rsi_values = rsi_result.values.get("rsi", [])
        if not rsi_values:
            return None

        current_rsi = float(rsi_values[-1])

        # シグナル種別を決定する
        signal_type: Optional[SignalType] = None
        rsi_condition: Optional[str] = None

        if current_rsi < oversold:
            signal_type = SignalType.BUY
            rsi_condition = "oversold"
        elif current_rsi > overbought:
            signal_type = SignalType.SELL
            rsi_condition = "overbought"

        if signal_type is None:
            return None

        # confidence: 閾値からの乖離距離に基づいて算出する
        if signal_type == SignalType.BUY:
            # 売られすぎ: 閾値との差が大きいほど信頼度が高い
            distance = oversold - current_rsi
            confidence = min(distance / oversold, 1.0) if oversold > 0 else 0.0
        else:
            # 買われすぎ: 閾値との差が大きいほど信頼度が高い
            distance = current_rsi - overbought
            remaining = 100.0 - overbought
            confidence = min(distance / remaining, 1.0) if remaining > 0 else 0.0

        confidence = max(confidence, 0.01)  # 最低値を保証する

        current_price = market_data[-1].close

        return Signal(
            signal_id=str(uuid.uuid4()),
            strategy_id=self.strategy_id,
            currency_pair=self._currency_pair,
            signal_type=signal_type,
            recommended_quantity=Decimal("0.01"),
            confidence=confidence,
            price_at_signal=current_price,
            generated_at=datetime.now(timezone.utc),
            metadata={
                "rsi": current_rsi,
                "oversold_threshold": oversold,
                "overbought_threshold": overbought,
                "rsi_condition": rsi_condition,
                "rsi_period": rsi_period,
            },
        )
