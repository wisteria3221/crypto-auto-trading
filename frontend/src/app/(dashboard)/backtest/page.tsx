"use client";

/**
 * タスク 25.6: バックテストページ
 *
 * バックテスト実行と結果比較を行うバックテストページ
 */

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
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
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Play, AlertCircle, TrendingUp } from "lucide-react";
import { backtestApi, strategiesApi } from "@/lib/api-client";
import type { BacktestResult, BacktestRequest, Strategy } from "@/types/api";

// ---------------------------------------------------------------------------
// バックテストステータスバッジ
// ---------------------------------------------------------------------------

function BacktestStatusBadge({ status }: { status: BacktestResult["status"] }) {
  const config = {
    pending: { label: "待機中", className: "bg-yellow-500 text-white" },
    running: { label: "実行中", className: "bg-blue-500 text-white" },
    completed: { label: "完了", className: "bg-green-500 text-white" },
    failed: { label: "失敗", className: "bg-red-500 text-white" },
  };
  const { label, className } = config[status] ?? { label: status, className: "" };
  return <Badge className={className}>{label}</Badge>;
}

// ---------------------------------------------------------------------------
// パフォーマンス指標カード
// ---------------------------------------------------------------------------

function MetricCard({
  title,
  value,
  positive,
}: {
  title: string;
  value: string;
  positive?: boolean;
}) {
  return (
    <div className="p-4 rounded-lg border">
      <p className="text-sm text-muted-foreground">{title}</p>
      <p
        className={`text-xl font-bold mt-1 ${
          positive === true
            ? "text-green-600"
            : positive === false
            ? "text-red-600"
            : ""
        }`}
      >
        {value}
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// バックテスト結果詳細
// ---------------------------------------------------------------------------

function BacktestResultDetail({ result }: { result: BacktestResult }) {
  const formatJpy = (v: number) =>
    new Intl.NumberFormat("ja-JP", {
      style: "currency",
      currency: "JPY",
      maximumFractionDigits: 0,
    }).format(v);

  const formatPct = (v: number) => {
    const sign = v >= 0 ? "+" : "";
    return `${sign}${v.toFixed(2)}%`;
  };

  const equityCurveData = result.equity_curve?.map((point) => ({
    date: new Date(point.timestamp).toLocaleDateString("ja-JP"),
    value: point.value,
  })) ?? [];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
        <MetricCard
          title="最終資産"
          value={formatJpy(result.final_capital)}
        />
        <MetricCard
          title="総リターン"
          value={formatJpy(result.total_return)}
          positive={result.total_return >= 0}
        />
        <MetricCard
          title="リターン率"
          value={formatPct(result.total_return_pct)}
          positive={result.total_return_pct >= 0}
        />
        <MetricCard
          title="最大ドローダウン"
          value={formatPct(result.max_drawdown)}
          positive={false}
        />
        <MetricCard
          title="シャープレシオ"
          value={result.sharpe_ratio?.toFixed(2) ?? "---"}
        />
        <MetricCard
          title="勝率"
          value={formatPct(result.win_rate)}
          positive={result.win_rate >= 50}
        />
        <MetricCard
          title="プロフィットファクター"
          value={result.profit_factor?.toFixed(2) ?? "---"}
          positive={result.profit_factor >= 1}
        />
        <MetricCard
          title="総取引数"
          value={`${result.total_trades}回`}
        />
      </div>

      {/* エクイティカーブチャート */}
      {equityCurveData.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">エクイティカーブ</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={250}>
              <AreaChart data={equityCurveData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v) =>
                    `¥${new Intl.NumberFormat("ja-JP").format(v)}`
                  }
                  width={80}
                />
                <Tooltip
                  formatter={(v: number) => [formatJpy(v), "資産"]}
                />
                <Area
                  type="monotone"
                  dataKey="value"
                  stroke="#2563eb"
                  fill="#dbeafe"
                  strokeWidth={2}
                  dot={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function BacktestPage() {
  const queryClient = useQueryClient();
  const [selectedResultId, setSelectedResultId] = useState<string | null>(null);

  // バックテスト実行フォーム状態
  const [form, setForm] = useState<BacktestRequest>({
    strategy_id: "",
    symbol: "BTC/JPY",
    exchange: "coincheck",
    start_date: new Date(Date.now() - 90 * 24 * 3600 * 1000)
      .toISOString()
      .split("T")[0],
    end_date: new Date().toISOString().split("T")[0],
    initial_capital: 1000000,
    fee_rate: 0.001,
    slippage_pct: 0.001,
  });

  // 戦略一覧の取得
  const { data: strategies, isLoading: isStrategiesLoading } = useQuery({
    queryKey: ["strategies", "list"],
    queryFn: async () => {
      const res = await strategiesApi.getStrategies();
      return res.data as Strategy[];
    },
    staleTime: 60_000,
  });

  // バックテスト結果一覧の取得
  const {
    data: results,
    isLoading: isResultsLoading,
  } = useQuery({
    queryKey: ["backtest", "results"],
    queryFn: async () => {
      const res = await backtestApi.getBacktestResults();
      return res.data as BacktestResult[];
    },
    refetchInterval: 10_000, // 実行中の結果があれば自動更新
    staleTime: 5_000,
  });

  // バックテスト実行
  const runBacktest = useMutation({
    mutationFn: (data: BacktestRequest) => backtestApi.runBacktest(data),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["backtest", "results"] });
    },
  });

  const selectedResult = results?.find((r) => r.id === selectedResultId);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await runBacktest.mutateAsync(form);
  };

  const formatJpy = (v: number) =>
    new Intl.NumberFormat("ja-JP", {
      style: "currency",
      currency: "JPY",
      maximumFractionDigits: 0,
    }).format(v);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">バックテスト</h2>
        <p className="text-muted-foreground">戦略のバックテスト実行と結果分析</p>
      </div>

      <Tabs defaultValue="run">
        <TabsList>
          <TabsTrigger value="run">バックテスト実行</TabsTrigger>
          <TabsTrigger value="results">
            結果一覧
            {results && results.length > 0 && (
              <Badge variant="secondary" className="ml-2">
                {results.length}
              </Badge>
            )}
          </TabsTrigger>
          {selectedResult && (
            <TabsTrigger value="detail">詳細結果</TabsTrigger>
          )}
        </TabsList>

        {/* バックテスト実行フォーム */}
        <TabsContent value="run" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle>バックテスト設定</CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSubmit} className="space-y-4">
                <div className="grid gap-4 md:grid-cols-2">
                  {/* 戦略選択 */}
                  <div className="space-y-1">
                    <Label htmlFor="strategy">戦略</Label>
                    {isStrategiesLoading ? (
                      <Skeleton className="h-10 w-full" />
                    ) : (
                      <Select
                        value={form.strategy_id}
                        onValueChange={(v) =>
                          setForm((f) => ({ ...f, strategy_id: v }))
                        }
                      >
                        <SelectTrigger id="strategy">
                          <SelectValue placeholder="戦略を選択..." />
                        </SelectTrigger>
                        <SelectContent>
                          {strategies?.map((s) => (
                            <SelectItem key={s.id} value={s.id}>
                              {s.name}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    )}
                  </div>

                  {/* 銘柄 */}
                  <div className="space-y-1">
                    <Label htmlFor="symbol">銘柄</Label>
                    <Select
                      value={form.symbol}
                      onValueChange={(v) =>
                        setForm((f) => ({ ...f, symbol: v }))
                      }
                    >
                      <SelectTrigger id="symbol">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="BTC/JPY">BTC/JPY</SelectItem>
                        <SelectItem value="ETH/JPY">ETH/JPY</SelectItem>
                        <SelectItem value="XRP/JPY">XRP/JPY</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  {/* 開始日 */}
                  <div className="space-y-1">
                    <Label htmlFor="start_date">期間: 開始日</Label>
                    <Input
                      id="start_date"
                      type="date"
                      value={form.start_date}
                      onChange={(e) =>
                        setForm((f) => ({ ...f, start_date: e.target.value }))
                      }
                    />
                  </div>

                  {/* 終了日 */}
                  <div className="space-y-1">
                    <Label htmlFor="end_date">期間: 終了日</Label>
                    <Input
                      id="end_date"
                      type="date"
                      value={form.end_date}
                      onChange={(e) =>
                        setForm((f) => ({ ...f, end_date: e.target.value }))
                      }
                    />
                  </div>

                  {/* 初期資金 */}
                  <div className="space-y-1">
                    <Label htmlFor="initial_capital">初期資金 (円)</Label>
                    <Input
                      id="initial_capital"
                      type="number"
                      value={form.initial_capital}
                      onChange={(e) =>
                        setForm((f) => ({
                          ...f,
                          initial_capital: Number(e.target.value),
                        }))
                      }
                      min={1000}
                      step={1000}
                    />
                  </div>

                  {/* 手数料率 */}
                  <div className="space-y-1">
                    <Label htmlFor="fee_rate">手数料率</Label>
                    <Input
                      id="fee_rate"
                      type="number"
                      value={form.fee_rate}
                      onChange={(e) =>
                        setForm((f) => ({
                          ...f,
                          fee_rate: Number(e.target.value),
                        }))
                      }
                      min={0}
                      max={0.1}
                      step={0.0001}
                    />
                  </div>
                </div>

                <div className="flex justify-end">
                  <Button
                    type="submit"
                    disabled={!form.strategy_id || runBacktest.isPending}
                  >
                    {runBacktest.isPending ? (
                      "実行中..."
                    ) : (
                      <>
                        <Play className="h-4 w-4 mr-2" />
                        バックテスト実行
                      </>
                    )}
                  </Button>
                </div>

                {runBacktest.isError && (
                  <div className="flex items-center gap-2 text-red-500">
                    <AlertCircle className="h-4 w-4" />
                    <span>バックテストの実行に失敗しました</span>
                  </div>
                )}
              </form>
            </CardContent>
          </Card>
        </TabsContent>

        {/* 結果一覧 */}
        <TabsContent value="results" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle>バックテスト結果一覧</CardTitle>
            </CardHeader>
            <CardContent>
              {isResultsLoading ? (
                <div className="space-y-2">
                  {[...Array(3)].map((_, i) => (
                    <Skeleton key={i} className="h-14 w-full" />
                  ))}
                </div>
              ) : !results || results.length === 0 ? (
                <p className="text-muted-foreground text-center py-8">
                  バックテスト結果がありません。バックテスト実行タブから実行してください。
                </p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>戦略</TableHead>
                      <TableHead>銘柄</TableHead>
                      <TableHead>期間</TableHead>
                      <TableHead>ステータス</TableHead>
                      <TableHead className="text-right">リターン</TableHead>
                      <TableHead className="text-right">勝率</TableHead>
                      <TableHead className="text-right">シャープレシオ</TableHead>
                      <TableHead className="text-right">操作</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {results.map((result) => (
                      <TableRow key={result.id}>
                        <TableCell className="font-medium">
                          {result.strategy_name}
                        </TableCell>
                        <TableCell>{result.symbol}</TableCell>
                        <TableCell className="text-sm text-muted-foreground">
                          {result.start_date} ~ {result.end_date}
                        </TableCell>
                        <TableCell>
                          <BacktestStatusBadge status={result.status} />
                        </TableCell>
                        <TableCell className="text-right">
                          {result.status === "completed" ? (
                            <span
                              className={
                                result.total_return_pct >= 0
                                  ? "text-green-600 font-medium"
                                  : "text-red-600 font-medium"
                              }
                            >
                              {result.total_return_pct >= 0 ? "+" : ""}
                              {result.total_return_pct?.toFixed(2)}%
                            </span>
                          ) : (
                            "---"
                          )}
                        </TableCell>
                        <TableCell className="text-right">
                          {result.status === "completed"
                            ? `${result.win_rate?.toFixed(1)}%`
                            : "---"}
                        </TableCell>
                        <TableCell className="text-right">
                          {result.status === "completed"
                            ? result.sharpe_ratio?.toFixed(2)
                            : "---"}
                        </TableCell>
                        <TableCell className="text-right">
                          {result.status === "completed" && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => setSelectedResultId(result.id)}
                            >
                              <TrendingUp className="h-4 w-4 mr-1" />
                              詳細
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
        </TabsContent>

        {/* 詳細結果 */}
        {selectedResult && (
          <TabsContent value="detail" className="mt-4">
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-lg font-semibold">
                    {selectedResult.strategy_name} - {selectedResult.symbol}
                  </h3>
                  <p className="text-sm text-muted-foreground">
                    {selectedResult.start_date} ~ {selectedResult.end_date} |
                    初期資金: {formatJpy(selectedResult.initial_capital)}
                  </p>
                </div>
                <BacktestStatusBadge status={selectedResult.status} />
              </div>

              <BacktestResultDetail result={selectedResult} />
            </div>
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}
