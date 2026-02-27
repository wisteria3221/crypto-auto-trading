"""EMAクロスオーバー戦略実装のテスト (タスク 26.1).

EMA（指数移動平均）クロスオーバーに基づく取引戦略をテストする。
- 短期EMAが長期EMAを上抜けたとき（ゴールデンクロス）、BUYシグナルを生成する
- 短期EMAが長期EMAを下抜けたとき（デッドクロス）、SELLシグナルを生成する
- SMAクロスオーバーと同様のクロスオーバー検出ロジックをEMAで実現する
"""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import Signal, SignalType, IndicatorResult
from src.domain.value_objects.indicator_type import IndicatorType
from src.domain.value_objects.timeframe import Timeframe
from src.frameworks.strategies.ema_crossover_strategy import EMACrossoverStrategy
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator


# ---------------------------------------------------------------------------
# フィクスチャ
# ---------------------------------------------------------------------------


@pytest.fixture
def currency_pair() -> CurrencyPair:
    """テスト用通貨ペア."""
    return CurrencyPair(base="ETH", quote="JPY", exchange_id="coincheck")


@pytest.fixture
def mock_indicator_calculator() -> IndicatorCalculator:
    """モック指標計算機."""
    return AsyncMock(spec=IndicatorCalculator)


@pytest.fixture
def ema_crossover_strategy(
    currency_pair: CurrencyPair,
    mock_indicator_calculator: IndicatorCalculator,
) -> EMACrossoverStrategy:
    """テスト対象のEMAクロスオーバー戦略インスタンス."""
    return EMACrossoverStrategy(
        strategy_id="ema-crossover-1",
        currency_pair=currency_pair,
        timeframe=Timeframe.H1,
        short_period=12,
        long_period=26,
        indicator_calculator=mock_indicator_calculator,
    )


@pytest.fixture
def sample_ohlcv_data(currency_pair: CurrencyPair) -> list[OHLCV]:
    """テスト用OHLCVデータ（30本分）."""
    base_time = datetime.now(timezone.utc) - timedelta(hours=30)
    data = []
    for i in range(30):
        timestamp = base_time + timedelta(hours=i)
        price = Decimal("300000") + Decimal(str(i * 1000))
        data.append(OHLCV(
            currency_pair=currency_pair,
            timeframe=Timeframe.H1,
            open=price,
            high=price + Decimal("500"),
            low=price - Decimal("500"),
            close=price,
            volume=Decimal("10.0"),
            timestamp=timestamp,
            is_closed=True,
        ))
    return data


# ---------------------------------------------------------------------------
# テストクラス: EMACrossoverStrategyの初期化
# ---------------------------------------------------------------------------


class TestEMACrossoverStrategyInitialization:
    """EMAクロスオーバー戦略の初期化テスト."""

    def test_戦略IDが正しく設定される(self, ema_crossover_strategy: EMACrossoverStrategy):
        """strategy_idが設定通りであること."""
        assert ema_crossover_strategy.strategy_id == "ema-crossover-1"

    def test_戦略名がEMA_Crossoverであること(self, ema_crossover_strategy: EMACrossoverStrategy):
        """nameが'EMA Crossover'であること."""
        assert ema_crossover_strategy.name == "EMA Crossover"

    def test_短期期間パラメータが設定される(self, ema_crossover_strategy: EMACrossoverStrategy):
        """short_periodパラメータが12に設定されること."""
        assert ema_crossover_strategy.parameters["short_period"].value == 12

    def test_長期期間パラメータが設定される(self, ema_crossover_strategy: EMACrossoverStrategy):
        """long_periodパラメータが26に設定されること."""
        assert ema_crossover_strategy.parameters["long_period"].value == 26

    def test_通貨ペアが正しく設定される(
        self,
        ema_crossover_strategy: EMACrossoverStrategy,
        currency_pair: CurrencyPair,
    ):
        """target_pairsに通貨ペアが含まれること."""
        assert currency_pair in ema_crossover_strategy.target_pairs

    def test_デフォルトで有効状態である(self, ema_crossover_strategy: EMACrossoverStrategy):
        """is_activeがデフォルトでTrueであること."""
        assert ema_crossover_strategy.is_active is True


# ---------------------------------------------------------------------------
# テストクラス: パラメータ検証
# ---------------------------------------------------------------------------


class TestEMACrossoverStrategyParameterValidation:
    """EMAクロスオーバー戦略のパラメータ検証テスト."""

    def test_有効なパラメータは検証に通る(self, ema_crossover_strategy: EMACrossoverStrategy):
        """short_period < long_periodの場合、有効であること."""
        assert ema_crossover_strategy.validate_parameters() is True

    def test_短期期間が長期期間以上の場合は無効(
        self,
        currency_pair: CurrencyPair,
        mock_indicator_calculator: IndicatorCalculator,
    ):
        """short_period >= long_periodの場合、無効であること."""
        strategy = EMACrossoverStrategy(
            strategy_id="test",
            currency_pair=currency_pair,
            timeframe=Timeframe.H1,
            short_period=26,
            long_period=12,
            indicator_calculator=mock_indicator_calculator,
        )
        assert strategy.validate_parameters() is False

    def test_同じ期間は無効(
        self,
        currency_pair: CurrencyPair,
        mock_indicator_calculator: IndicatorCalculator,
    ):
        """short_period == long_periodの場合、無効であること."""
        strategy = EMACrossoverStrategy(
            strategy_id="test",
            currency_pair=currency_pair,
            timeframe=Timeframe.H1,
            short_period=20,
            long_period=20,
            indicator_calculator=mock_indicator_calculator,
        )
        assert strategy.validate_parameters() is False


