"""EMA（指数移動平均）クロスオーバー取引戦略実装 (タスク 26.1)."""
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


class EMACrossoverStrategy(TradingStrategy):
    """EMA クロスオーバー戦略.

    SMAクロスオーバーと同様のクロスオーバー検出ロジックを、
    より反応が早い EMA（指数移動平均）を使って実現する。

    - ゴールデンクロス: 短期EMAが長期EMAを上抜け → BUY シグナル
    - デッドクロス: 短期EMAが長期EMAを下抜け → SELL シグナル
    """

    def __init__(
        self,
        strategy_id: str,
        currency_pair: CurrencyPair,
        timeframe: Timeframe,
        short_period: int,
        long_period: int,
        indicator_calculator: IndicatorCalculator,
        is_active: bool = True,
    ) -> None:
        """EMA クロスオーバー戦略を初期化する.

        Args:
            strategy_id: 戦略の一意識別子
            currency_pair: 対象通貨ペア
            timeframe: 対象タイムフレーム
            short_period: 短期 EMA 期間
            long_period: 長期 EMA 期間
            indicator_calculator: テクニカル指標計算機
            is_active: 戦略を有効にするかどうか
        """
        self._indicator_calculator = indicator_calculator
        self._currency_pair = currency_pair
        self._timeframe = timeframe

        now = datetime.now(timezone.utc)

        super().__init__(
            strategy_id=strategy_id,
            name="EMA Crossover",
            description=(
                f"EMA クロスオーバー戦略:"
                f" 短期={short_period}, 長期={long_period}"
            ),
            parameters={
                "short_period": StrategyParameter(
                    name="short_period",
                    value=short_period,
                    description="短期 EMA 期間",
                    min_value=2.0,
                    max_value=200.0,
                ),
                "long_period": StrategyParameter(
                    name="long_period",
                    value=long_period,
                    description="長期 EMA 期間",
                    min_value=2.0,
                    max_value=500.0,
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
            True: short_period < long_period を満たす場合
            False: それ以外の場合
        """
        if not super().validate_parameters():
            return False

        short_period = self.parameters["short_period"].value
        long_period = self.parameters["long_period"].value

        return short_period < long_period

    async def evaluate(self, market_data: list[OHLCV]) -> Optional[Signal]:
        """マーケットデータから EMA クロスオーバーシグナルを評価する.

        Args:
            market_data: OHLCV ローソク足データのリスト

        Returns:
            BUY（ゴールデンクロス）または SELL（デッドクロス）シグナル、
            またはシグナルなし・エラーの場合は None
        """
        long_period = int(self.parameters["long_period"].value)

        # データ不足チェック
        if len(market_data) < long_period + 2:
            return None

        short_period = int(self.parameters["short_period"].value)

        # EMA を計算する
        try:
            short_ema_result: IndicatorResult = await self._indicator_calculator.calculate(
                indicator_type=IndicatorType.EMA,
                data=market_data,
                params={"period": short_period},
            )
            long_ema_result: IndicatorResult = await self._indicator_calculator.calculate(
                indicator_type=IndicatorType.EMA,
                data=market_data,
                params={"period": long_period},
            )
        except Exception:
            return None

        short_ema_values = short_ema_result.values.get("ema", [])
        long_ema_values = long_ema_result.values.get("ema", [])

        # クロスオーバー検出に最低 2 本分のデータが必要
        if len(short_ema_values) < 2 or len(long_ema_values) < 2:
            return None

        # 直近の EMA 値を取得する
        current_short = short_ema_values[-1]
        current_long = long_ema_values[-1]
        prev_short = short_ema_values[-2]
        prev_long = long_ema_values[-2]

        # None チェック
        if any(v is None for v in [current_short, current_long, prev_short, prev_long]):
            return None

        # クロスオーバーを検出する
        signal_type: Optional[SignalType] = None
        crossover_type: Optional[str] = None

        # ゴールデンクロス: 短期が長期を上抜け（BUY）
        if prev_short <= prev_long and current_short > current_long:
            signal_type = SignalType.BUY
            crossover_type = "golden_cross"

        # デッドクロス: 短期が長期を下抜け（SELL）
        elif prev_short >= prev_long and current_short < current_long:
            signal_type = SignalType.SELL
            crossover_type = "death_cross"

        if signal_type is None:
            return None

        # confidence: EMA 間の距離に基づいて算出する
        ema_distance = abs(current_short - current_long)
        current_price = market_data[-1].close
        confidence = min(float(ema_distance / current_price), 1.0) if current_price > 0 else 0.01
        confidence = max(confidence, 0.01)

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
                "short_ema": float(current_short),
                "long_ema": float(current_long),
                "crossover_type": crossover_type,
                "short_period": short_period,
                "long_period": long_period,
            },
        )
