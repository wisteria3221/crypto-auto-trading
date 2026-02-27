"""
マーケットデータ API コントローラー (タスク 18.3)。

FastAPI ルーターとしてマーケットデータエンドポイントを実装する。

エンドポイント:
- GET /market/ticks/{pair}     -> TickResponse
- GET /market/ohlcv/{pair}     -> list[OHLCVResponse]
- GET /market/orderbook/{pair} -> OrderBookResponse
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from src.adapters.controllers.response_models import (
    OHLCVResponse,
    OrderBookResponse,
    TickResponse,
)
from src.domain.entities.market_data import CurrencyPair


def _parse_pair(pair_str: str) -> CurrencyPair:
    """
    ハイフン区切りのペア文字列を CurrencyPair に変換する。

    例: "BTC-JPY" -> CurrencyPair(base="BTC", quote="JPY", exchange_id="")

    Args:
        pair_str: "BASE-QUOTE" 形式の文字列。

    Returns:
        CurrencyPair インスタンス。

    Raises:
        HTTPException 400: 形式が不正な場合。
    """
    parts = pair_str.split("-")
    if len(parts) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不正な通貨ペア形式です: '{pair_str}'。 'BASE-QUOTE' 形式で指定してください。",
        )
    base = parts[0]
    quote = "-".join(parts[1:])
    return CurrencyPair(base=base, quote=quote, exchange_id="")


def create_market_data_router(market_data_repository: Any) -> APIRouter:
    """
    マーケットデータルーターを生成する。

    Args:
        market_data_repository: MarketDataRepository インスタンス。

    Returns:
        マーケットデータエンドポイントを持つ APIRouter。
    """
    router = APIRouter(prefix="/market", tags=["マーケットデータ"])

    @router.get("/ticks/{pair}", response_model=TickResponse)
    async def get_latest_tick(pair: str) -> TickResponse:
        """
        指定した通貨ペアの最新ティックデータを取得する。

        Args:
            pair: "BASE-QUOTE" 形式の通貨ペア文字列 (例: "BTC-JPY")。

        Returns:
            最新のティックデータ。

        Raises:
            HTTPException 404: ティックデータが存在しない場合。
        """
        currency_pair = _parse_pair(pair)
        tick = await market_data_repository.get_latest_tick(currency_pair)
        if tick is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"通貨ペア '{pair}' のティックデータが見つかりません。",
            )
        return TickResponse.from_domain(tick)

    @router.get("/ohlcv/{pair}", response_model=list[OHLCVResponse])
    async def get_ohlcv(
        pair: str,
        timeframe: str = Query(default="1h", description="時間足 (例: 1m, 5m, 15m, 1h, 4h, 1d)"),
        limit: int = Query(default=100, ge=1, le=1000, description="取得件数"),
    ) -> list[OHLCVResponse]:
        """
        指定した通貨ペアの OHLCV データを取得する。

        Args:
            pair: "BASE-QUOTE" 形式の通貨ペア文字列。
            timeframe: 時間足 (デフォルト: 1h)。
            limit: 取得件数 (デフォルト: 100)。

        Returns:
            OHLCV データのリスト。
        """
        from src.domain.value_objects.timeframe import Timeframe

        currency_pair = _parse_pair(pair)

        # timeframe 文字列を Timeframe Enum に変換
        tf_map = {
            "1m": Timeframe.M1,
            "5m": Timeframe.M5,
            "15m": Timeframe.M15,
            "1h": Timeframe.H1,
            "4h": Timeframe.H4,
            "1d": Timeframe.D1,
        }
        tf = tf_map.get(timeframe, Timeframe.H1)

        end = datetime.now(timezone.utc)
        start = end - timedelta(days=30)

        ohlcv_list = await market_data_repository.get_ohlcv(currency_pair, tf, start, end)
        return [OHLCVResponse.from_domain(o) for o in ohlcv_list]

    @router.get("/orderbook/{pair}", response_model=OrderBookResponse)
    async def get_orderbook(pair: str) -> OrderBookResponse:
        """
        指定した通貨ペアの板情報を取得する。

        Args:
            pair: "BASE-QUOTE" 形式の通貨ペア文字列。

        Returns:
            板情報。

        Raises:
            HTTPException 404: 板情報が存在しない場合。
        """
        currency_pair = _parse_pair(pair)

        # get_latest_orderbook が存在する場合はそれを使い、なければ None とする
        get_fn = getattr(market_data_repository, "get_latest_orderbook", None)
        if get_fn is not None:
            orderbook = await get_fn(currency_pair)
        else:
            orderbook = None

        if orderbook is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"通貨ペア '{pair}' の板情報が見つかりません。",
            )
        return OrderBookResponse.from_domain(orderbook)

    return router
