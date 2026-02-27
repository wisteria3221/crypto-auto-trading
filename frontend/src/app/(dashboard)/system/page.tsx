"use client";

/**
 * タスク 25.9: システム監視ページ
 *
 * ヘルスステータスと手動停止/再開を行うシステム監視ページ
 */

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  CheckCircle,
  XCircle,
  AlertTriangle,
  Play,
  Square,
  Activity,
  Cpu,
  HardDrive,
  Zap,
  RefreshCw,
} from "lucide-react";
import { systemApi } from "@/lib/api-client";
import type { SystemHealth, SystemMetrics, ComponentHealth } from "@/types/api";

// ---------------------------------------------------------------------------
// ヘルスステータスアイコン
// ---------------------------------------------------------------------------

function HealthIcon({ status }: { status: ComponentHealth["status"] }) {
  if (status === "healthy") {
    return <CheckCircle className="h-5 w-5 text-green-500" />;
  }
  if (status === "degraded") {
    return <AlertTriangle className="h-5 w-5 text-yellow-500" />;
  }
  return <XCircle className="h-5 w-5 text-red-500" />;
}

function HealthBadge({ status }: { status: ComponentHealth["status"] }) {
  const config = {
    healthy: { label: "正常", className: "bg-green-500 text-white" },
    degraded: { label: "劣化", className: "bg-yellow-500 text-white" },
    unhealthy: { label: "異常", className: "bg-red-500 text-white" },
  };
  const { label, className } = config[status] ?? { label: status, className: "" };
  return <Badge className={className}>{label}</Badge>;
}

// ---------------------------------------------------------------------------
// 稼働時間フォーマット
// ---------------------------------------------------------------------------

function formatUptime(seconds: number | undefined): string {
  if (!seconds) return "---";
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);

  if (days > 0) {
    return `${days}日 ${hours}時間 ${minutes}分`;
  }
  if (hours > 0) {
    return `${hours}時間 ${minutes}分`;
  }
  return `${minutes}分`;
}

// ---------------------------------------------------------------------------
// メトリクスカード
// ---------------------------------------------------------------------------

