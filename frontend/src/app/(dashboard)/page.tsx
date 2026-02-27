"use client";

/**
 * タスク 25.1: ダッシュボード概要ページ
 *
 * ポートフォリオサマリーとシステムステータスを表示するメインダッシュボード
 */

import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Activity,
  BarChart3,
  DollarSign,
  TrendingUp,
  TrendingDown,
  AlertCircle,
  CheckCircle,
  XCircle,
} from "lucide-react";
import { portfolioApi, systemApi, strategiesApi } from "@/lib/api-client";
import type { Portfolio, SystemHealth, Strategy } from "@/types/api";
import { usePortfolioSummary } from "@/hooks/use-portfolio";

// ---------------------------------------------------------------------------
// ヘルスステータスバッジ
// ---------------------------------------------------------------------------

function HealthBadge({
  status,
}: {
  status: "healthy" | "degraded" | "unhealthy" | undefined;
}) {
  if (!status) {
    return <Badge variant="secondary">取得中</Badge>;
  }
  if (status === "healthy") {
    return (
      <Badge className="bg-green-500 text-white hover:bg-green-600">
        <CheckCircle className="mr-1 h-3 w-3" />
        正常
      </Badge>
    );
  }
  if (status === "degraded") {
    return (
      <Badge className="bg-yellow-500 text-white hover:bg-yellow-600">
        <AlertCircle className="mr-1 h-3 w-3" />
        劣化
      </Badge>
    );
  }
  return (
    <Badge variant="destructive">
      <XCircle className="mr-1 h-3 w-3" />
      異常
    </Badge>
  );
}

// ---------------------------------------------------------------------------
// 数値フォーマット
// ---------------------------------------------------------------------------

function formatJpy(value: number | undefined): string {
  if (value === undefined || value === null) return "¥---";
  return new Intl.NumberFormat("ja-JP", {
    style: "currency",
    currency: "JPY",
    maximumFractionDigits: 0,
  }).format(value);
}

function formatPnl(value: number | undefined): {
  text: string;
  isPositive: boolean;
} {
  if (value === undefined || value === null) {
    return { text: "¥---", isPositive: true };
  }
  const isPositive = value >= 0;
  const formatted = new Intl.NumberFormat("ja-JP", {
    style: "currency",
    currency: "JPY",
    maximumFractionDigits: 0,
  }).format(Math.abs(value));
  return { text: `${isPositive ? "+" : "-"}${formatted}`, isPositive };
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function DashboardPage() {
  // ポートフォリオサマリーを取得
  const {
    data: portfolio,
    isLoading: isPortfolioLoading,
    isError: isPortfolioError,
  } = usePortfolioSummary();

  // システムヘルスを取得 (30秒ごとに更新)
  const {
    data: systemHealth,
    isLoading: isHealthLoading,
  } = useQuery({
    queryKey: ["system", "health"],
    queryFn: async () => {
      const res = await systemApi.getHealth();
      return res.data as SystemHealth;
    },
    refetchInterval: 30_000,
    staleTime: 15_000,
  });

  // アクティブ戦略数を取得
  const {
    data: strategies,
    isLoading: isStrategiesLoading,
  } = useQuery({
    queryKey: ["strategies", "list"],
    queryFn: async () => {
      const res = await strategiesApi.getStrategies();
      return res.data as Strategy[];
    },
    staleTime: 30_000,
  });

  const activeStrategiesCount =
    strategies?.filter((s) => s.status === "active").length ?? 0;
  const dailyPnl = portfolio?.daily_pnl;
  const { text: pnlText, isPositive } = formatPnl(dailyPnl);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">ダッシュボード</h2>
        <p className="text-muted-foreground">
          ポートフォリオとシステムの概要
        </p>
      </div>

      {/* サマリーカード */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {/* 総資産評価額 */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">総資産評価額</CardTitle>
            <DollarSign className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {isPortfolioLoading ? (
              <Skeleton className="h-8 w-32" />
            ) : isPortfolioError ? (
              <div className="text-2xl font-bold text-muted-foreground">---</div>
            ) : (
              <div className="text-2xl font-bold">
                {formatJpy(portfolio?.total_value_jpy)}
              </div>
            )}
            <p className="text-xs text-muted-foreground mt-1">
              円建て評価額
            </p>
          </CardContent>
        </Card>

        {/* 本日の損益 */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">本日の損益</CardTitle>
            {isPortfolioLoading ? (
              <TrendingUp className="h-4 w-4 text-muted-foreground" />
            ) : isPositive ? (
              <TrendingUp className="h-4 w-4 text-green-500" />
            ) : (
              <TrendingDown className="h-4 w-4 text-red-500" />
            )}
          </CardHeader>
          <CardContent>
            {isPortfolioLoading ? (
              <Skeleton className="h-8 w-28" />
            ) : isPortfolioError ? (
              <div className="text-2xl font-bold text-muted-foreground">---</div>
            ) : (
              <div
                className={`text-2xl font-bold ${
                  isPositive ? "text-green-600" : "text-red-600"
                }`}
              >
                {pnlText}
              </div>
            )}
            <p className="text-xs text-muted-foreground mt-1">
              当日の実現・未実現損益
            </p>
          </CardContent>
        </Card>

        {/* アクティブ戦略 */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">アクティブ戦略</CardTitle>
            <BarChart3 className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {isStrategiesLoading ? (
              <Skeleton className="h-8 w-12" />
            ) : (
              <div className="text-2xl font-bold">{activeStrategiesCount}</div>
            )}
            <p className="text-xs text-muted-foreground mt-1">
              実行中の戦略数
            </p>
          </CardContent>
        </Card>

        {/* システム状態 */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">システム状態</CardTitle>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            {isHealthLoading ? (
              <Skeleton className="h-8 w-20" />
            ) : (
              <div className="text-2xl font-bold">
                <HealthBadge status={systemHealth?.status} />
              </div>
            )}
            <p className="text-xs text-muted-foreground mt-1">
              バックエンド接続状態
            </p>
          </CardContent>
        </Card>
      </div>

      {/* コンポーネントヘルス一覧 */}
      {systemHealth?.components && systemHealth.components.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>コンポーネント状態</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
              {systemHealth.components.map((component) => (
                <div
                  key={component.name}
                  className="flex items-center justify-between p-3 rounded-lg border"
                >
                  <div>
                    <p className="font-medium text-sm">{component.name}</p>
                    {component.message && (
                      <p className="text-xs text-muted-foreground">
                        {component.message}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    {component.latency_ms !== undefined && (
                      <span className="text-xs text-muted-foreground">
                        {component.latency_ms}ms
                      </span>
                    )}
                    <HealthBadge status={component.status} />
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* ポートフォリオ概要 */}
      {!isPortfolioLoading && portfolio && (
        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>未実現損益</CardTitle>
            </CardHeader>
            <CardContent>
              <div
                className={`text-3xl font-bold ${
                  (portfolio.unrealized_pnl ?? 0) >= 0
                    ? "text-green-600"
                    : "text-red-600"
                }`}
              >
                {formatPnl(portfolio.unrealized_pnl).text}
              </div>
              <p className="text-sm text-muted-foreground mt-2">
                オープンポジションの含み損益
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>累計実現損益</CardTitle>
            </CardHeader>
            <CardContent>
              <div
                className={`text-3xl font-bold ${
                  (portfolio.realized_pnl ?? 0) >= 0
                    ? "text-green-600"
                    : "text-red-600"
                }`}
              >
                {formatPnl(portfolio.realized_pnl).text}
              </div>
              <p className="text-sm text-muted-foreground mt-2">
                クローズ済みポジションの確定損益
              </p>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
