/**
 * 戦略データ取得・操作フック (TanStack Query)
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { strategiesApi } from "@/lib/api-client";
import type { Strategy, StrategyParameter } from "@/types/api";

// クエリキー定数
export const strategyKeys = {
  all: ["strategies"] as const,
  list: () => [...strategyKeys.all, "list"] as const,
  detail: (id: string) => [...strategyKeys.all, "detail", id] as const,
};

/**
 * 戦略一覧を取得するフック
 */
export function useStrategies() {
  return useQuery({
    queryKey: strategyKeys.list(),
    queryFn: async () => {
      const res = await strategiesApi.getStrategies();
      return res.data as Strategy[];
    },
    staleTime: 30_000,
  });
}

/**
 * 戦略詳細を取得するフック
 */
export function useStrategy(id: string) {
  return useQuery({
    queryKey: strategyKeys.detail(id),
    queryFn: async () => {
      const res = await strategiesApi.getStrategy(id);
      return res.data as Strategy;
    },
    enabled: Boolean(id),
    staleTime: 30_000,
  });
}

/**
 * 戦略パラメーターを更新するミューテーションフック
 */
export function useUpdateStrategyParams() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      params,
    }: {
      id: string;
      params: StrategyParameter[];
    }) => strategiesApi.updateStrategyParams(id, params),
    onSuccess: (_data, { id }) => {
      void queryClient.invalidateQueries({ queryKey: strategyKeys.detail(id) });
      void queryClient.invalidateQueries({ queryKey: strategyKeys.list() });
    },
  });
}

/**
 * 戦略を有効化するミューテーションフック
 */
export function useActivateStrategy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => strategiesApi.activateStrategy(id),
    onSuccess: (_data, id) => {
      void queryClient.invalidateQueries({ queryKey: strategyKeys.detail(id) });
      void queryClient.invalidateQueries({ queryKey: strategyKeys.list() });
    },
  });
}

/**
 * 戦略を無効化するミューテーションフック
 */
export function useDeactivateStrategy() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => strategiesApi.deactivateStrategy(id),
    onSuccess: (_data, id) => {
      void queryClient.invalidateQueries({ queryKey: strategyKeys.detail(id) });
      void queryClient.invalidateQueries({ queryKey: strategyKeys.list() });
    },
  });
}
