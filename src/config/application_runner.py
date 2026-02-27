"""ApplicationRunner - アプリケーションエントリポイント (タスク 17.2).

リカバリを実行し、全サービスを起動し、グレースフルシャットダウンに対応する。

起動フロー:
1. DB / Redis 接続を確立する
2. DIコンテナをビルドする (デフォルト戦略の登録など)
3. システムリカバリを実行する (起動時の整合性チェック)
4. サービスを起動する

シャットダウンフロー:
1. グレースフルシャットダウンユースケースを実行する (進行中注文の完了待機)
2. DB / Redis 接続をクローズする
"""
from __future__ import annotations

import asyncio
import logging
import signal
from typing import Optional

logger = logging.getLogger(__name__)


class ApplicationRunner:
    """アプリケーションのライフサイクルを管理するクラス.

    startup() でリカバリを実行して全サービスを起動し、
    shutdown() でグレースフルシャットダウンと接続クローズを行う。

    Args:
        container: DIコンテナ (ApplicationContainer インスタンス)。
    """

    def __init__(self, container: object) -> None:
        """ランナーを初期化する.

        Args:
            container: ApplicationContainer インスタンス。
        """
        self._container = container
        self._shutdown_event: Optional[asyncio.Event] = None

    @property
    def container(self) -> object:
        """DIコンテナを返す."""
        return self._container

    # -------------------------------------------------------------------------
    # startup
    # -------------------------------------------------------------------------

    async def startup(self) -> bool:
        """アプリケーションを起動する.

        処理フロー:
        1. DB接続を確立する
        2. Redis接続を確立する
        3. DIコンテナをビルドする
        4. システムリカバリを実行する

        Returns:
            True: 正常起動、False: 取引停止状態で起動

        Raises:
            Exception: DB接続失敗など致命的なエラーが発生した場合
        """
        logger.info("アプリケーションを起動します。")

        # Step 1: DB接続を確立する
        logger.info("DB接続を確立します。")
        await self._container.db_connection_manager.create_pool()
        logger.info("DB接続が確立されました。")

        # Step 2: Redis接続を確立する
        logger.info("Redis接続を確立します。")
        await self._container.redis_connection_manager.connect()
        logger.info("Redis接続が確立されました。")

        # Step 3: DIコンテナをビルドする (戦略登録など)
        logger.info("DIコンテナをビルドします。")
        self._container.build()
        logger.info("DIコンテナのビルドが完了しました。")

        # Step 4: システムリカバリを実行する
        logger.info("システムリカバリを実行します。")
        recovery_result = await self._container.system_recovery_use_case.execute()
        logger.info(
            f"システムリカバリが完了しました。"
            f" ステータス: {recovery_result.status.value},"
            f" 取引停止: {recovery_result.trading_halted}"
        )

        if recovery_result.trading_halted:
            logger.warning(
                "取引停止状態で起動しました。"
                " リカバリの結果、取引は停止されています。"
            )
            return False

        logger.info("アプリケーションの起動が完了しました。")
        return True

    # -------------------------------------------------------------------------
    # shutdown
    # -------------------------------------------------------------------------

    async def shutdown(self) -> bool:
        """アプリケーションをグレースフルシャットダウンする.

        処理フロー:
        1. グレースフルシャットダウンユースケースを実行する (進行中注文の完了待機)
        2. DB接続をクローズする
        3. Redis接続をクローズする

        Returns:
            True: 全注文完了後に正常シャットダウン
            False: タイムアウトにより一部注文が未完了でシャットダウン
        """
        logger.info("アプリケーションのシャットダウンを開始します。")

        orders_completed = True

        # Step 1: グレースフルシャットダウンを実行する
        try:
            orders_completed = await self._container.graceful_shutdown_use_case.execute()
        except Exception as exc:
            logger.error(f"グレースフルシャットダウン中にエラーが発生しました: {exc}")
            orders_completed = False

        # Step 2: DB接続をクローズする (例外があっても必ず実行)
        try:
            await self._container.db_connection_manager.close_pool()
        except Exception as exc:
            logger.error(f"DB接続のクローズ中にエラーが発生しました: {exc}")

        # Step 3: Redis接続をクローズする (例外があっても必ず実行)
        try:
            await self._container.redis_connection_manager.close()
        except Exception as exc:
            logger.error(f"Redis接続のクローズ中にエラーが発生しました: {exc}")

        logger.info(
            f"アプリケーションのシャットダウンが完了しました。"
            f" 注文完了: {orders_completed}"
        )
        return orders_completed

    # -------------------------------------------------------------------------
    # シグナルハンドリング
    # -------------------------------------------------------------------------

    def setup_signal_handlers(self, loop: asyncio.AbstractEventLoop) -> None:
        """SIGTERM / SIGINT のシグナルハンドラーを登録する.

        シグナル受信時にシャットダウンイベントをセットし、
        グレースフルシャットダウンをトリガーする。

        Args:
            loop: イベントループ。
        """
        self._shutdown_event = asyncio.Event()

        def _handle_signal(sig: signal.Signals) -> None:
            logger.info(f"シグナル {sig.name} を受信しました。シャットダウンを開始します。")
            if self._shutdown_event and not self._shutdown_event.is_set():
                self._shutdown_event.set()

        loop.add_signal_handler(signal.SIGTERM, _handle_signal, signal.SIGTERM)
        loop.add_signal_handler(signal.SIGINT, _handle_signal, signal.SIGINT)
        logger.info("シグナルハンドラーを登録しました (SIGTERM, SIGINT)。")

    # -------------------------------------------------------------------------
    # run (クラスメソッド / エントリポイント)
    # -------------------------------------------------------------------------

    @classmethod
    def run(cls, settings: object) -> None:
        """アプリケーションを起動し、シグナルを待機してシャットダウンする.

        このメソッドはアプリケーションのメインエントリポイントとして使用する。
        Settings を受け取り、DIコンテナを構築して完全なライフサイクルを実行する。

        Args:
            settings: アプリケーション設定 (Settings インスタンス)。
        """
        asyncio.run(cls._async_run(settings))

    @classmethod
    async def _async_run(cls, settings: object) -> None:
        """非同期アプリケーションのメインループ.

        処理フロー:
        1. DIコンテナを構築する
        2. ApplicationRunner を初期化する
        3. シグナルハンドラーを登録する
        4. startup() を実行する
        5. シャットダウンシグナルを待機する
        6. shutdown() を実行する

        Args:
            settings: アプリケーション設定。
        """
        from src.config.di_container import ApplicationContainer

        logger.info("アプリケーションを初期化します。")
        container = ApplicationContainer(settings=settings)
        runner = cls(container=container)

        loop = asyncio.get_event_loop()
        runner.setup_signal_handlers(loop)

        try:
            await runner.startup()

            # シャットダウンシグナルを待機する
            if runner._shutdown_event:
                logger.info("シャットダウンシグナルを待機しています...")
                await runner._shutdown_event.wait()

        except Exception as exc:
            logger.critical(f"起動中にエラーが発生しました: {exc}")
        finally:
            logger.info("シャットダウン処理を実行します。")
            await runner.shutdown()
