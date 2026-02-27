/**
 * 注文データ取得・操作フック (TanStack Query)
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ordersApi } from "@/lib/api-client";
import type { Order, CreateOrderRequest, OrderStatus } from "@/types/api";

// クエリキー定数
export const orderKeys = {
  all: ["orders"] as const,
  list: (filters?: { status?: OrderStatus; symbol?: string }) =>
    [...orderKeys.all, "list", filters] as const,
  detail: (id: string) => [...orderKeys.all, "detail", id] as const,
};

interface OrdersFilter {
  status?: OrderStatus;
  symbol?: string;
  limit?: number;
  offset?: number;
}

/**
 * 注文一覧を取得するフック
 */
export function useOrders(filter?: OrdersFilter) {
  return useQuery({
    queryKey: orderKeys.list(filter),
    queryFn: async () => {
      const res = await ordersApi.getOrders(filter);
      return res.data as Order[];
    },
    refetchInterval: 15_000,
    staleTime: 5_000,
  });
}

/**
 * 注文詳細を取得するフック
 */
export function useOrder(id: string) {
  return useQuery({
    queryKey: orderKeys.detail(id),
    queryFn: async () => {
      const res = await ordersApi.getOrder(id);
      return res.data as Order;
    },
    enabled: Boolean(id),
    staleTime: 5_000,
  });
}

/**
 * 注文を作成するミューテーションフック
 */
export function useCreateOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateOrderRequest) => ordersApi.createOrder(data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: orderKeys.all });
    },
  });
}

/**
 * 注文をキャンセルするミューテーションフック
 */
export function useCancelOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => ordersApi.cancelOrder(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: orderKeys.all });
    },
  });
}
