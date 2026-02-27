"use client";

/**
 * タスク 25.4: 注文ページ
 *
 * 注文履歴をフィルタリング・検索できる注文管理ページ
 */

import { useState, useMemo } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Search, X, AlertCircle } from "lucide-react";
import { useOrders, useCancelOrder } from "@/hooks/use-orders";
import type { Order, OrderStatus } from "@/types/api";

// ---------------------------------------------------------------------------
// 注文ステータスバッジ
// ---------------------------------------------------------------------------

function OrderStatusBadge({ status }: { status: OrderStatus }) {
  const config: Record<OrderStatus, { label: string; className: string }> = {
    pending: { label: "待機中", className: "bg-yellow-500 text-white" },
    open: { label: "注文中", className: "bg-blue-500 text-white" },
    filled: { label: "約定済", className: "bg-green-500 text-white" },
    partially_filled: { label: "部分約定", className: "bg-orange-500 text-white" },
    cancelled: { label: "キャンセル", className: "bg-gray-400 text-white" },
    rejected: { label: "拒否", className: "bg-red-500 text-white" },
    expired: { label: "期限切れ", className: "bg-gray-500 text-white" },
  };
  const { label, className } = config[status] ?? {
    label: status,
    className: "",
  };
  return <Badge className={className}>{label}</Badge>;
}

// ---------------------------------------------------------------------------
// 注文種別バッジ
// ---------------------------------------------------------------------------

function SideBadge({ side }: { side: Order["side"] }) {
  if (side === "buy") {
    return <Badge className="bg-green-100 text-green-800">買い</Badge>;
  }
  return <Badge className="bg-red-100 text-red-800">売り</Badge>;
}

// ---------------------------------------------------------------------------
// 注文タイプ表示
// ---------------------------------------------------------------------------

function OrderTypeLabel({ type }: { type: Order["type"] }) {
  const labels: Record<Order["type"], string> = {
    market: "成行",
    limit: "指値",
    stop: "逆指値",
    stop_limit: "逆指値指値",
  };
  return <span className="text-sm">{labels[type] ?? type}</span>;
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function OrdersPage() {
  // フィルター状態
  const [statusFilter, setStatusFilter] = useState<OrderStatus | "all">("all");
  const [searchQuery, setSearchQuery] = useState("");

  // 注文データの取得
  const {
    data: orders,
    isLoading,
    isError,
  } = useOrders({
    status: statusFilter !== "all" ? statusFilter : undefined,
    limit: 100,
  });

  const cancelOrder = useCancelOrder();

  // クライアントサイドの検索フィルタリング
  const filteredOrders = useMemo(() => {
    if (!orders) return [];
    if (!searchQuery) return orders;
    const q = searchQuery.toLowerCase();
    return orders.filter(
      (order) =>
        order.symbol.toLowerCase().includes(q) ||
        order.exchange.toLowerCase().includes(q) ||
        order.id.toLowerCase().includes(q) ||
        (order.exchange_order_id?.toLowerCase().includes(q) ?? false)
    );
  }, [orders, searchQuery]);

  const handleCancelOrder = async (id: string) => {
    if (!confirm("注文をキャンセルしますか？")) return;
    await cancelOrder.mutateAsync(id);
  };

  const clearFilters = () => {
    setStatusFilter("all");
    setSearchQuery("");
  };

  const hasFilters = statusFilter !== "all" || searchQuery !== "";

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">注文履歴</h2>
        <p className="text-muted-foreground">注文の一覧と詳細</p>
      </div>

      {/* フィルターエリア */}
      <Card>
        <CardHeader>
          <CardTitle>フィルター・検索</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-3 items-end">
            {/* ステータスフィルター */}
            <div className="w-48">
              <label className="text-sm font-medium mb-1 block">ステータス</label>
              <Select
                value={statusFilter}
                onValueChange={(v) => setStatusFilter(v as OrderStatus | "all")}
              >
                <SelectTrigger>
                  <SelectValue placeholder="すべて" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">すべて</SelectItem>
                  <SelectItem value="pending">待機中</SelectItem>
                  <SelectItem value="open">注文中</SelectItem>
                  <SelectItem value="filled">約定済</SelectItem>
                  <SelectItem value="partially_filled">部分約定</SelectItem>
                  <SelectItem value="cancelled">キャンセル</SelectItem>
                  <SelectItem value="rejected">拒否</SelectItem>
                  <SelectItem value="expired">期限切れ</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {/* 検索ボックス */}
            <div className="flex-1 min-w-48">
              <label className="text-sm font-medium mb-1 block">検索</label>
              <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder="銘柄・取引所・注文IDで検索..."
                  className="pl-9"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>

            {/* フィルタークリア */}
            {hasFilters && (
              <Button variant="outline" size="sm" onClick={clearFilters}>
                <X className="h-4 w-4 mr-1" />
                クリア
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* 注文一覧テーブル */}
      <Card>
        <CardHeader>
          <CardTitle>
            注文一覧
            {!isLoading && (
              <span className="text-sm font-normal text-muted-foreground ml-2">
                ({filteredOrders.length}件)
              </span>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-2">
              {[...Array(5)].map((_, i) => (
                <Skeleton key={i} className="h-14 w-full" />
              ))}
            </div>
          ) : isError ? (
            <div className="flex items-center gap-2 text-red-500 py-4">
              <AlertCircle className="h-4 w-4" />
              <span>注文データの取得に失敗しました</span>
            </div>
          ) : filteredOrders.length === 0 ? (
            <p className="text-muted-foreground text-center py-8">
              {hasFilters ? "条件に一致する注文がありません" : "注文履歴がありません"}
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>銘柄</TableHead>
                  <TableHead>種別</TableHead>
                  <TableHead>方向</TableHead>
                  <TableHead>ステータス</TableHead>
                  <TableHead className="text-right">数量</TableHead>
                  <TableHead className="text-right">価格</TableHead>
                  <TableHead className="text-right">約定量</TableHead>
                  <TableHead>日時</TableHead>
                  <TableHead className="text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredOrders.map((order) => (
                  <TableRow key={order.id}>
                    <TableCell>
                      <div className="font-medium">{order.symbol}</div>
                      <div className="text-xs text-muted-foreground">
                        {order.exchange}
                      </div>
                    </TableCell>
                    <TableCell>
                      <OrderTypeLabel type={order.type} />
                    </TableCell>
                    <TableCell>
                      <SideBadge side={order.side} />
                    </TableCell>
                    <TableCell>
                      <OrderStatusBadge status={order.status} />
                    </TableCell>
                    <TableCell className="text-right">
                      {order.amount}
                    </TableCell>
                    <TableCell className="text-right">
                      {order.price != null
                        ? new Intl.NumberFormat("ja-JP").format(order.price)
                        : "成行"}
                    </TableCell>
                    <TableCell className="text-right">
                      {order.filled_amount}
                      {order.average_price != null && (
                        <div className="text-xs text-muted-foreground">
                          @{new Intl.NumberFormat("ja-JP").format(order.average_price)}
                        </div>
                      )}
                    </TableCell>
                    <TableCell>
                      <span className="text-sm text-muted-foreground">
                        {new Date(order.created_at).toLocaleString("ja-JP")}
                      </span>
                    </TableCell>
                    <TableCell className="text-right">
                      {(order.status === "pending" || order.status === "open") && (
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={() => handleCancelOrder(order.id)}
                          disabled={cancelOrder.isPending}
                        >
                          キャンセル
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
