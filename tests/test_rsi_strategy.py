"""RSI戦略実装のテスト (タスク 26.1).

RSI（相対力指数）に基づく取引戦略をテストする。
- RSIが設定された売られすぎ閾値を下回ったとき、BUYシグナルを生成する
- RSIが設定された買われすぎ閾値を上回ったとき、SELLシグナルを生成する
- パラメータの検証（期間、閾値の妥当性）をテストする
"""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import Signal, SignalType
from src.domain.value_objects.indicator_type import IndicatorType
from src.domain.value_objects.timeframe import Timeframe
from src.frameworks.strategies.rsi_strategy import RSIStrategy
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def currency_pair() -> CurrencyPair:
    """テスト用通貨ペア."""
    return CurrencyPair(base="BTC", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def mock_indicator_calculator() -> IndicatorCalculator:
    """モック指標計算機."""
    return AsyncMock(spec=IndicatorCalculator)


@pytest.fixture
def rsi_strategy(currency_pair: CurrencyPair, mock_indicator_calculator: IndicatorCalculator) -> RSIStrategy:
    """テスト対象のRSI戦略インスタンス."""
    return RSIStrategy(
        strategy_id="rsi-strategy-1",
        currency_pair=currency_pair,
        timeframe=Timeframe.M15,
        rsi_period=14,
        oversold_threshold=30.0,
        overbought_threshold=70.0,
        indicator_calculator=mock_indicator_calculator,
    )


@pytest.fixture
def sample_ohlcv_data(currency_pair: CurrencyPair) -> list[OHLCV]:
    """テスト用OHLCVデータ（20本分）."""
    base_time = datetime.now(timezone.utc) - timedelta(hours=5)
    data = []
    for i in range(20):
        timestamp = base_time + timedelta(minutes=15 * i)
        price = Decimal("5000000") + Decimal(str(i * 10000))
        data.append(OHLCV(
            currency_pair=currency_pair,
            timeframe=Timeframe.M15,
            open=price,
            high=price + Decimal("5000"),
            low=price - Decimal("5000"),
            close=price,
            volume=Decimal("1.5"),
            timestamp=timestamp,
            is_closed=True,
        ))
    return data


# ---------------------------------------------------------------------------
# テストクラス: RSIStrategyの初期化
# ---------------------------------------------------------------------------


class TestRSIStrategyInitialization:
    """RSI戦略の初期化テスト."""

    def test_戦略IDが正しく設定される(self, rsi_strategy: RSIStrategy):
        """strategy_idが設定通りであること."""
        assert rsi_strategy.strategy_id == "rsi-strategy-1"

    def test_戦略名がRSIStrategyであること(self, rsi_strategy: RSIStrategy):
        """nameが'RSI Strategy'であること."""
        assert rsi_strategy.name == "RSI Strategy"

    def test_通貨ペアが正しく設定される(self, rsi_strategy: RSIStrategy, currency_pair: CurrencyPair):
        """target_pairsに通貨ペアが含まれること."""
        assert currency_pair in rsi_strategy.target_pairs

    def test_タイムフレームが正しく設定される(self, rsi_strategy: RSIStrategy):
        """target_timeframesにM15が含まれること."""
        assert Timeframe.M15 in rsi_strategy.target_timeframes

    def test_RSI期間パラメータが設定される(self, rsi_strategy: RSIStrategy):
        """rsi_periodパラメータが14に設定されること."""
        assert rsi_strategy.parameters["rsi_period"].value == 14

    def test_売られすぎ閾値パラメータが設定される(self, rsi_strategy: RSIStrategy):
        """oversold_thresholdパラメータが30.0に設定されること."""
        assert rsi_strategy.parameters["oversold_threshold"].value == 30.0

    def test_買われすぎ閾値パラメータが設定される(self, rsi_strategy: RSIStrategy):
        """overbought_thresholdパラメータが70.0に設定されること."""
        assert rsi_strategy.parameters["overbought_threshold"].value == 70.0

    def test_デフォルトで有効状態である(self, rsi_strategy: RSIStrategy):
        """is_activeがデフォルトでTrueであること."""
        assert rsi_strategy.is_active is True


# ---------------------------------------------------------------------------
# テストクラス: パラメータ検証
# ---------------------------------------------------------------------------


class TestRSIStrategyParameterValidation:
    """RSI戦略のパラメータ検証テスト."""

    def test_有効なパラメータは検証に通る(self, rsi_strategy: RSIStrategy):
        """デフォルトパラメータ（期間14, 閾値30/70）が有効であること."""
        assert rsi_strategy.validate_parameters() is True

    def test_売られすぎ閾値が買われすぎ閾値より低い場合は有効(
        self,
        currency_pair: CurrencyPair,
        mock_indicator_calculator: IndicatorCalculator,
    ):
        """oversold < overboughtの場合、有効であること."""
        strategy = RSIStrategy(
            strategy_id="test",
            currency_pair=currency_pair,
            timeframe=Timeframe.M15,
            rsi_period=14,
            oversold_threshold=25.0,
            overbought_threshold=75.0,
            indicator_calculator=mock_indicator_calculator,
        )
        assert strategy.validate_parameters() is True

    def test_売られすぎ閾値が買われすぎ閾値以上の場合は無効(
        self,
        currency_pair: CurrencyPair,
        mock_indicator_calculator: IndicatorCalculator,
    ):
        """oversold >= overboughtの場合、無効であること."""
        strategy = RSIStrategy(
            strategy_id="test",
            currency_pair=currency_pair,
            timeframe=Timeframe.M15,
            rsi_period=14,
            oversold_threshold=70.0,
            overbought_threshold=30.0,
            indicator_calculator=mock_indicator_calculator,
        )
        assert strategy.validate_parameters() is False

    def test_RSI期間が1未満の場合は無効(
        self,
        currency_pair: CurrencyPair,
        mock_indicator_calculator: IndicatorCalculator,
    ):
        """rsi_period < 1の場合、無効であること."""
        strategy = RSIStrategy(
            strategy_id="test",
            currency_pair=currency_pair,
            timeframe=Timeframe.M15,
            rsi_period=0,
            oversold_threshold=30.0,
            overbought_threshold=70.0,
            indicator_calculator=mock_indicator_calculator,
        )
        assert strategy.validate_parameters() is False


# ---------------------------------------------------------------------------
# テストクラス: シグナル生成
# ---------------------------------------------------------------------------


class TestRSIStrategySignalGeneration:
    """RSI戦略のシグナル生成テスト."""

    @pytest.mark.asyncio
    async def test_データ不足の場合はNoneを返す(
        self,
        rsi_strategy: RSIStrategy,
        currency_pair: CurrencyPair,
    ):
        """RSI期間に満たないデータではNoneを返す."""
        short_data = [
            OHLCV(
                currency_pair=currency_pair,
                timeframe=Timeframe.M15,
                open=Decimal("5000000"),
                high=Decimal("5010000"),
                low=Decimal("4990000"),
                close=Decimal("5000000"),
                volume=Decimal("1.0"),
                timestamp=datetime.now(timezone.utc),
                is_closed=True,
            )
        ]
        result = await rsi_strategy.evaluate(short_data)
        assert result is None

    @pytest.mark.asyncio
    async def test_RSIが売られすぎ閾値を下回ったときBUYシグナルを生成する(
        self,
        rsi_strategy: RSIStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """RSI < oversold_thresholdのとき、BUYシグナルを返す."""
        from src.domain.entities.strategy import IndicatorResult

        # RSI値が売られすぎ（25）を返すモックを設定
        mock_result = IndicatorResult(
            indicator_type=IndicatorType.RSI,
            values={"rsi": [Decimal("50"), Decimal("40"), Decimal("25")]},  # 最後が売られすぎ
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 14},
        )
        mock_indicator_calculator.calculate.return_value = mock_result

        signal = await rsi_strategy.evaluate(sample_ohlcv_data)

        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.strategy_id == "rsi-strategy-1"
        assert signal.confidence > 0.0

    @pytest.mark.asyncio
    async def test_RSIが買われすぎ閾値を上回ったときSELLシグナルを生成する(
        self,
        rsi_strategy: RSIStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """RSI > overbought_thresholdのとき、SELLシグナルを返す."""
        from src.domain.entities.strategy import IndicatorResult

        # RSI値が買われすぎ（75）を返すモックを設定
        mock_result = IndicatorResult(
            indicator_type=IndicatorType.RSI,
            values={"rsi": [Decimal("50"), Decimal("60"), Decimal("75")]},  # 最後が買われすぎ
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 14},
        )
        mock_indicator_calculator.calculate.return_value = mock_result

        signal = await rsi_strategy.evaluate(sample_ohlcv_data)

        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.strategy_id == "rsi-strategy-1"
        assert signal.confidence > 0.0

    @pytest.mark.asyncio
    async def test_RSIが中立範囲内の場合はNoneを返す(
        self,
        rsi_strategy: RSIStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """RSIが30〜70の中立範囲内（例：50）のとき、Noneを返す."""
        from src.domain.entities.strategy import IndicatorResult

        mock_result = IndicatorResult(
            indicator_type=IndicatorType.RSI,
            values={"rsi": [Decimal("45"), Decimal("50"), Decimal("55")]},  # 中立
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 14},
        )
        mock_indicator_calculator.calculate.return_value = mock_result

        signal = await rsi_strategy.evaluate(sample_ohlcv_data)
        assert signal is None

    @pytest.mark.asyncio
    async def test_指標計算エラー時はNoneを返す(
        self,
        rsi_strategy: RSIStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """指標計算が例外を発生させた場合、Noneを返す."""
        mock_indicator_calculator.calculate.side_effect = Exception("計算エラー")

        signal = await rsi_strategy.evaluate(sample_ohlcv_data)
        assert signal is None

    @pytest.mark.asyncio
    async def test_BUYシグナルには通貨ペアが含まれる(
        self,
        rsi_strategy: RSIStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
        currency_pair: CurrencyPair,
    ):
        """BUYシグナルが正しい通貨ペアを持つこと."""
        from src.domain.entities.strategy import IndicatorResult

        mock_result = IndicatorResult(
            indicator_type=IndicatorType.RSI,
            values={"rsi": [Decimal("50"), Decimal("35"), Decimal("20")]},
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 14},
        )
        mock_indicator_calculator.calculate.return_value = mock_result

        signal = await rsi_strategy.evaluate(sample_ohlcv_data)

        assert signal is not None
        assert signal.currency_pair == currency_pair

    @pytest.mark.asyncio
    async def test_RSI値が空リストの場合はNoneを返す(
        self,
        rsi_strategy: RSIStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """RSI計算結果が空の場合、Noneを返す."""
        from src.domain.entities.strategy import IndicatorResult

        mock_result = IndicatorResult(
            indicator_type=IndicatorType.RSI,
            values={"rsi": []},  # 空
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 14},
        )
        mock_indicator_calculator.calculate.return_value = mock_result

        signal = await rsi_strategy.evaluate(sample_ohlcv_data)
        assert signal is None
