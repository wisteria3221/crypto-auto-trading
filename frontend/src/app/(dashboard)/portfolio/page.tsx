"use client";

/**
 * タスク 25.2: ポートフォリオページ
 *
 * 保有資産と損益チャートを表示するポートフォリオ管理ページ
 */

import { useState } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { TrendingUp, TrendingDown } from "lucide-react";
import { usePortfolioSummary, usePositions, usePerformanceMetrics } from "@/hooks/use-portfolio";
import type { Position } from "@/types/api";

// ---------------------------------------------------------------------------
// 数値フォーマットユーティリティ
// ---------------------------------------------------------------------------

function formatJpy(value: number | undefined | null): string {
  if (value === undefined || value === null) return "¥---";
  return new Intl.NumberFormat("ja-JP", {
    style: "currency",
    currency: "JPY",
    maximumFractionDigits: 0,
  }).format(value);
}

function formatPct(value: number | undefined | null): string {
  if (value === undefined || value === null) return "---";
  const sign = value >= 0 ? "+" : "";
  return `${sign}${value.toFixed(2)}%`;
}

function PnlCell({ value }: { value: number | undefined | null }) {
  if (value === undefined || value === null) {
    return <span className="text-muted-foreground">---</span>;
  }
  const isPositive = value >= 0;
  return (
    <span className={isPositive ? "text-green-600 font-medium" : "text-red-600 font-medium"}>
      {isPositive ? "+" : ""}{formatJpy(value)}
    </span>
  );
}

// ---------------------------------------------------------------------------
// ポジションテーブル
// ---------------------------------------------------------------------------

