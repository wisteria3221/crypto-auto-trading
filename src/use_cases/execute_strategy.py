"""ExecuteStrategyUseCase - 取引戦略実行ユースケース (Task 12.1, 12.2).

このユースケースは以下の責務を持つ:
- MarketDataUpdated イベントを受けてアクティブな戦略を評価する
- 各戦略に対して必要なマーケットデータと指標を集約する
- 戦略評価によるシグナルを生成し SignalGenerated イベントを発行する
- 戦略の動的切替 (有効/無効) をサポートする
"""
import logging
from datetime import datetime, timezone

from src.domain.entities.market_data import CurrencyPair, OHLCV
from src.domain.entities.strategy import Signal, TradingStrategy
from src.domain.events.domain_events import MarketDataUpdated, SignalGenerated
from src.domain.value_objects.timeframe import Timeframe
from src.use_cases.interfaces.event_publisher import EventPublisher
from src.use_cases.interfaces.indicator_calculator import IndicatorCalculator
from src.use_cases.interfaces.repositories import MarketDataRepository
from src.use_cases.interfaces.strategy_registry import StrategyRegistry

logger = logging.getLogger(__name__)

# OHLCVデータ取得時に遡る期間(秒)。30日分を目安とする。
_OHLCV_LOOKBACK_SECONDS = 60 * 60 * 24 * 30


