/**
 * マーケットデータ取得フック (TanStack Query)
 */

import { useQuery } from "@tanstack/react-query";
import { marketApi } from "@/lib/api-client";
import type { Ticker, OHLCV } from "@/types/api";

// クエリキー定数
export const marketKeys = {
  all: ["market"] as const,
  ticker: (symbol: string, exchange: string) =>
    [...marketKeys.all, "ticker", symbol, exchange] as const,
  ohlcv: (symbol: string, exchange: string, timeframe: string) =>
    [...marketKeys.all, "ohlcv", symbol, exchange, timeframe] as const,
  tickers: () => [...marketKeys.all, "tickers"] as const,
};

/**
 * ティッカー情報を取得するフック
 */
export function useTicker(symbol: string, exchange: string) {
  return useQuery({
    queryKey: marketKeys.ticker(symbol, exchange),
    queryFn: async () => {
      const res = await marketApi.getTicker(symbol, exchange);
      return res.data as Ticker;
    },
    refetchInterval: 5_000, // 5秒ごとにリアルタイム更新
    staleTime: 2_000,
    enabled: Boolean(symbol) && Boolean(exchange),
  });
}

/**
 * OHLCVデータを取得するフック
 */
export function useOHLCV(
  symbol: string,
  exchange: string,
  timeframe = "1h",
  limit = 100
) {
  return useQuery({
    queryKey: marketKeys.ohlcv(symbol, exchange, timeframe),
    queryFn: async () => {
      const res = await marketApi.getOHLCV(symbol, exchange, timeframe, limit);
      return res.data as OHLCV[];
    },
    refetchInterval: 60_000, // 1分ごとに更新
    staleTime: 30_000,
    enabled: Boolean(symbol) && Boolean(exchange),
  });
}

/**
 * 全ティッカー一覧を取得するフック
 */
export function useAllTickers(symbols?: string[]) {
  return useQuery({
    queryKey: marketKeys.tickers(),
    queryFn: async () => {
      const res = await marketApi.getMarketData(symbols);
      return res.data as Ticker[];
    },
    refetchInterval: 10_000,
    staleTime: 5_000,
  });
}