# ---------------------------------------------------------------------------
# テストクラス: シグナル生成
# ---------------------------------------------------------------------------


class TestEMACrossoverStrategySignalGeneration:
    """EMAクロスオーバー戦略のシグナル生成テスト."""

    @pytest.mark.asyncio
    async def test_データ不足の場合はNoneを返す(
        self,
        ema_crossover_strategy: EMACrossoverStrategy,
        currency_pair: CurrencyPair,
    ):
        """long_period + 2未満のデータではNoneを返す."""
        short_data = [
            OHLCV(
                currency_pair=currency_pair,
                timeframe=Timeframe.H1,
                open=Decimal("300000"),
                high=Decimal("305000"),
                low=Decimal("295000"),
                close=Decimal("300000"),
                volume=Decimal("1.0"),
                timestamp=datetime.now(timezone.utc),
                is_closed=True,
            )
        ]
        result = await ema_crossover_strategy.evaluate(short_data)
        assert result is None

    @pytest.mark.asyncio
    async def test_ゴールデンクロス検出でBUYシグナルを生成する(
        self,
        ema_crossover_strategy: EMACrossoverStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """短期EMAが長期EMAを上抜け（ゴールデンクロス）でBUYシグナルを返す."""
        # 短期EMAが長期EMAを上抜けたシナリオ
        short_ema_result = IndicatorResult(
            indicator_type=IndicatorType.EMA,
            values={"ema": [Decimal("300000"), Decimal("299000"), Decimal("301000")]},  # 前回: 299 < 長期, 今回: 301 > 長期
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 12},
        )
        long_ema_result = IndicatorResult(
            indicator_type=IndicatorType.EMA,
            values={"ema": [Decimal("300500"), Decimal("300000"), Decimal("300000")]},  # 長期は安定
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 26},
        )

        # side_effect で呼び出し順に応じて異なる値を返す
        mock_indicator_calculator.calculate.side_effect = [
            short_ema_result,
            long_ema_result,
        ]

        signal = await ema_crossover_strategy.evaluate(sample_ohlcv_data)

        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.strategy_id == "ema-crossover-1"

    @pytest.mark.asyncio
    async def test_デッドクロス検出でSELLシグナルを生成する(
        self,
        ema_crossover_strategy: EMACrossoverStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """短期EMAが長期EMAを下抜け（デッドクロス）でSELLシグナルを返す."""
        # 短期EMAが長期EMAを下抜けたシナリオ
        short_ema_result = IndicatorResult(
            indicator_type=IndicatorType.EMA,
            values={"ema": [Decimal("300500"), Decimal("300100"), Decimal("299000")]},  # 今回: 299 < 長期
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 12},
        )
        long_ema_result = IndicatorResult(
            indicator_type=IndicatorType.EMA,
            values={"ema": [Decimal("300000"), Decimal("300000"), Decimal("300000")]},  # 長期は安定
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 26},
        )

        mock_indicator_calculator.calculate.side_effect = [
            short_ema_result,
            long_ema_result,
        ]

        signal = await ema_crossover_strategy.evaluate(sample_ohlcv_data)

        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.strategy_id == "ema-crossover-1"

    @pytest.mark.asyncio
    async def test_クロスオーバーなし場合はNoneを返す(
        self,
        ema_crossover_strategy: EMACrossoverStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """クロスオーバーが発生していない場合、Noneを返す."""
        # 短期EMAが長期EMAを上回り続けている（クロスなし）
        short_ema_result = IndicatorResult(
            indicator_type=IndicatorType.EMA,
            values={"ema": [Decimal("301000"), Decimal("301500"), Decimal("302000")]},
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 12},
        )
        long_ema_result = IndicatorResult(
            indicator_type=IndicatorType.EMA,
            values={"ema": [Decimal("300000"), Decimal("300000"), Decimal("300000")]},
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 26},
        )

        mock_indicator_calculator.calculate.side_effect = [
            short_ema_result,
            long_ema_result,
        ]

        signal = await ema_crossover_strategy.evaluate(sample_ohlcv_data)
        assert signal is None

    @pytest.mark.asyncio
    async def test_指標計算エラー時はNoneを返す(
        self,
        ema_crossover_strategy: EMACrossoverStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """指標計算が例外を発生させた場合、Noneを返す."""
        mock_indicator_calculator.calculate.side_effect = Exception("EMA計算エラー")

        signal = await ema_crossover_strategy.evaluate(sample_ohlcv_data)
        assert signal is None

    @pytest.mark.asyncio
    async def test_シグナルにメタデータが含まれる(
        self,
        ema_crossover_strategy: EMACrossoverStrategy,
        mock_indicator_calculator: IndicatorCalculator,
        sample_ohlcv_data: list[OHLCV],
    ):
        """生成されたシグナルにEMA値と期間情報がメタデータとして含まれること."""
        short_ema_result = IndicatorResult(
            indicator_type=IndicatorType.EMA,
            values={"ema": [Decimal("300000"), Decimal("299000"), Decimal("301000")]},
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 12},
        )
        long_ema_result = IndicatorResult(
            indicator_type=IndicatorType.EMA,
            values={"ema": [Decimal("300500"), Decimal("300000"), Decimal("300000")]},
            timestamp=datetime.now(timezone.utc),
            parameters={"period": 26},
        )

        mock_indicator_calculator.calculate.side_effect = [
            short_ema_result,
            long_ema_result,
        ]

        signal = await ema_crossover_strategy.evaluate(sample_ohlcv_data)

        assert signal is not None
        assert "short_ema" in signal.metadata
        assert "long_ema" in signal.metadata
        assert "crossover_type" in signal.metadata
        assert signal.metadata["crossover_type"] == "golden_cross"
