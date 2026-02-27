"""PandasTaIndicatorCalculator implementation using pandas and TA-Lib alternative methods."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pandas as pd
import numpy as np

from src.domain.entities.market_data import OHLCV
from src.domain.entities.strategy import IndicatorResult
from src.domain.value_objects.indicator_type import IndicatorType
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator


class PandasTaIndicatorCalculator(IndicatorCalculator):
    """Technical indicator calculator using pandas and numpy (pure Python implementation)."""

    async def calculate(
        self, indicator_type: IndicatorType, data: list[OHLCV], params: dict
    ) -> IndicatorResult:
        """Calculate a single technical indicator from OHLCV data.

        Args:
            indicator_type: Type of indicator to calculate
            data: List of OHLCV candles
            params: Indicator-specific parameters

        Returns:
            IndicatorResult with calculated values

        Raises:
            ValueError: If data is empty or indicator type is unsupported
        """
        if not data:
            raise ValueError("data list cannot be empty")

        # Convert OHLCV list to pandas DataFrame
        df = self._ohlcv_to_dataframe(data)

        # Calculate indicator based on type and get actual params used
        actual_params: dict
        if indicator_type == IndicatorType.SMA:
            result_values, actual_params = self._calculate_sma(df, params)
        elif indicator_type == IndicatorType.EMA:
            result_values, actual_params = self._calculate_ema(df, params)
        elif indicator_type == IndicatorType.RSI:
            result_values, actual_params = self._calculate_rsi(df, params)
        elif indicator_type == IndicatorType.MACD:
            result_values, actual_params = self._calculate_macd(df, params)
        elif indicator_type == IndicatorType.BB:
            result_values, actual_params = self._calculate_bb(df, params)
        elif indicator_type == IndicatorType.ATR:
            result_values, actual_params = self._calculate_atr(df, params)
        elif indicator_type == IndicatorType.STOCH:
            result_values, actual_params = self._calculate_stoch(df, params)
        elif indicator_type == IndicatorType.VWAP:
            result_values, actual_params = self._calculate_vwap(df, params)
        else:
            raise NotImplementedError(f"Indicator type {indicator_type} not supported")

        return IndicatorResult(
            indicator_type=indicator_type,
            values=result_values,
            timestamp=datetime.now(timezone.utc),
            parameters=actual_params
        )

    async def calculate_batch(
        self, indicators: list[dict], data: list[OHLCV]
    ) -> list[IndicatorResult]:
        """Calculate multiple indicators efficiently in batch.

        Args:
            indicators: List of indicator specifications with 'indicator_type' and 'params'
            data: OHLCV data to calculate indicators on

        Returns:
            List of IndicatorResults
        """
        if not indicators:
            return []

        results = []
        for indicator_spec in indicators:
            indicator_type = indicator_spec["indicator_type"]
            params = indicator_spec.get("params", {})

            result = await self.calculate(indicator_type, data, params)
            results.append(result)

        return results

    def _ohlcv_to_dataframe(self, data: list[OHLCV]) -> pd.DataFrame:
        """Convert list of OHLCV entities to pandas DataFrame.

        Args:
            data: List of OHLCV candles

        Returns:
            DataFrame with columns: open, high, low, close, volume
        """
        rows = []
        for candle in data:
            rows.append({
                "open": float(candle.open),
                "high": float(candle.high),
                "low": float(candle.low),
                "close": float(candle.close),
                "volume": float(candle.volume),
                "timestamp": candle.timestamp
            })

        df = pd.DataFrame(rows)
        df.set_index("timestamp", inplace=True)
        return df

    def _calculate_sma(self, df: pd.DataFrame, params: dict) -> tuple[dict[str, list[Decimal]], dict]:
        """Calculate Simple Moving Average.

        Args:
            df: OHLCV DataFrame
            params: {"period": int}

        Returns:
            Tuple of (Dictionary with "sma" key, actual params used)
        """
        period = params.get("period", 20)

        sma_series = df["close"].rolling(window=period).mean()

        result = {
            "sma": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in sma_series
            ]
        }

        return result, {"period": period}

    def _calculate_ema(self, df: pd.DataFrame, params: dict) -> tuple[dict[str, list[Decimal]], dict]:
        """Calculate Exponential Moving Average.

        Args:
            df: OHLCV DataFrame
            params: {"period": int}

        Returns:
            Tuple of (Dictionary with "ema" key, actual params used)
        """
        period = params.get("period", 12)

        ema_series = df["close"].ewm(span=period, adjust=False).mean()

        result = {
            "ema": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in ema_series
            ]
        }

        return result, {"period": period}

    def _calculate_rsi(self, df: pd.DataFrame, params: dict) -> tuple[dict[str, list[Decimal]], dict]:
        """Calculate Relative Strength Index.

        Args:
            df: OHLCV DataFrame
            params: {"period": int}, default 14

        Returns:
            Tuple of (Dictionary with "rsi" key, actual params used)
        """
        period = params.get("period", 14)

        # Calculate price changes
        delta = df["close"].diff()

        # Separate gains and losses
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()

        # Calculate RS and RSI
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))

        result = {
            "rsi": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in rsi
            ]
        }

        return result, {"period": period}

    def _calculate_macd(self, df: pd.DataFrame, params: dict) -> tuple[dict[str, list[Decimal]], dict]:
        """Calculate MACD (Moving Average Convergence Divergence).

        Args:
            df: OHLCV DataFrame
            params: {"fast": int, "slow": int, "signal": int}

        Returns:
            Tuple of (Dictionary with "macd", "signal", "histogram" keys, actual params used)
        """
        fast = params.get("fast", 12)
        slow = params.get("slow", 26)
        signal_period = params.get("signal", 9)

        # Calculate EMAs
        ema_fast = df["close"].ewm(span=fast, adjust=False).mean()
        ema_slow = df["close"].ewm(span=slow, adjust=False).mean()

        # MACD line
        macd_line = ema_fast - ema_slow

        # Signal line
        signal_line = macd_line.ewm(span=signal_period, adjust=False).mean()

        # Histogram
        histogram = macd_line - signal_line

        result = {
            "macd": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in macd_line
            ],
            "signal": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in signal_line
            ],
            "histogram": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in histogram
            ]
        }

        return result, {"fast": fast, "slow": slow, "signal": signal_period}

    def _calculate_bb(self, df: pd.DataFrame, params: dict) -> tuple[dict[str, list[Decimal]], dict]:
        """Calculate Bollinger Bands.

        Args:
            df: OHLCV DataFrame
            params: {"period": int, "std_dev": float}

        Returns:
            Tuple of (Dictionary with "upper", "middle", "lower" keys, actual params used)
        """
        period = params.get("period", 20)
        std_dev = params.get("std_dev", 2.0)

        # Middle band (SMA)
        middle = df["close"].rolling(window=period).mean()

        # Standard deviation
        std = df["close"].rolling(window=period).std()

        # Upper and lower bands
        upper = middle + (std * std_dev)
        lower = middle - (std * std_dev)

        result = {
            "upper": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in upper
            ],
            "middle": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in middle
            ],
            "lower": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in lower
            ]
        }

        return result, {"period": period, "std_dev": std_dev}

    def _calculate_atr(self, df: pd.DataFrame, params: dict) -> tuple[dict[str, list[Decimal]], dict]:
        """Calculate Average True Range.

        Args:
            df: OHLCV DataFrame
            params: {"period": int}

        Returns:
            Tuple of (Dictionary with "atr" key, actual params used)
        """
        period = params.get("period", 14)

        # Calculate True Range
        high_low = df["high"] - df["low"]
        high_close = np.abs(df["high"] - df["close"].shift())
        low_close = np.abs(df["low"] - df["close"].shift())

        true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)

        # Calculate ATR (moving average of True Range)
        atr = true_range.rolling(window=period).mean()

        result = {
            "atr": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in atr
            ]
        }

        return result, {"period": period}

    def _calculate_stoch(self, df: pd.DataFrame, params: dict) -> tuple[dict[str, list[Decimal]], dict]:
        """Calculate Stochastic Oscillator.

        Args:
            df: OHLCV DataFrame
            params: {"k_period": int, "d_period": int}

        Returns:
            Tuple of (Dictionary with "k" and "d" keys, actual params used)
        """
        k_period = params.get("k_period", 14)
        d_period = params.get("d_period", 3)

        # Calculate %K
        low_min = df["low"].rolling(window=k_period).min()
        high_max = df["high"].rolling(window=k_period).max()

        k = 100 * ((df["close"] - low_min) / (high_max - low_min))

        # Calculate %D (moving average of %K)
        d = k.rolling(window=d_period).mean()

        result = {
            "k": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in k
            ],
            "d": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in d
            ]
        }

        return result, {"k_period": k_period, "d_period": d_period}

    def _calculate_vwap(self, df: pd.DataFrame, params: dict) -> tuple[dict[str, list[Decimal]], dict]:
        """Calculate Volume Weighted Average Price.

        Args:
            df: OHLCV DataFrame
            params: {} (no parameters needed)

        Returns:
            Tuple of (Dictionary with "vwap" key, actual params used)
        """
        # Typical price
        typical_price = (df["high"] + df["low"] + df["close"]) / 3

        # Cumulative typical price * volume
        cumulative_tpv = (typical_price * df["volume"]).cumsum()

        # Cumulative volume
        cumulative_volume = df["volume"].cumsum()

        # VWAP
        vwap = cumulative_tpv / cumulative_volume

        result = {
            "vwap": [
                Decimal(str(val)) if pd.notna(val) else None
                for val in vwap
            ]
        }

        return result, {}