function MetricBar({
  value,
  max = 100,
  color,
}: {
  value: number;
  max?: number;
  color: string;
}) {
  const pct = Math.min((value / max) * 100, 100);
  return (
    <div className="w-full bg-gray-200 rounded-full h-2 mt-2">
      <div
        className={`h-2 rounded-full ${color}`}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// システム制御確認ダイアログ
// ---------------------------------------------------------------------------

interface ConfirmDialogProps {
  trigger: React.ReactNode;
  title: string;
  description: string;
  confirmLabel: string;
  onConfirm: () => void;
  isDestructive?: boolean;
}

function ConfirmDialog({
  trigger,
  title,
  description,
  confirmLabel,
  onConfirm,
  isDestructive = false,
}: ConfirmDialogProps) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <div onClick={() => setOpen(true)}>{trigger}</div>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>{description}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>
              キャンセル
            </Button>
            <Button
              onClick={() => {
                onConfirm();
                setOpen(false);
              }}
              className={
                isDestructive
                  ? "bg-red-500 hover:bg-red-600 text-white"
                  : undefined
              }
            >
              {confirmLabel}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function SystemPage() {
  const queryClient = useQueryClient();

  // ヘルスステータスの取得 (15秒ごとに自動更新)
  const {
    data: systemHealth,
    isLoading: isHealthLoading,
    refetch: refetchHealth,
  } = useQuery({
    queryKey: ["system", "health"],
    queryFn: async () => {
      const res = await systemApi.getHealth();
      return res.data as SystemHealth;
    },
    refetchInterval: 15_000,
    staleTime: 10_000,
  });

  // システムメトリクスの取得 (10秒ごとに自動更新)
  const {
    data: systemMetrics,
    isLoading: isMetricsLoading,
  } = useQuery({
    queryKey: ["system", "metrics"],
    queryFn: async () => {
      const res = await systemApi.getMetrics();
      return res.data as SystemMetrics;
    },
    refetchInterval: 10_000,
    staleTime: 5_000,
  });

  // 取引開始ミューテーション
  const startTrading = useMutation({
    mutationFn: () => systemApi.startTrading(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["system"] });
    },
  });

  // 取引停止ミューテーション
  const stopTrading = useMutation({
    mutationFn: () => systemApi.stopTrading(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["system"] });
    },
  });

  const overallStatus = systemHealth?.status;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-3xl font-bold tracking-tight">システム監視</h2>
          <p className="text-muted-foreground">ヘルスステータスとシステム制御</p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => refetchHealth()}
          disabled={isHealthLoading}
        >
          <RefreshCw className="h-4 w-4 mr-2" />
          更新
        </Button>
      </div>

      {/* システム全体ステータスと制御 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Activity className="h-5 w-5" />
            システム状態
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-2">
              {isHealthLoading ? (
                <Skeleton className="h-8 w-40" />
              ) : (
                <>
                  <div className="flex items-center gap-3">
                    {overallStatus && <HealthIcon status={overallStatus} />}
                    <span className="text-2xl font-bold">
                      {overallStatus === "healthy"
                        ? "システム正常"
                        : overallStatus === "degraded"
                        ? "システム劣化"
                        : overallStatus === "unhealthy"
                        ? "システム異常"
                        : "取得中..."}
                    </span>
                    {overallStatus && (
                      <HealthBadge status={overallStatus} />
                    )}
                  </div>
                  {systemHealth?.uptime_seconds !== undefined && (
                    <p className="text-sm text-muted-foreground">
                      稼働時間: {formatUptime(systemHealth.uptime_seconds)}
                    </p>
                  )}
                  {systemHealth?.version && (
                    <p className="text-sm text-muted-foreground">
                      バージョン: {systemHealth.version}
                    </p>
                  )}
                </>
              )}
            </div>

            {/* 手動制御ボタン */}
            <div className="flex gap-3">
              {/* 再開ボタン */}
              <ConfirmDialog
                trigger={
                  <Button
                    variant="default"
                    disabled={
                      startTrading.isPending ||
                      overallStatus === "healthy"
                    }
                  >
                    <Play className="h-4 w-4 mr-2" />
                    取引開始・再開
                  </Button>
                }
                title="取引を開始しますか？"
                description="自動取引を開始します。リスク管理ルールに従って取引が実行されます。"
                confirmLabel="開始する"
                onConfirm={() => startTrading.mutate()}
              />

              {/* 停止ボタン */}
              <ConfirmDialog
                trigger={
                  <Button
                    variant="destructive"
                    disabled={
                      stopTrading.isPending ||
                      overallStatus === "unhealthy"
                    }
                  >
                    <Square className="h-4 w-4 mr-2" />
                    取引停止
                  </Button>
                }
                title="取引を停止しますか？"
                description="全ての自動取引を停止します。既存のオープン注文は維持されます。"
                confirmLabel="停止する"
                isDestructive
                onConfirm={() => stopTrading.mutate()}
              />
            </div>
          </div>
        </CardContent>
      </Card>

      {/* システムメトリクス */}
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Cpu className="h-4 w-4" />
              リソース使用率
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isMetricsLoading ? (
              <div className="space-y-4">
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-full" />
              </div>
            ) : systemMetrics ? (
              <div className="space-y-4">
                <div>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="font-medium">CPU使用率</span>
                    <span>{systemMetrics.cpu_usage_pct?.toFixed(1)}%</span>
                  </div>
                  <MetricBar
                    value={systemMetrics.cpu_usage_pct ?? 0}
                    color={
                      (systemMetrics.cpu_usage_pct ?? 0) > 80
                        ? "bg-red-500"
                        : (systemMetrics.cpu_usage_pct ?? 0) > 60
                        ? "bg-yellow-500"
                        : "bg-green-500"
                    }
                  />
                </div>
                <div>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="font-medium">メモリ使用率</span>
                    <span>{systemMetrics.memory_usage_pct?.toFixed(1)}%</span>
                  </div>
                  <MetricBar
                    value={systemMetrics.memory_usage_pct ?? 0}
                    color={
                      (systemMetrics.memory_usage_pct ?? 0) > 80
                        ? "bg-red-500"
                        : (systemMetrics.memory_usage_pct ?? 0) > 60
                        ? "bg-yellow-500"
                        : "bg-blue-500"
                    }
                  />
                </div>
              </div>
            ) : (
              <p className="text-muted-foreground text-sm">メトリクスを取得できませんでした</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Zap className="h-4 w-4" />
              取引統計
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isMetricsLoading ? (
              <div className="space-y-2">
                {[...Array(4)].map((_, i) => (
                  <Skeleton key={i} className="h-8 w-full" />
                ))}
              </div>
            ) : systemMetrics ? (
              <div className="grid grid-cols-2 gap-3">
                <div className="p-3 rounded-lg border">
                  <p className="text-xs text-muted-foreground">アクティブ戦略</p>
                  <p className="text-xl font-bold">
                    {systemMetrics.active_strategies}
                  </p>
                </div>
                <div className="p-3 rounded-lg border">
                  <p className="text-xs text-muted-foreground">オープンポジション</p>
                  <p className="text-xl font-bold">
                    {systemMetrics.open_positions}
                  </p>
                </div>
                <div className="p-3 rounded-lg border">
                  <p className="text-xs text-muted-foreground">本日の注文数</p>
                  <p className="text-xl font-bold">
                    {systemMetrics.orders_today}
                  </p>
                </div>
                <div className="p-3 rounded-lg border">
                  <p className="text-xs text-muted-foreground">WS接続数</p>
                  <p className="text-xl font-bold">
                    {systemMetrics.websocket_connections}
                  </p>
                </div>
              </div>
            ) : (
              <p className="text-muted-foreground text-sm">メトリクスを取得できませんでした</p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* コンポーネントヘルス */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <HardDrive className="h-5 w-5" />
            コンポーネント状態
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isHealthLoading ? (
            <div className="space-y-2">
              {[...Array(4)].map((_, i) => (
                <Skeleton key={i} className="h-16 w-full" />
              ))}
            </div>
          ) : systemHealth?.components && systemHealth.components.length > 0 ? (
            <div className="space-y-3">
              {systemHealth.components.map((component) => (
                <div
                  key={component.name}
                  className="flex items-center justify-between p-4 rounded-lg border"
                >
                  <div className="flex items-center gap-3">
                    <HealthIcon status={component.status} />
                    <div>
                      <p className="font-medium">{component.name}</p>
                      {component.message && (
                        <p className="text-sm text-muted-foreground">
                          {component.message}
                        </p>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    {component.latency_ms !== undefined && (
                      <span className="text-sm text-muted-foreground">
                        {component.latency_ms}ms
                      </span>
                    )}
                    <HealthBadge status={component.status} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-muted-foreground text-center py-6">
              コンポーネント情報を取得できませんでした
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
