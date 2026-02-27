"""SMA Crossover trading strategy implementation."""
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Any

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import (
    TradingStrategy, Signal, SignalType, StrategyParameter
)
from src.domain.value_objects.indicator_type import IndicatorType
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator


class SMACrossoverStrategy(TradingStrategy):
    """SMA Crossover strategy that detects golden cross and death cross.

    Golden Cross: Short SMA crosses above Long SMA -> BUY signal
    Death Cross: Short SMA crosses below Long SMA -> SELL signal
    """

    def __init__(
        self,
        strategy_id: str,
        currency_pair: CurrencyPair,
        timeframe: Timeframe,
        short_period: int,
        long_period: int,
        indicator_calculator: IndicatorCalculator,
        is_active: bool = True
    ):
        """Initialize SMA Crossover strategy.

        Args:
            strategy_id: Unique identifier for this strategy
            currency_pair: Target currency pair
            timeframe: Target timeframe
            short_period: Period for short-term SMA
            long_period: Period for long-term SMA
            indicator_calculator: Calculator for technical indicators
            is_active: Whether strategy is active
        """
        self._indicator_calculator = indicator_calculator
        self._currency_pair = currency_pair
        self._timeframe = timeframe

        now = datetime.now(timezone.utc)

        super().__init__(
            strategy_id=strategy_id,
            name="SMA Crossover",
            description=f"SMA Crossover strategy with short={short_period}, long={long_period}",
            parameters={
                "short_period": StrategyParameter(
                    name="short_period",
                    value=short_period,
                    description="Short-term SMA period",
                    min_value=2.0,
                    max_value=200.0
                ),
                "long_period": StrategyParameter(
                    name="long_period",
                    value=long_period,
                    description="Long-term SMA period",
                    min_value=2.0,
                    max_value=500.0
                )
            },
            target_pairs=[currency_pair],
            target_timeframes=[timeframe],
            is_active=is_active,
            created_at=now,
            updated_at=now
        )

    def validate_parameters(self) -> bool:
        """Validate strategy parameters.

        Returns:
            True if parameters are valid, False otherwise
        """
        # First, validate using parent class validation
        if not super().validate_parameters():
            return False

        # Additional validation: short period must be less than long period
        short_period = self.parameters["short_period"].value
        long_period = self.parameters["long_period"].value

        return short_period < long_period

    async def evaluate(self, market_data: list[OHLCV]) -> Optional[Signal]:
        """Evaluate strategy against market data to generate trading signals.

        Args:
            market_data: List of OHLCV candles

        Returns:
            Signal if a crossover is detected, None otherwise
        """
        # Check if we have sufficient data
        long_period = int(self.parameters["long_period"].value)
        if len(market_data) < long_period + 2:
            return None

        short_period = int(self.parameters["short_period"].value)

        # Calculate SMAs
        try:
            short_sma_result = await self._indicator_calculator.calculate(
                indicator_type=IndicatorType.SMA,
                data=market_data,
                params={"period": short_period}
            )

            long_sma_result = await self._indicator_calculator.calculate(
                indicator_type=IndicatorType.SMA,
                data=market_data,
                params={"period": long_period}
            )
        except Exception:
            return None

        short_sma_values = short_sma_result.values.get("sma", [])
        long_sma_values = long_sma_result.values.get("sma", [])

        # Need at least 2 values to detect crossover
        if len(short_sma_values) < 2 or len(long_sma_values) < 2:
            return None

        # Get current and previous SMA values
        current_short = short_sma_values[-1]
        current_long = long_sma_values[-1]
        prev_short = short_sma_values[-2]
        prev_long = long_sma_values[-2]

        # Check for None values
        if any(v is None for v in [current_short, current_long, prev_short, prev_long]):
            return None

        # Detect crossover
        signal_type = None
        crossover_type = None

        # Golden Cross: short crosses above long (BUY)
        if prev_short <= prev_long and current_short > current_long:
            signal_type = SignalType.BUY
            crossover_type = "golden_cross"

        # Death Cross: short crosses below long (SELL)
        elif prev_short >= prev_long and current_short < current_long:
            signal_type = SignalType.SELL
            crossover_type = "death_cross"

        # No crossover detected
        if signal_type is None:
            return None

        # Calculate confidence based on the distance between SMAs
        sma_distance = abs(current_short - current_long)
        current_price = market_data[-1].close
        confidence = min(float(sma_distance / current_price), 1.0)

        # Calculate recommended quantity (simple fixed amount for now)
        # In a real strategy, this would consider portfolio size, risk, etc.
        recommended_quantity = Decimal("0.01")

        # Generate signal
        signal = Signal(
            signal_id=str(uuid.uuid4()),
            strategy_id=self.strategy_id,
            currency_pair=self._currency_pair,
            signal_type=signal_type,
            recommended_quantity=recommended_quantity,
            confidence=confidence,
            price_at_signal=market_data[-1].close,
            generated_at=datetime.now(timezone.utc),
            metadata={
                "short_sma": float(current_short),
                "long_sma": float(current_long),
                "crossover_type": crossover_type,
                "short_period": short_period,
                "long_period": long_period
            }
        )

        return signal
