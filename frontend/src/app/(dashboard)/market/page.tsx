"use client";

/**
 * タスク 25.5: マーケットページ
 *
 * 価格チャートをインタラクティブに表示するマーケットデータページ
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
  CandlestickChart,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { TrendingUp, TrendingDown, Wifi, WifiOff } from "lucide-react";
import { useTicker, useOHLCV } from "@/hooks/use-market-data";
import { useRealtimeTicker } from "@/hooks/use-websocket";
import type { OHLCV } from "@/types/api";

// ---------------------------------------------------------------------------
// 対応銘柄・時間足定義
// ---------------------------------------------------------------------------

const SYMBOLS = [
  { value: "BTC/JPY", label: "BTC/JPY" },
  { value: "ETH/JPY", label: "ETH/JPY" },
  { value: "XRP/JPY", label: "XRP/JPY" },
];

const TIMEFRAMES = [
  { value: "1m", label: "1分足" },
  { value: "5m", label: "5分足" },
  { value: "15m", label: "15分足" },
  { value: "1h", label: "1時間足" },
  { value: "4h", label: "4時間足" },
  { value: "1d", label: "日足" },
];

const EXCHANGES = [
  { value: "coincheck", label: "Coincheck" },
];

// ---------------------------------------------------------------------------
// 価格フォーマット
// ---------------------------------------------------------------------------

function formatPrice(value: number | undefined | null): string {
  if (value === undefined || value === null) return "---";
  return new Intl.NumberFormat("ja-JP", {
    maximumFractionDigits: 0,
  }).format(value);
}

function formatChange(value: number | undefined | null): string {
  if (value === undefined || value === null) return "---";
  const sign = value >= 0 ? "+" : "";
  return `${sign}${value.toFixed(2)}%`;
}

// ---------------------------------------------------------------------------
// ティッカー情報カード
// ---------------------------------------------------------------------------

function TickerCard({
  symbol,
  exchange,
}: {
  symbol: string;
  exchange: string;
}) {
  const { ticker: restTicker, isLoading } = useTicker(symbol, exchange);
  const { ticker: wsTicker, isConnected } = useRealtimeTicker(symbol);

  // WebSocketからのデータが優先
  const ticker = wsTicker ?? restTicker;

  const isPositive = (ticker?.change_pct_24h ?? 0) >= 0;

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="text-lg">{symbol}</CardTitle>
          <Badge variant="outline" className="text-xs">
            {isConnected ? (
              <>
                <Wifi className="h-3 w-3 mr-1 text-green-500" />
                ライブ
              </>
            ) : (
              <>
                <WifiOff className="h-3 w-3 mr-1 text-gray-400" />
                ポーリング
              </>
            )}
          </Badge>
        </div>
      </CardHeader>
      <CardContent>
        {isLoading && !ticker ? (
          <Skeleton className="h-12 w-40" />
        ) : (
          <>
            <div className="text-3xl font-bold">
              ¥{formatPrice(ticker?.last)}
            </div>
            <div className="flex items-center gap-2 mt-1">
              {isPositive ? (
                <TrendingUp className="h-4 w-4 text-green-500" />
              ) : (
                <TrendingDown className="h-4 w-4 text-red-500" />
              )}
              <span
                className={
                  isPositive ? "text-green-600 text-sm" : "text-red-600 text-sm"
                }
              >
                {formatChange(ticker?.change_pct_24h)} (24h)
              </span>
            </div>
            <div className="grid grid-cols-2 gap-4 mt-3 text-sm">
              <div>
                <p className="text-muted-foreground">買値 (Bid)</p>
                <p className="font-medium">¥{formatPrice(ticker?.bid)}</p>
              </div>
              <div>
                <p className="text-muted-foreground">売値 (Ask)</p>
                <p className="font-medium">¥{formatPrice(ticker?.ask)}</p>
              </div>
              <div>
                <p className="text-muted-foreground">24h 高値</p>
                <p className="font-medium">¥{formatPrice(ticker?.high_24h)}</p>
              </div>
              <div>
                <p className="text-muted-foreground">24h 安値</p>
                <p className="font-medium">¥{formatPrice(ticker?.low_24h)}</p>
              </div>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// OHLCVチャート
// ---------------------------------------------------------------------------

function OHLCVChart({
  symbol,
  exchange,
  timeframe,
}: {
  symbol: string;
  exchange: string;
  timeframe: string;
}) {
  const { data: ohlcv, isLoading } = useOHLCV(symbol, exchange, timeframe, 100);

  // チャートデータを変換
  const chartData =
    ohlcv?.map((candle: OHLCV) => ({
      time: new Date(candle.timestamp).toLocaleString("ja-JP", {
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      }),
      close: candle.close,
      open: candle.open,
      high: candle.high,
      low: candle.low,
      volume: candle.volume,
    })) ?? [];

  if (isLoading) {
    return <Skeleton className="h-80 w-full" />;
  }

  if (chartData.length === 0) {
    return (
      <div className="h-80 flex items-center justify-center text-muted-foreground">
        データがありません
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={320}>
      <AreaChart data={chartData} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
        <XAxis
          dataKey="time"
          tick={{ fontSize: 11 }}
          tickLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          tick={{ fontSize: 11 }}
          tickLine={false}
          tickFormatter={(v) => `¥${new Intl.NumberFormat("ja-JP").format(v)}`}
          domain={["auto", "auto"]}
          width={80}
        />
        <Tooltip
          formatter={(value: number) => [
            `¥${new Intl.NumberFormat("ja-JP").format(value)}`,
            "終値",
          ]}
          labelFormatter={(label) => `日時: ${label}`}
        />
        <Area
          type="monotone"
          dataKey="close"
          stroke="#2563eb"
          fill="#dbeafe"
          strokeWidth={2}
          dot={false}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}

// ---------------------------------------------------------------------------
// メインコンポーネント
// ---------------------------------------------------------------------------

export default function MarketPage() {
  const [selectedSymbol, setSelectedSymbol] = useState("BTC/JPY");
  const [selectedExchange, setSelectedExchange] = useState("coincheck");
  const [selectedTimeframe, setSelectedTimeframe] = useState("1h");

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-bold tracking-tight">マーケットデータ</h2>
        <p className="text-muted-foreground">リアルタイム価格チャートと板情報</p>
      </div>

      {/* コントロールバー */}
      <Card>
        <CardContent className="pt-4">
          <div className="flex flex-wrap gap-3">
            {/* 銘柄選択 */}
            <div>
              <label className="text-sm font-medium mb-1 block">銘柄</label>
              <Select value={selectedSymbol} onValueChange={setSelectedSymbol}>
                <SelectTrigger className="w-36">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {SYMBOLS.map((s) => (
                    <SelectItem key={s.value} value={s.value}>
                      {s.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* 取引所選択 */}
            <div>
              <label className="text-sm font-medium mb-1 block">取引所</label>
              <Select value={selectedExchange} onValueChange={setSelectedExchange}>
                <SelectTrigger className="w-40">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {EXCHANGES.map((e) => (
                    <SelectItem key={e.value} value={e.value}>
                      {e.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* 時間足選択 */}
            <div>
              <label className="text-sm font-medium mb-1 block">時間足</label>
              <Select value={selectedTimeframe} onValueChange={setSelectedTimeframe}>
                <SelectTrigger className="w-28">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {TIMEFRAMES.map((t) => (
                    <SelectItem key={t.value} value={t.value}>
                      {t.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* ティッカー情報 */}
      <TickerCard symbol={selectedSymbol} exchange={selectedExchange} />

      {/* 価格チャート */}
      <Card>
        <CardHeader>
          <CardTitle>
            {selectedSymbol} 価格チャート ({selectedTimeframe})
          </CardTitle>
        </CardHeader>
        <CardContent>
          <OHLCVChart
            symbol={selectedSymbol}
            exchange={selectedExchange}
            timeframe={selectedTimeframe}
          />
        </CardContent>
      </Card>
    </div>
  );
}