class ExecuteStrategyUseCase:
    """取引戦略実行ユースケース.

    マーケットデータ更新イベントを受け取り、アクティブなすべての戦略を評価して
    売買シグナルを生成する。
    """

    def __init__(
        self,
        strategy_registry: StrategyRegistry,
        market_data_repository: MarketDataRepository,
        indicator_calculator: IndicatorCalculator,
        event_publisher: EventPublisher,
    ) -> None:
        """ユースケースを初期化する.

        Args:
            strategy_registry: 戦略の登録・取得を管理するレジストリ
            market_data_repository: マーケットデータの永続化リポジトリ
            indicator_calculator: テクニカル指標の計算機
            event_publisher: ドメインイベントのパブリッシャー
        """
        self._registry = strategy_registry
        self._repository = market_data_repository
        self._indicator_calculator = indicator_calculator
        self._event_publisher = event_publisher

    # ------------------------------------------------------------------
    # Task 12.1: アクティブな戦略を評価し、売買シグナルを生成する
    # ------------------------------------------------------------------

    async def evaluate_all_strategies(
        self, market_data_event: MarketDataUpdated
    ) -> list[Signal]:
        """MarketDataUpdated イベントを受けてアクティブな全戦略を評価する.

        処理フロー:
        1. StrategyRegistry からアクティブな戦略を取得する
        2. 各戦略に対して最新マーケットデータを集約する (Task 12.2)
        3. strategy.evaluate(ohlcv_data) でシグナルを評価する
        4. 有効なシグナルを SignalGenerated イベントとして発行する
        5. 生成されたシグナル一覧を返す

        Args:
            market_data_event: マーケットデータ更新ドメインイベント

        Returns:
            生成された有効なシグナルのリスト
        """
        active_strategies = self._registry.get_active_strategies()

        if not active_strategies:
            logger.debug("アクティブな戦略が存在しません。スキップします。")
            return []

        logger.info(
            f"{len(active_strategies)} 件のアクティブな戦略を評価します。"
            f" pair={market_data_event.pair}, timeframe={market_data_event.timeframe}"
        )

        generated_signals: list[Signal] = []

        for strategy in active_strategies:
            try:
                signal = await self._evaluate_strategy(strategy, market_data_event)
                if signal is not None:
                    generated_signals.append(signal)
            except Exception as exc:
                logger.error(
                    f"戦略 '{strategy.strategy_id}' の評価中にエラーが発生しました: {exc}",
                    exc_info=True,
                )
                # 1つの戦略のエラーで他の戦略の評価を停止しない

        return generated_signals

    async def _evaluate_strategy(
        self,
        strategy: TradingStrategy,
        market_data_event: MarketDataUpdated,
    ) -> Signal | None:
        """単一の戦略を評価してシグナルを返す.

        Args:
            strategy: 評価対象の戦略
            market_data_event: マーケットデータ更新イベント

        Returns:
            有効なシグナル、またはシグナルなし/無効の場合は None
        """
        # Task 12.2: マーケットデータと指標を集約する
        ohlcv_data = await self._aggregate_market_data(strategy, market_data_event)

        # 戦略を評価する
        signal = await strategy.evaluate(ohlcv_data)

        if signal is None:
            logger.debug(
                f"戦略 '{strategy.strategy_id}' はシグナルを生成しませんでした。"
            )
            return None

        # シグナルの有効性を検証する
        if not signal.is_valid():
            logger.debug(
                f"戦略 '{strategy.strategy_id}' が生成したシグナルは無効です"
                f" (confidence={signal.confidence})。スキップします。"
            )
            return None

        # 有効なシグナルを発行する
        event = SignalGenerated(signal=signal)
        await self._event_publisher.publish(event)

        logger.info(
            f"シグナルを生成しました: strategy={strategy.strategy_id},"
            f" type={signal.signal_type.value},"
            f" pair={signal.currency_pair.symbol},"
            f" confidence={signal.confidence:.3f}"
        )

        return signal

    # ------------------------------------------------------------------
    # Task 12.2: 戦略評価に必要なマーケットデータと指標を集約する
    # ------------------------------------------------------------------

    async def _aggregate_market_data(
        self,
        strategy: TradingStrategy,
        market_data_event: MarketDataUpdated,
    ) -> list[OHLCV]:
        """戦略評価に必要なOHLCVデータを集約する.

        戦略が保有する target_pairs と target_timeframes に基づき、
        リポジトリから必要なデータを取得して結合する。

        Args:
            strategy: 評価対象の戦略
            market_data_event: マーケットデータ更新イベント

        Returns:
            集約されたOHLCVデータのリスト
        """
        now = datetime.now(timezone.utc)
        lookback_seconds = _OHLCV_LOOKBACK_SECONDS

        # イベントのタイムスタンプが利用可能な場合はそれを基準にする
        reference_time = market_data_event.timestamp or now

        from datetime import timedelta
        start_time = reference_time - timedelta(seconds=lookback_seconds)

        all_ohlcv: list[OHLCV] = []

        # 戦略対象の通貨ペアとタイムフレームの全組み合わせでデータを取得する
        target_pairs = strategy.target_pairs or []
        target_timeframes = strategy.target_timeframes or []

        # 対象ペア・タイムフレームがない場合は空を返す
        if not target_pairs or not target_timeframes:
            logger.warning(
                f"戦略 '{strategy.strategy_id}' に target_pairs または"
                " target_timeframes が設定されていません。"
            )
            return all_ohlcv

        for pair in target_pairs:
            for timeframe in target_timeframes:
                try:
                    ohlcv_list = await self._repository.get_ohlcv(
                        pair=pair,
                        timeframe=timeframe,
                        start=start_time,
                        end=reference_time,
                    )
                    all_ohlcv.extend(ohlcv_list)
                    logger.debug(
                        f"OHLCVデータを取得しました: pair={pair.symbol},"
                        f" timeframe={timeframe},"
                        f" count={len(ohlcv_list)}"
                    )
                except Exception as exc:
                    logger.error(
                        f"OHLCVデータ取得中にエラー: pair={pair.symbol},"
                        f" timeframe={timeframe}: {exc}",
                        exc_info=True,
                    )

        return all_ohlcv

    # ------------------------------------------------------------------
    # 戦略管理メソッド
    # ------------------------------------------------------------------

    async def register_strategy(self, strategy: TradingStrategy) -> None:
        """戦略をバリデーション後にレジストリへ登録する.

        処理フロー:
        1. strategy.validate_parameters() でパラメータ検証
        2. 検証を通過した場合のみ StrategyRegistry に登録する
        3. 検証失敗時はログに記録して終了する

        Args:
            strategy: 登録する TradingStrategy インスタンス
        """
        if not strategy.validate_parameters():
            logger.warning(
                f"戦略 '{strategy.strategy_id}' のパラメータ検証が失敗しました。"
                " 登録をスキップします。"
            )
            return

        self._registry.register(strategy)
        logger.info(
            f"戦略を登録しました: id={strategy.strategy_id}, name={strategy.name}"
        )

    async def update_strategy_parameters(
        self, strategy_id: str, params: dict
    ) -> None:
        """既存の戦略パラメータを更新する.

        処理フロー:
        1. StrategyRegistry から戦略を取得する
        2. 戦略が存在しない場合は何もせず終了する
        3. 指定されたパラメータを更新する
        4. updated_at を現在時刻に更新する
        5. 更新した戦略をレジストリに再登録する

        Args:
            strategy_id: 更新対象の戦略 ID
            params: 更新するパラメータのキーと値のマッピング
        """
        strategy = self._registry.get(strategy_id)
        if strategy is None:
            logger.warning(
                f"戦略 '{strategy_id}' が見つかりません。パラメータ更新をスキップします。"
            )
            return

        # パラメータを更新する
        for key, value in params.items():
            if key in strategy.parameters:
                strategy.parameters[key].value = value
            else:
                logger.debug(
                    f"戦略 '{strategy_id}' にパラメータ '{key}' が存在しません。スキップします。"
                )

        # updated_at を更新する
        strategy.updated_at = datetime.now(timezone.utc)

        # レジストリに再登録する
        self._registry.register(strategy)

        logger.info(
            f"戦略パラメータを更新しました: id={strategy_id}, params={params}"
        )

    async def toggle_strategy(self, strategy_id: str, is_active: bool) -> None:
        """戦略の有効/無効を切り替える (動的切替).

        システム全体を停止することなく、実行時に戦略を有効化・無効化できる。

        処理フロー:
        1. StrategyRegistry から戦略を取得する
        2. 戦略が存在しない場合は何もせず終了する
        3. is_active フラグを更新する
        4. 更新した戦略をレジストリに再登録する

        Args:
            strategy_id: 切り替え対象の戦略 ID
            is_active: True で有効化、False で無効化
        """
        strategy = self._registry.get(strategy_id)
        if strategy is None:
            logger.warning(
                f"戦略 '{strategy_id}' が見つかりません。切替をスキップします。"
            )
            return

        old_status = strategy.is_active
        strategy.is_active = is_active
        strategy.updated_at = datetime.now(timezone.utc)

        self._registry.register(strategy)

        action = "有効化" if is_active else "無効化"
        logger.info(
            f"戦略を{action}しました: id={strategy_id},"
            f" is_active: {old_status} -> {is_active}"
        )
