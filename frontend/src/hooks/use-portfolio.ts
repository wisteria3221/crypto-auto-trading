/**
 * ポートフォリオデータ取得フック (TanStack Query)
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { portfolioApi } from "@/lib/api-client";
import type { Portfolio, PerformanceMetrics } from "@/types/api";

// クエリキー定数
export const portfolioKeys = {
  all: ["portfolio"] as const,
  summary: () => [...portfolioKeys.all, "summary"] as const,
  positions: () => [...portfolioKeys.all, "positions"] as const,
  performance: (period?: string) =>
    [...portfolioKeys.all, "performance", period] as const,
};

/**
 * ポートフォリオサマリーを取得するフック
 */
export function usePortfolioSummary() {
  return useQuery({
    queryKey: portfolioKeys.summary(),
    queryFn: async () => {
      const res = await portfolioApi.getSummary();
      return res.data as Portfolio;
    },
    refetchInterval: 30_000, // 30秒ごとに自動更新
    staleTime: 10_000,
  });
}

/**
 * ポジション一覧を取得するフック
 */
export function usePositions() {
  return useQuery({
    queryKey: portfolioKeys.positions(),
    queryFn: async () => {
      const res = await portfolioApi.getPositions();
      return res.data as Portfolio["positions"];
    },
    refetchInterval: 15_000,
    staleTime: 5_000,
  });
}

/**
 * パフォーマンス指標を取得するフック
 */
export function usePerformanceMetrics(period = "30d") {
  return useQuery({
    queryKey: portfolioKeys.performance(period),
    queryFn: async () => {
      const res = await portfolioApi.getPerformance({ period });
      return res.data as PerformanceMetrics;
    },
    staleTime: 60_000,
  });
}