function PositionsTable({ positions, isLoading }: { positions: Position[] | undefined; isLoading: boolean }) {
  if (isLoading) {
    return (
      <div className="space-y-2">
        {[...Array(3)].map((_, i) => (
          <Skeleton key={i} className="h-12 w-full" />
        ))}
      </div>
    );
  }

  if (!positions || positions.length === 0) {
    return (
      <p className="text-muted-foreground text-center py-8">
        保有ポジションがありません
      </p>
    );
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>銘柄</TableHead>
          <TableHead>方向</TableHead>
          <TableHead className="text-right">数量</TableHead>
          <TableHead className="text-right">平均取得価格</TableHead>
          <TableHead className="text-right">現在価格</TableHead>
          <TableHead className="text-right">未実現損益</TableHead>
          <TableHead className="text-right">実現損益</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {positions.map((position) => (
          <TableRow key={`${position.symbol}-${position.exchange}`}>
            <TableCell className="font-medium">
              <div>{position.symbol}</div>
              <div className="text-xs text-muted-foreground">{position.exchange}</div>
            </TableCell>
            <TableCell>
              <Badge
                className={
                  position.side === "long"
                    ? "bg-green-100 text-green-800"
                    : "bg-red-100 text-red-800"
                }
              >
                {position.side === "long" ? "ロング" : "ショート"}
              </Badge>
            </TableCell>
            <TableCell className="text-right">{position.amount}</TableCell>
            <TableCell className="text-right">
              {formatJpy(position.average_entry_price)}
            </TableCell>
            <TableCell className="text-right">
              {formatJpy(position.current_price)}
            </TableCell>
            <TableCell className="text-right">
              <PnlCell value={position.unrealized_pnl} />
            </TableCell>
            <TableCell className="text-right">
              <PnlCell value={position.realized_pnl} />
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

// ---------------------------------------------------------------------------
// パフォーマンスメトリクスカード
// ---------------------------------------------------------------------------

function MetricCard({
  title,
  value,
  isLoading,
  highlight = false,
}: {
  title: string;
  value: string;
  isLoading: boolean;
  highlight?: boolean;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          {title}
        </CardTitle>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <Skeleton className="h-8 w-24" />
        ) : (
          <div
            className={`text-2xl font-bold ${
              highlight ? "text-primary" : ""
            }`}
          >
            {value}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function PortfolioPage() {
  const [period, setPeriod] = useState("30d");

  const {
    data: portfolio,
    isLoading: isPortfolioLoading,
  } = usePortfolioSummary();

  const {
    data: positions,
    isLoading: isPositionsLoading,
  } = usePositions();

  const {
    data: performance,
    isLoading: isPerformanceLoading,
  } = usePerformanceMetrics(period);

  // チャートデータのダミー生成（実際のAPIレスポンスを利用する）
  const chartData = performance
    ? [
        { date: "開始", value: 0 },
        { date: "現在", value: (performance.total_return ?? 0) },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">ポートフォリオ</h2>
        <p className="text-muted-foreground">保有資産と損益の概要</p>
      </div>

      {/* 総資産カード */}
      <div className="grid gap-4 md:grid-cols-3">
        <Card className="md:col-span-1">
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">
              総資産評価額
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isPortfolioLoading ? (
              <Skeleton className="h-10 w-40" />
            ) : (
              <>
                <div className="text-3xl font-bold">
                  {formatJpy(portfolio?.total_value_jpy)}
                </div>
                <div className="flex items-center gap-1 mt-2">
                  {(portfolio?.daily_pnl ?? 0) >= 0 ? (
                    <TrendingUp className="h-4 w-4 text-green-500" />
                  ) : (
                    <TrendingDown className="h-4 w-4 text-red-500" />
                  )}
                  <span
                    className={
                      (portfolio?.daily_pnl ?? 0) >= 0
                        ? "text-green-600 text-sm font-medium"
                        : "text-red-600 text-sm font-medium"
                    }
                  >
                    本日: {formatJpy(portfolio?.daily_pnl)}
                  </span>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">
              未実現損益
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isPortfolioLoading ? (
              <Skeleton className="h-10 w-32" />
            ) : (
              <PnlCell value={portfolio?.unrealized_pnl} />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">
              累計実現損益
            </CardTitle>
          </CardHeader>
          <CardContent>
            {isPortfolioLoading ? (
              <Skeleton className="h-10 w-32" />
            ) : (
              <PnlCell value={portfolio?.realized_pnl} />
            )}
          </CardContent>
        </Card>
      </div>

      {/* タブ: ポジション・パフォーマンス */}
      <Tabs defaultValue="positions">
        <TabsList>
          <TabsTrigger value="positions">保有資産</TabsTrigger>
          <TabsTrigger value="performance">パフォーマンス</TabsTrigger>
          <TabsTrigger value="chart">損益チャート</TabsTrigger>
        </TabsList>

        {/* 保有資産タブ */}
        <TabsContent value="positions" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle>保有ポジション</CardTitle>
            </CardHeader>
            <CardContent>
              <PositionsTable
                positions={positions}
                isLoading={isPositionsLoading}
              />
            </CardContent>
          </Card>
        </TabsContent>

        {/* パフォーマンスタブ */}
        <TabsContent value="performance" className="mt-4">
          <div className="flex justify-end mb-4">
            <Select value={period} onValueChange={setPeriod}>
              <SelectTrigger className="w-32">
                <SelectValue placeholder="期間" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="7d">7日間</SelectItem>
                <SelectItem value="30d">30日間</SelectItem>
                <SelectItem value="90d">90日間</SelectItem>
                <SelectItem value="365d">1年間</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            <MetricCard
              title="総リターン"
              value={formatJpy(performance?.total_return)}
              isLoading={isPerformanceLoading}
            />
            <MetricCard
              title="リターン率"
              value={formatPct(performance?.total_return_pct)}
              isLoading={isPerformanceLoading}
            />
            <MetricCard
              title="最大ドローダウン"
              value={formatPct(performance?.max_drawdown)}
              isLoading={isPerformanceLoading}
            />
            <MetricCard
              title="シャープレシオ"
              value={performance?.sharpe_ratio?.toFixed(2) ?? "---"}
              isLoading={isPerformanceLoading}
            />
            <MetricCard
              title="勝率"
              value={formatPct(performance?.win_rate)}
              isLoading={isPerformanceLoading}
            />
            <MetricCard
              title="総取引数"
              value={performance?.total_trades?.toString() ?? "---"}
              isLoading={isPerformanceLoading}
            />
          </div>
        </TabsContent>

        {/* 損益チャートタブ */}
        <TabsContent value="chart" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle>損益推移チャート</CardTitle>
            </CardHeader>
            <CardContent>
              {isPerformanceLoading ? (
                <Skeleton className="h-64 w-full" />
              ) : chartData.length > 0 ? (
                <ResponsiveContainer width="100%" height={300}>
                  <AreaChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="date" />
                    <YAxis />
                    <Tooltip
                      formatter={(value: number) => [formatJpy(value), "損益"]}
                    />
                    <Area
                      type="monotone"
                      dataKey="value"
                      stroke="#2563eb"
                      fill="#dbeafe"
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-muted-foreground text-center py-12">
                  データがありません
                </p>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
