/**
 * バックエンドAPI型定義
 * FastAPI バックエンドのレスポンス型と一致させる
 */

// ---------------------------------------------------------------------------
// 共通型
// ---------------------------------------------------------------------------

export interface ApiResponse<T> {
  data: T;
  message?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface ApiError {
  detail: string;
  status_code: number;
}

// ---------------------------------------------------------------------------
// 認証
// ---------------------------------------------------------------------------

export interface LoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface RefreshTokenRequest {
  refresh_token: string;
}

// ---------------------------------------------------------------------------
// マーケットデータ
// ---------------------------------------------------------------------------

export type OrderSide = "buy" | "sell";
export type OrderType = "market" | "limit" | "stop" | "stop_limit";
export type OrderStatus =
  | "pending"
  | "open"
  | "filled"
  | "partially_filled"
  | "cancelled"
  | "rejected"
  | "expired";

export interface MarketData {
  symbol: string;
  exchange: string;
  bid: number;
  ask: number;
  last: number;
  volume: number;
  timestamp: string;
}

export interface OHLCV {
  symbol: string;
  exchange: string;
  timeframe: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  timestamp: string;
}

export interface Ticker {
  symbol: string;
  exchange: string;
  bid: number;
  ask: number;
  last: number;
  change_24h: number;
  change_pct_24h: number;
  volume_24h: number;
  high_24h: number;
  low_24h: number;
  timestamp: string;
}

// ---------------------------------------------------------------------------
// 戦略
// ---------------------------------------------------------------------------

export type StrategyStatus = "active" | "inactive" | "paused" | "error";
export type SignalType = "buy" | "sell" | "hold";

export interface StrategyParameter {
  name: string;
  value: number | string | boolean;
  type: "int" | "float" | "str" | "bool";
  description?: string;
}

export interface Strategy {
  id: string;
  name: string;
  description: string;
  status: StrategyStatus;
  parameters: StrategyParameter[];
  symbols: string[];
  exchange: string;
  created_at: string;
  updated_at: string;
}

export interface StrategySignal {
  strategy_id: string;
  symbol: string;
  signal: SignalType;
  strength: number;
  timestamp: string;
  metadata?: Record<string, unknown>;
}

// ---------------------------------------------------------------------------
// 注文
// ---------------------------------------------------------------------------

export interface Order {
  id: string;
  exchange_order_id?: string;
  symbol: string;
  exchange: string;
  side: OrderSide;
  type: OrderType;
  status: OrderStatus;
  amount: number;
  price?: number;
  filled_amount: number;
  average_price?: number;
  fee?: number;
  fee_currency?: string;
  strategy_id?: string;
  created_at: string;
  updated_at: string;
}

export interface CreateOrderRequest {
  symbol: string;
  exchange: string;
  side: OrderSide;
  type: OrderType;
  amount: number;
  price?: number;
  strategy_id?: string;
}

// ---------------------------------------------------------------------------
// ポートフォリオ
// ---------------------------------------------------------------------------

export interface Position {
  symbol: string;
  exchange: string;
  side: "long" | "short";
  amount: number;
  average_entry_price: number;
  current_price: number;
  unrealized_pnl: number;
  realized_pnl: number;
  updated_at: string;
}

export interface Portfolio {
  id: string;
  total_value_jpy: number;
  total_value_usd: number;
  unrealized_pnl: number;
  realized_pnl: number;
  daily_pnl: number;
  positions: Position[];
  updated_at: string;
}

export interface PerformanceMetrics {
  total_return: number;
  total_return_pct: number;
  daily_return: number;
  max_drawdown: number;
  sharpe_ratio: number;
  win_rate: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  period_start: string;
  period_end: string;
}

// ---------------------------------------------------------------------------
// リスク管理
// ---------------------------------------------------------------------------

export interface RiskRule {
  id: string;
  name: string;
  rule_type: string;
  threshold: number;
  action: "warn" | "halt" | "reduce";
  enabled: boolean;
  description?: string;
}

export interface RiskStatus {
  overall: "normal" | "warning" | "critical";
  daily_loss_pct: number;
  max_position_pct: number;
  open_positions: number;
  alerts: RiskAlert[];
}

export interface RiskAlert {
  id: string;
  rule_id: string;
  message: string;
  severity: "low" | "medium" | "high" | "critical";
  timestamp: string;
}

// ---------------------------------------------------------------------------
// システム
// ---------------------------------------------------------------------------

export interface SystemHealth {
  status: "healthy" | "degraded" | "unhealthy";
  version: string;
  uptime_seconds: number;
  components: ComponentHealth[];
  timestamp: string;
}

export interface ComponentHealth {
  name: string;
  status: "healthy" | "degraded" | "unhealthy";
  message?: string;
  latency_ms?: number;
}

export interface SystemMetrics {
  cpu_usage_pct: number;
  memory_usage_pct: number;
  active_strategies: number;
  open_positions: number;
  orders_today: number;
  api_requests_per_minute: number;
  websocket_connections: number;
  timestamp: string;
}

// ---------------------------------------------------------------------------
// バックテスト
// ---------------------------------------------------------------------------

export type BacktestStatus = "pending" | "running" | "completed" | "failed";

export interface BacktestRequest {
  strategy_id: string;
  symbol: string;
  exchange: string;
  start_date: string;
  end_date: string;
  initial_capital: number;
  fee_rate?: number;
  slippage_pct?: number;
}

export interface BacktestResult {
  id: string;
  strategy_id: string;
  strategy_name: string;
  symbol: string;
  exchange: string;
  start_date: string;
  end_date: string;
  status: BacktestStatus;
  initial_capital: number;
  final_capital: number;
  total_return: number;
  total_return_pct: number;
  max_drawdown: number;
  sharpe_ratio: number;
  win_rate: number;
  profit_factor: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  equity_curve: { timestamp: string; value: number }[];
  created_at: string;
  completed_at?: string;
}

// ---------------------------------------------------------------------------
// 設定
// ---------------------------------------------------------------------------

export interface NotificationSettings {
  slack_webhook_url?: string;
  slack_channel?: string;
  notify_on_fill: boolean;
  notify_on_error: boolean;
  notify_on_risk_halt: boolean;
}

export interface ExchangeSettings {
  exchange: string;
  api_key?: string;
  api_secret?: string;
  sandbox: boolean;
  enabled: boolean;
}

export interface SystemSettings {
  notification: NotificationSettings;
  exchanges: ExchangeSettings[];
}
