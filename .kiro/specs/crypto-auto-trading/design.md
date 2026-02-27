# 技術設計書: crypto-auto-trading

## 1. 概要

本設計書は、仮想通貨自動取引システム「crypto-auto-trading」の技術アーキテクチャおよびコンポーネント設計を定義する。本システムは、仮想通貨取引所からリアルタイムマーケットデータを収集し、テクニカル指標に基づく取引戦略を実行し、リスク管理の下で自動的に注文を発行・管理することで収益を得ることを目的とする。

設計はクリーンアーキテクチャに準拠し、SOLID原則に従い、各レイヤーの独立性とテスタビリティを確保する。

---

## 2. アーキテクチャ概要

### 2.1 クリーンアーキテクチャ レイヤー構成

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Frameworks & Drivers (外側)                      │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ │
│  │ CCXT     │ │ PostgreSQL│ │ Redis   │ │ Slack/   │ │ FastAPI  │ │
│  │ Exchange │ │ TimescaleDB│ │ Pub/Sub │ │ LINE API │ │ WebSocket│ │
│  │ Adapters │ │          │ │         │ │          │ │ Server   │ │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────────┘ │
│ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │
│                    Interface Adapters                               │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │ Exchange     │ │ Repository   │ │ Notification │               │
│  │ Gateway Impl │ │ Impl         │ │ Gateway Impl │               │
│  └──────────────┘ └──────────────┘ └──────────────┘               │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │ REST API     │ │ CLI          │ │ Presenter    │               │
│  │ Controller   │ │ Controller   │ │              │               │
│  └──────────────┘ └──────────────┘ └──────────────┘               │
│  ┌─────────────────────────────────────────────────┐               │
│  │ Next.js Web Dashboard (frontend/)               │               │
│  │ TanStack Query → REST API → WebSocket           │               │
│  └─────────────────────────────────────────────────┘               │
│ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │
│                    Use Cases                                        │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │ Collect      │ │ Execute      │ │ Manage       │               │
│  │ MarketData   │ │ Strategy     │ │ Orders       │               │
│  └──────────────┘ └──────────────┘ └──────────────┘               │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │ Evaluate     │ │ Run          │ │ Manage       │               │
│  │ Risk         │ │ Backtest     │ │ Portfolio    │               │
│  └──────────────┘ └──────────────┘ └──────────────┘               │
│ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ │
│                    Entities (内側)                                   │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ │
│  │ OHLCV    │ │ Signal   │ │ Order    │ │ Position │ │ Portfolio│ │
│  │ Tick     │ │ Strategy │ │ Trade    │ │ Risk     │ │ Config   │ │
│  │ OrderBook│ │ Indicator│ │          │ │ Rule     │ │          │ │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────────┘ │
└─────────────────────────────────────────────────────────────────────┘
```

### 2.2 技術スタック

| カテゴリ | 技術 | バージョン | 選定理由 |
|---------|------|-----------|---------|
| 言語 | Python | 3.12+ | asyncio による非同期処理、金融・データ分析エコシステムの豊富さ |
| 取引所API統合 | CCXT | 4.5.x | 108+取引所対応、REST/WebSocket統一API |
| テクニカル指標 | pandas-ta | 0.3.x | 150+指標、Pandas統合、NumPy高速演算 |
| データフレーム | pandas / NumPy | 最新安定版 | OHLCV処理・テクニカル指標算出の標準ライブラリ |
| 非同期処理 | asyncio + aiohttp | 標準ライブラリ | WebSocket接続・並行データ取得 |
| Web API | FastAPI | 0.128.x | 非同期対応REST API、自動OpenAPIドキュメント |
| データベース | PostgreSQL + TimescaleDB | 16+ / 2.x | 時系列データ最適化、OHLCV高速集計 |
| キャッシュ/Pub-Sub | Redis | 7.x | リアルタイムデータ配信、イベントバス |
| 暗号化 | cryptography (Fernet) | 最新安定版 | APIキー暗号化保存 |
| 設定管理 | Pydantic Settings | 2.x | 型安全な設定バリデーション |
| テスト | pytest + pytest-asyncio | 最新安定版 | 非同期テスト対応 |
| ログ | structlog | 最新安定版 | 構造化ログ出力 |
| フロントエンド | Next.js | 15.x | React SSR/SSG、App Router、TypeScript対応 |
| UIコンポーネント | shadcn/ui + Tailwind CSS | 最新安定版 | 高品質UIコンポーネント、カスタマイズ性 |
| チャート | Lightweight Charts (TradingView) | 最新安定版 | 金融チャート表示に最適化 |
| 状態管理 | TanStack Query | 5.x | サーバー状態管理、リアルタイムデータ同期 |

### 2.3 システム全体データフロー

```
┌──────────────┐    WebSocket/REST     ┌─────────────────┐
│  取引所API    │ ─────────────────────▶│ マーケットデータ  │
│ (Binance等)  │                       │   収集サービス    │
└──────────────┘                       └────────┬────────┘
                                                │
                                    ┌───────────▼───────────┐
                                    │  イベントバス (Redis)   │
                                    │  MarketDataUpdated     │
                                    └───┬───────┬───────┬───┘
                                        │       │       │
                    ┌───────────────────▼┐  ┌──▼──┐  ┌─▼──────────────┐
                    │  取引戦略エンジン    │  │ リスク│  │ ポートフォリオ   │
                    │  (シグナル生成)     │  │ 監視 │  │   更新          │
                    └────────┬──────────┘  └──┬──┘  └────────────────┘
                             │                │
                    ┌────────▼────────────────▼──┐
                    │      注文管理サービス        │
                    │  (リスク検証 → 注文送信)     │
                    └────────┬───────────────────┘
                             │
                    ┌────────▼────────┐    ┌───────────────┐
                    │  取引所API       │───▶│ 通知サービス   │
                    │  (注文実行)      │    │ (Slack/LINE)  │
                    └─────────────────┘    └───────────────┘
```

---

## 3. Entities層 (ドメインモデル)

### 3.1 マーケットデータ エンティティ

**要件トレーサビリティ**: 1

```
Entity: CurrencyPair
├── base: str                      # 基軸通貨 (例: "BTC")
├── quote: str                     # 決済通貨 (例: "USDT")
├── exchange_id: str               # 取引所識別子
└── symbol: str                    # 統合シンボル (例: "BTC/USDT")

Entity: Tick
├── currency_pair: CurrencyPair
├── price: Decimal
├── volume: Decimal
├── timestamp: datetime
├── bid: Decimal
├── ask: Decimal
└── exchange_id: str

Entity: OHLCV
├── currency_pair: CurrencyPair
├── timeframe: Timeframe           # Enum: 1m, 5m, 15m, 1h, 4h, 1d
├── open: Decimal
├── high: Decimal
├── low: Decimal
├── close: Decimal
├── volume: Decimal
├── timestamp: datetime
└── is_closed: bool

Entity: OrderBookEntry
├── price: Decimal
├── amount: Decimal
└── side: OrderSide                # Enum: BID, ASK

Entity: OrderBook
├── currency_pair: CurrencyPair
├── bids: list[OrderBookEntry]
├── asks: list[OrderBookEntry]
├── timestamp: datetime
└── exchange_id: str

ValueObject: Timeframe
# Enum: M1, M5, M15, H1, H4, D1
```

### 3.2 取引戦略 エンティティ

**要件トレーサビリティ**: 2

```
Entity: TradingStrategy
├── strategy_id: str
├── name: str
├── description: str
├── parameters: dict[str, StrategyParameter]
├── target_pairs: list[CurrencyPair]
├── target_timeframes: list[Timeframe]
├── is_active: bool
├── created_at: datetime
├── updated_at: datetime
├── evaluate(market_data: MarketDataSnapshot) -> Optional[Signal]
└── validate_parameters() -> ValidationResult

Entity: Signal
├── signal_id: str
├── strategy_id: str
├── currency_pair: CurrencyPair
├── signal_type: SignalType        # Enum: BUY, SELL
├── recommended_quantity: Decimal
├── confidence: float              # 0.0 - 1.0
├── price_at_signal: Decimal
├── generated_at: datetime
├── metadata: dict[str, Any]       # 戦略固有の追加情報
└── is_valid() -> bool

ValueObject: StrategyParameter
├── name: str
├── value: float | int | str
├── min_value: Optional[float]
├── max_value: Optional[float]
└── description: str

Entity: IndicatorResult
├── indicator_type: IndicatorType  # Enum: SMA, EMA, RSI, MACD, BB, etc.
├── values: dict[str, Decimal | list[Decimal]]
├── timestamp: datetime
└── parameters: dict[str, float | int]
```

### 3.3 注文・取引 エンティティ

**要件トレーサビリティ**: 4

```
Entity: Order
├── order_id: str                  # 内部ID
├── exchange_order_id: Optional[str]  # 取引所側ID
├── currency_pair: CurrencyPair
├── order_type: OrderType          # Enum: MARKET, LIMIT, STOP_LIMIT
├── side: OrderSide                # Enum: BUY, SELL
├── quantity: Decimal
├── price: Optional[Decimal]       # 成行の場合 None
├── stop_price: Optional[Decimal]  # 逆指値価格
├── status: OrderStatus            # Enum: PENDING, SUBMITTED, PARTIAL, FILLED, CANCELLED, FAILED
├── filled_quantity: Decimal
├── average_fill_price: Optional[Decimal]
├── signal_id: Optional[str]       # 元シグナルへの参照
├── exchange_id: str
├── created_at: datetime
├── updated_at: datetime
├── error_message: Optional[str]
├── cancel_condition: Optional[CancelCondition]
├── is_terminal() -> bool
└── remaining_quantity() -> Decimal

Entity: Trade
├── trade_id: str
├── order_id: str
├── currency_pair: CurrencyPair
├── side: OrderSide
├── quantity: Decimal
├── price: Decimal
├── fee: Decimal
├── fee_currency: str
├── executed_at: datetime
└── exchange_id: str

ValueObject: CancelCondition
├── max_age_seconds: Optional[int]
├── max_price_deviation_percent: Optional[float]
└── is_met(current_price: Decimal, elapsed: timedelta) -> bool
```

### 3.4 リスク管理 エンティティ

**要件トレーサビリティ**: 5

```
Entity: RiskRule
├── rule_id: str
├── rule_type: RiskRuleType
│   # Enum: MAX_LOSS_PER_TRADE, DAILY_LOSS_LIMIT,
│   #       POSITION_SIZE_LIMIT, MAX_LEVERAGE, EXCHANGE_POSITION_LIMIT
├── scope: RiskScope               # Enum: GLOBAL, PER_PAIR, PER_EXCHANGE
├── currency_pair: Optional[CurrencyPair]  # PER_PAIR の場合
├── exchange_id: Optional[str]     # PER_EXCHANGE の場合
├── threshold: Decimal
├── is_active: bool
└── evaluate(context: RiskContext) -> RiskEvaluationResult

ValueObject: RiskContext
├── current_positions: list[Position]
├── pending_orders: list[Order]
├── daily_pnl: Decimal
├── total_equity: Decimal
├── proposed_order: Order
└── current_prices: dict[CurrencyPair, Decimal]

ValueObject: RiskEvaluationResult
├── is_approved: bool
├── violated_rules: list[RiskRule]
├── rejection_reasons: list[str]
└── warnings: list[str]

Entity: AnomalyDetection
├── detection_type: AnomalyType    # Enum: FLASH_CRASH, EXTREME_VOLUME, SPREAD_ANOMALY
├── currency_pair: CurrencyPair
├── detected_at: datetime
├── severity: Severity             # Enum: WARNING, CRITICAL
├── details: dict[str, Any]
└── should_halt_trading() -> bool
```

### 3.5 ポートフォリオ エンティティ

**要件トレーサビリティ**: 6

```
Entity: Position
├── position_id: str
├── currency_pair: CurrencyPair
├── exchange_id: str
├── side: PositionSide             # Enum: LONG, SHORT, SPOT
├── quantity: Decimal
├── entry_price: Decimal
├── current_price: Decimal
├── unrealized_pnl: Decimal
├── stop_loss_price: Optional[Decimal]
├── opened_at: datetime
└── calculate_pnl(current_price: Decimal) -> Decimal

Entity: Portfolio
├── portfolio_id: str
├── positions: list[Position]
├── balances: dict[str, Balance]   # exchange_id -> Balance
├── base_currency: str             # 基準通貨 (例: "USDT")
├── total_equity() -> Decimal
├── roi() -> Decimal
├── annualized_return(start_date: datetime) -> Decimal
└── max_drawdown(history: list[PortfolioSnapshot]) -> Decimal

ValueObject: Balance
├── exchange_id: str
├── currency: str
├── free: Decimal
├── used: Decimal
├── total: Decimal
└── updated_at: datetime

Entity: PortfolioSnapshot
├── snapshot_id: str
├── portfolio_id: str
├── total_equity: Decimal
├── positions_summary: dict[str, Decimal]
├── timestamp: datetime
└── period: SnapshotPeriod         # Enum: DAILY, WEEKLY, MONTHLY

Entity: PnLRecord
├── record_id: str
├── currency_pair: CurrencyPair
├── realized_pnl: Decimal
├── unrealized_pnl: Decimal
├── period: SnapshotPeriod
├── start_date: datetime
└── end_date: datetime
```

### 3.6 バックテスト エンティティ

**要件トレーサビリティ**: 3

```
Entity: BacktestConfig
├── config_id: str
├── strategy: TradingStrategy
├── currency_pairs: list[CurrencyPair]
├── start_date: datetime
├── end_date: datetime
├── initial_capital: Decimal
├── fee_rate: Decimal              # 取引手数料率
├── slippage_rate: Decimal         # スリッページ率
└── parameter_sets: Optional[list[dict[str, Any]]]  # パラメータ最適化用

Entity: BacktestResult
├── result_id: str
├── config_id: str
├── strategy_parameters: dict[str, Any]
├── total_pnl: Decimal
├── win_rate: float
├── max_drawdown: Decimal
├── sharpe_ratio: float
├── profit_factor: float
├── total_trades: int
├── winning_trades: int
├── losing_trades: int
├── trades: list[BacktestTrade]
├── equity_curve: list[EquityPoint]
└── generate_report() -> BacktestReport

ValueObject: BacktestTrade
├── entry_time: datetime
├── exit_time: datetime
├── side: OrderSide
├── entry_price: Decimal
├── exit_price: Decimal
├── quantity: Decimal
├── pnl: Decimal
├── fee: Decimal
└── slippage: Decimal

ValueObject: EquityPoint
├── timestamp: datetime
└── equity: Decimal
```

### 3.7 設定・認証 エンティティ

**要件トレーサビリティ**: 9, 10

```
Entity: ExchangeConfig
├── exchange_id: str
├── name: str
├── is_active: bool
├── api_key_encrypted: bytes       # 暗号化済みAPIキー
├── api_secret_encrypted: bytes    # 暗号化済みシークレット
├── permissions: list[ApiPermission]  # Enum: READ, TRADE (出金権限なし)
├── rate_limit: RateLimitConfig
├── max_position_amount: Decimal
├── ip_whitelist: Optional[list[str]]
├── key_rotation_interval_days: int
├── last_key_rotation: Optional[datetime]
└── needs_key_rotation() -> bool

Entity: TradingConfig
├── config_id: str
├── target_pairs: list[CurrencyPair]
├── active_strategies: list[str]   # strategy_id のリスト
├── risk_rules: list[RiskRule]
├── notification_settings: NotificationConfig
├── version: int
├── updated_at: datetime
├── updated_by: str
└── changelog: list[ConfigChange]

ValueObject: ConfigChange
├── changed_at: datetime
├── field_path: str
├── old_value: str
├── new_value: str
└── changed_by: str

ValueObject: RateLimitConfig
├── max_requests_per_second: int
├── max_requests_per_minute: int
├── burst_limit: int
└── current_usage: int
```

### 3.8 通知 エンティティ

**要件トレーサビリティ**: 7

```
Entity: NotificationConfig
├── channels: list[NotificationChannel]
├── rules: list[NotificationRule]
└── get_channels_for_event(event_type: NotificationEventType) -> list[NotificationChannel]

ValueObject: NotificationChannel
├── channel_type: ChannelType      # Enum: SLACK, LINE, EMAIL
├── endpoint: str                  # WebhookURL or email address
├── is_active: bool
└── config: dict[str, str]         # チャネル固有設定

ValueObject: NotificationRule
├── event_type: NotificationEventType
│   # Enum: TRADE_EXECUTED, RISK_HALT, SYSTEM_ERROR,
│   #       PNL_THRESHOLD, CONNECTION_LOST
├── channels: list[ChannelType]
├── is_active: bool
└── threshold: Optional[Decimal]   # PNL_THRESHOLD の場合

Entity: Notification
├── notification_id: str
├── event_type: NotificationEventType
├── message: str
├── details: dict[str, Any]
├── severity: Severity
├── sent_at: Optional[datetime]
├── channels_sent: list[ChannelType]
└── is_sent: bool
```

---

## 4. Use Cases層

### 4.1 マーケットデータ収集 ユースケース

**要件トレーサビリティ**: 1

```
UseCase: CollectMarketDataUseCase
依存インターフェース:
├── ExchangeGateway                # 取引所API抽象
├── MarketDataRepository           # マーケットデータ永続化
├── EventPublisher                 # イベント発行
└── RateLimiter                    # レートリミット管理

メソッド:
├── start_realtime_collection(exchange_id: str, pairs: list[CurrencyPair]) -> None
│   処理フロー:
│   1. ExchangeGateway.subscribe_ticks(pairs) で WebSocket 接続開始
│   2. 受信した Tick を MarketDataRepository.save_tick() で保存
│   3. EventPublisher.publish(MarketDataUpdated) でイベント発行
│   4. OHLCV を各 Timeframe で集計・保存
│   5. エラー時: ログ記録 → リトライ間隔待機 → 再接続
│
├── collect_orderbook(exchange_id: str, pair: CurrencyPair) -> OrderBook
│   処理フロー:
│   1. RateLimiter.acquire() でリクエスト可否確認
│   2. ExchangeGateway.fetch_orderbook(pair) で板情報取得
│   3. MarketDataRepository.save_orderbook() で保存
│   4. 取得した OrderBook を返却
│
├── aggregate_ohlcv(pair: CurrencyPair, timeframe: Timeframe) -> OHLCV
│   処理フロー:
│   1. Tick データから指定 Timeframe の OHLCV を集計
│   2. MarketDataRepository.save_ohlcv() で保存
│   3. 確定足の場合 is_closed = True を設定
│
└── handle_rate_limit(exchange_id: str) -> None
    処理フロー:
    1. RateLimiter.is_limited() を確認
    2. 制限到達時: リクエスト頻度を自動調整
    3. 調整内容をログ記録
```

### 4.2 取引戦略実行 ユースケース

**要件トレーサビリティ**: 2

```
UseCase: ExecuteStrategyUseCase
依存インターフェース:
├── StrategyRegistry               # 戦略の登録・取得
├── MarketDataRepository           # マーケットデータ参照
├── IndicatorCalculator            # テクニカル指標算出
├── EventPublisher                 # イベント発行
└── ConfigRepository               # 設定参照

メソッド:
├── evaluate_all_strategies(market_data_event: MarketDataUpdated) -> list[Signal]
│   処理フロー:
│   1. StrategyRegistry.get_active_strategies() でアクティブ戦略を取得
│   2. 各戦略に対して最新マーケットデータを供給
│   3. IndicatorCalculator を通じてテクニカル指標を算出
│   4. strategy.evaluate(market_data_snapshot) でシグナル評価
│   5. 有効なシグナルを EventPublisher.publish(SignalGenerated) で発行
│   6. 生成されたシグナル一覧を返却
│
├── register_strategy(strategy: TradingStrategy) -> None
│   処理フロー:
│   1. strategy.validate_parameters() でパラメータ検証
│   2. StrategyRegistry.register(strategy) で登録
│   3. ログ記録
│
├── update_strategy_parameters(strategy_id: str, params: dict) -> None
│   処理フロー:
│   1. StrategyRegistry.get(strategy_id) で戦略取得
│   2. パラメータ変更内容を記録（ConfigChange）
│   3. 新パラメータをバリデーション
│   4. 次回評価から新パラメータ適用
│
└── toggle_strategy(strategy_id: str, is_active: bool) -> None
    処理フロー:
    1. 戦略の有効/無効を切り替え
    2. システム全体の停止なしで動的に反映
```

### 4.3 バックテスト ユースケース

**要件トレーサビリティ**: 3

```
UseCase: RunBacktestUseCase
依存インターフェース:
├── MarketDataRepository           # 過去データ参照
├── IndicatorCalculator            # テクニカル指標算出
├── StrategyRegistry               # 戦略取得
└── BacktestResultRepository       # 結果永続化

メソッド:
├── run(config: BacktestConfig) -> BacktestResult
│   処理フロー:
│   1. MarketDataRepository から指定期間の OHLCV データ取得
│   2. シミュレーション環境を初期化（仮想残高、手数料率、スリッページ率）
│   3. 時系列順にデータを走査:
│      a. IndicatorCalculator で指標算出
│      b. strategy.evaluate() でシグナル生成
│      c. シグナルに基づく仮想注文を生成
│      d. 手数料・スリッページを適用した約定処理
│      e. ポジション・残高を更新
│      f. EquityPoint を記録
│   4. パフォーマンス指標を算出
│   5. BacktestResult を生成・保存
│
└── run_parameter_optimization(config: BacktestConfig) -> list[BacktestResult]
    処理フロー:
    1. config.parameter_sets の各パラメータ組み合わせに対して run() を実行
    2. 結果を比較可能な形式でソート
    3. 全結果を返却
```

### 4.4 注文管理 ユースケース

**要件トレーサビリティ**: 4

```
UseCase: ManageOrdersUseCase
依存インターフェース:
├── ExchangeGateway                # 取引所API（注文送信）
├── OrderRepository                # 注文永続化
├── RiskEvaluator                  # リスク評価（UseCase間依存ではなくインターフェース）
├── EventPublisher                 # イベント発行
└── NotificationService            # 通知インターフェース

メソッド:
├── place_order(signal: Signal) -> Order
│   処理フロー:
│   1. Signal から Order エンティティを構築
│   2. RiskEvaluator.evaluate(order) でリスクチェック
│   3. リスク違反時: 注文拒否、理由記録、通知
│   4. 承認時: ExchangeGateway.place_order(order) で注文送信
│   5. OrderRepository.save(order) で保存
│   6. EventPublisher.publish(OrderPlaced) でイベント発行
│   7. エラー時: ログ記録、リトライまたはアラート
│
├── sync_order_status(order_id: str) -> Order
│   処理フロー:
│   1. ExchangeGateway.get_order_status(order_id) でステータス照会
│   2. ステータス変更があれば OrderRepository.update() で更新
│   3. 約定時: EventPublisher.publish(OrderFilled) 発行
│   4. 更新された Order を返却
│
├── cancel_expired_orders() -> list[Order]
│   処理フロー:
│   1. OrderRepository.get_pending_orders() で未約定注文取得
│   2. 各注文の CancelCondition を評価
│   3. 条件充足の注文を ExchangeGateway.cancel_order() でキャンセル
│   4. ステータス更新・ログ記録
│
└── process_concurrent_signals(signals: list[Signal]) -> list[Order]
    処理フロー:
    1. シグナルを優先度でソート（信頼度・緊急度）
    2. 同時実行制限を確認
    3. 制限内で順次 place_order() を実行
    4. 処理結果一覧を返却
```

### 4.5 リスク管理 ユースケース

**要件トレーサビリティ**: 5

```
UseCase: EvaluateRiskUseCase
依存インターフェース:
├── RiskRuleRepository             # リスクルール参照
├── PositionRepository             # ポジション参照
├── OrderRepository                # 注文参照
├── PortfolioRepository            # ポートフォリオ参照
├── EventPublisher                 # イベント発行
└── NotificationService            # 通知

メソッド:
├── evaluate(proposed_order: Order) -> RiskEvaluationResult
│   処理フロー:
│   1. RiskRuleRepository.get_active_rules() でアクティブルール取得
│   2. RiskContext を構築（現在ポジション、日次PnL、総資産等）
│   3. 各ルールに対して rule.evaluate(context) を実行
│   4. 一つでも違反があれば is_approved = False
│   5. 違反ルール・拒否理由を記録
│   6. 結果を返却
│
├── monitor_stop_loss(positions: list[Position], prices: dict) -> list[Order]
│   処理フロー:
│   1. 各ポジションの含み損を計算
│   2. ストップロス価格到達を判定
│   3. 該当ポジションに対して決済注文を生成
│   4. EventPublisher.publish(StopLossTriggered) 発行
│
├── detect_anomaly(market_data: list[Tick]) -> Optional[AnomalyDetection]
│   処理フロー:
│   1. 直近ティックの価格変動率を算出
│   2. 閾値超過を判定（フラッシュクラッシュ検知）
│   3. 異常検知時: AnomalyDetection エンティティ生成
│   4. severity == CRITICAL の場合: 全自動取引一時停止
│   5. NotificationService.send_alert() でアラート発報
│
└── check_daily_loss_limit() -> bool
    処理フロー:
    1. 当日の累積損益を算出
    2. 日次最大損失額と比較
    3. 上限到達時: 新規取引停止フラグを設定、通知
    4. True（取引可能） / False（停止）を返却
```

### 4.6 ポートフォリオ管理 ユースケース

**要件トレーサビリティ**: 6

```
UseCase: ManagePortfolioUseCase
依存インターフェース:
├── ExchangeGateway                # 取引所残高取得
├── PortfolioRepository            # ポートフォリオ永続化
├── PositionRepository             # ポジション管理
├── MarketDataRepository           # 現在価格参照
└── EventPublisher                 # イベント発行

メソッド:
├── sync_balances() -> Portfolio
│   処理フロー:
│   1. 各取引所から ExchangeGateway.fetch_balances() で残高取得
│   2. PortfolioRepository にポジション・残高を更新
│   3. 基準通貨建て評価額を算出
│   4. 更新された Portfolio を返却
│
├── update_on_trade(trade: Trade) -> None
│   処理フロー:
│   1. Trade に基づきポジション更新
│   2. 残高を再計算
│   3. PnLRecord を記録
│
├── take_snapshot(period: SnapshotPeriod) -> PortfolioSnapshot
│   処理フロー:
│   1. 現在のポートフォリオ状態を取得
│   2. PortfolioSnapshot を生成・保存
│   3. 日次/週次/月次に応じた集計
│
└── calculate_performance() -> PerformanceMetrics
    処理フロー:
    1. PortfolioSnapshot 履歴からROI算出
    2. 年率換算リターン算出
    3. 最大ドローダウン算出
    4. 通貨ペア別損益内訳の集計

ValueObject: PerformanceMetrics
├── roi: Decimal
├── annualized_return: Decimal
├── max_drawdown: Decimal
├── pair_pnl_breakdown: dict[CurrencyPair, Decimal]
└── period: SnapshotPeriod
```

### 4.7 通知 ユースケース

**要件トレーサビリティ**: 7

```
UseCase: SendNotificationUseCase
依存インターフェース:
├── NotificationGateway            # 通知送信抽象
├── NotificationRepository         # 通知履歴永続化
└── ConfigRepository               # 通知設定参照

メソッド:
├── notify(event_type: NotificationEventType, message: str, details: dict) -> None
│   処理フロー:
│   1. ConfigRepository から通知設定取得
│   2. event_type に対応するチャネルを特定
│   3. 有効なチャネルごとに NotificationGateway.send() で送信
│   4. 送信結果を NotificationRepository に記録
│   5. 送信失敗時: ログ記録（リトライ付き）
│
└── notify_connection_lost(exchange_id: str) -> None
    処理フロー:
    1. 接続断検知（60秒以内に通知を送信）
    2. notify(CONNECTION_LOST, ...) を呼び出し
```

### 4.8 システム監視 ユースケース

**要件トレーサビリティ**: 8

```
UseCase: MonitorSystemUseCase
依存インターフェース:
├── HealthCheckRegistry            # ヘルスチェック対象管理
├── MetricsCollector               # メトリクス収集
├── NotificationService            # アラート通知
├── BackupService                  # バックアップ管理
└── EventPublisher                 # イベント発行

メソッド:
├── run_health_checks() -> dict[str, HealthStatus]
│   処理フロー:
│   1. 全コンポーネントのヘルスチェック実行
│   2. 異常検知時: ステータス記録、アラート発報
│   3. 各コンポーネントのステータスを返却
│
├── collect_metrics() -> SystemMetrics
│   処理フロー:
│   1. API応答時間を収集
│   2. 注文送信〜約定遅延を収集
│   3. データ取得頻度を収集
│   4. メトリクスを永続化
│
├── handle_manual_stop(cancel_pending: bool) -> None
│   処理フロー:
│   1. 新規注文を停止
│   2. cancel_pending == True の場合: 未約定注文をキャンセル
│   3. cancel_pending == False の場合: 未約定注文を維持
│   4. 停止状態をログ記録
│
└── execute_backup() -> BackupResult
    処理フロー:
    1. 設定データをバックアップ
    2. 取引履歴をバックアップ
    3. バックアップ結果を返却
```

### 4.9 設定管理 ユースケース

**要件トレーサビリティ**: 10

```
UseCase: ManageConfigUseCase
依存インターフェース:
├── ConfigRepository               # 設定永続化
├── EventPublisher                 # イベント発行
└── ConfigValidator                # 設定バリデーション

メソッド:
├── update_config(field_path: str, new_value: Any) -> TradingConfig
│   処理フロー:
│   1. ConfigValidator.validate(field_path, new_value) で検証
│   2. 変更前の値を取得
│   3. ConfigChange を記録
│   4. ConfigRepository.save() で保存
│   5. EventPublisher.publish(ConfigUpdated) でイベント発行
│
├── export_config() -> dict
│   処理フロー:
│   1. 現在の設定を取得
│   2. 機密情報（APIキー等）を除外
│   3. JSON/YAML 形式で出力
│
└── import_config(data: dict) -> TradingConfig
    処理フロー:
    1. データのバリデーション
    2. 既存設定との差分を算出
    3. 変更履歴を記録
    4. 設定を上書き保存
```

### 4.10 認証・セキュリティ ユースケース

**要件トレーサビリティ**: 9

```
UseCase: ManageSecurityUseCase
依存インターフェース:
├── EncryptionService              # 暗号化/復号
├── ExchangeConfigRepository       # 取引所設定永続化
├── AuthenticationService          # 認証
├── NotificationService            # 通知
└── AuditLogRepository             # 監査ログ

メソッド:
├── store_api_key(exchange_id: str, api_key: str, api_secret: str) -> None
│   処理フロー:
│   1. EncryptionService.encrypt() でAPIキー暗号化
│   2. ExchangeConfigRepository.save() で保存
│   3. 平文のAPIキーをメモリから消去
│   4. 権限チェック（出金権限がないことを検証）
│
├── rotate_api_key(exchange_id: str, new_key: str, new_secret: str) -> None
│   処理フロー:
│   1. 新しいキーを暗号化・保存
│   2. 旧キーを無効化
│   3. ローテーション日時を記録
│
├── authenticate(credentials: Credentials) -> AuthToken
│   処理フロー:
│   1. 資格情報を検証
│   2. 認証成功: トークン発行
│   3. 認証失敗: 失敗回数記録、閾値超過でアクセス遮断、アラート
│
└── audit_api_access(action: str, user: str, result: str) -> None
    処理フロー:
    1. 監査ログにアクセス記録を保存
    2. 不正利用パターン検知時: アラート発報
```

---

## 5. Interface Adapters層

### 5.1 Gateway インターフェース定義

```
Interface: ExchangeGateway
├── connect(exchange_id: str, config: ExchangeConfig) -> None
├── disconnect(exchange_id: str) -> None
├── subscribe_ticks(pairs: list[CurrencyPair], callback: Callable) -> None
├── fetch_orderbook(pair: CurrencyPair) -> OrderBook
├── fetch_ohlcv(pair: CurrencyPair, timeframe: Timeframe, limit: int) -> list[OHLCV]
├── place_order(order: Order) -> Order
├── cancel_order(exchange_order_id: str) -> bool
├── get_order_status(exchange_order_id: str) -> OrderStatus
├── fetch_balances() -> dict[str, Balance]
└── is_connected() -> bool

Interface: NotificationGateway
├── send(channel: NotificationChannel, message: str, details: dict) -> bool
└── validate_channel(channel: NotificationChannel) -> bool

Interface: EncryptionService
├── encrypt(plaintext: str) -> bytes
├── decrypt(ciphertext: bytes) -> str
└── rotate_key() -> None

Interface: AuthenticationService
├── authenticate(credentials: Credentials) -> AuthToken
├── validate_token(token: AuthToken) -> bool
└── revoke_token(token: AuthToken) -> None
```

### 5.2 Repository インターフェース定義

```
Interface: MarketDataRepository
├── save_tick(tick: Tick) -> None
├── save_ohlcv(ohlcv: OHLCV) -> None
├── save_orderbook(orderbook: OrderBook) -> None
├── get_ohlcv(pair: CurrencyPair, timeframe: Timeframe, start: datetime, end: datetime) -> list[OHLCV]
├── get_latest_tick(pair: CurrencyPair) -> Optional[Tick]
└── get_ticks(pair: CurrencyPair, start: datetime, end: datetime) -> list[Tick]

Interface: OrderRepository
├── save(order: Order) -> None
├── update(order: Order) -> None
├── get_by_id(order_id: str) -> Optional[Order]
├── get_pending_orders() -> list[Order]
└── get_orders_by_signal(signal_id: str) -> list[Order]

Interface: PositionRepository
├── save(position: Position) -> None
├── update(position: Position) -> None
├── get_open_positions() -> list[Position]
├── get_by_pair(pair: CurrencyPair) -> list[Position]
└── get_by_exchange(exchange_id: str) -> list[Position]

Interface: PortfolioRepository
├── save(portfolio: Portfolio) -> None
├── get_current() -> Portfolio
├── save_snapshot(snapshot: PortfolioSnapshot) -> None
├── get_snapshots(period: SnapshotPeriod, start: datetime, end: datetime) -> list[PortfolioSnapshot]
└── save_pnl_record(record: PnLRecord) -> None

Interface: RiskRuleRepository
├── get_active_rules() -> list[RiskRule]
├── save(rule: RiskRule) -> None
└── update(rule: RiskRule) -> None

Interface: ConfigRepository
├── get_trading_config() -> TradingConfig
├── save(config: TradingConfig) -> None
├── get_exchange_configs() -> list[ExchangeConfig]
└── save_exchange_config(config: ExchangeConfig) -> None

Interface: BacktestResultRepository
├── save(result: BacktestResult) -> None
├── get_by_id(result_id: str) -> Optional[BacktestResult]
└── get_by_strategy(strategy_id: str) -> list[BacktestResult]

Interface: NotificationRepository
├── save(notification: Notification) -> None
└── get_recent(limit: int) -> list[Notification]

Interface: AuditLogRepository
├── save(action: str, user: str, result: str, details: dict) -> None
└── get_logs(start: datetime, end: datetime) -> list[AuditLog]
```

### 5.3 イベントバス インターフェース

```
Interface: EventPublisher
├── publish(event: DomainEvent) -> None
└── subscribe(event_type: type[DomainEvent], handler: Callable) -> None

DomainEvent 一覧:
├── MarketDataUpdated(pair: CurrencyPair, timeframe: Timeframe, timestamp: datetime)
├── SignalGenerated(signal: Signal)
├── OrderPlaced(order: Order)
├── OrderFilled(order: Order, trade: Trade)
├── OrderCancelled(order: Order, reason: str)
├── OrderFailed(order: Order, error: str)
├── StopLossTriggered(position: Position, order: Order)
├── DailyLossLimitReached(daily_pnl: Decimal, limit: Decimal)
├── AnomalyDetected(anomaly: AnomalyDetection)
├── TradingHalted(reason: str)
├── ConfigUpdated(field_path: str, old_value: str, new_value: str)
├── ConnectionLost(exchange_id: str, timestamp: datetime)
└── HealthCheckFailed(component: str, details: str)
```

### 5.4 REST API コントローラー

```
Controller: TradingAPIController (FastAPI Router)

エンドポイント一覧:

# マーケットデータ
GET  /api/v1/market/ticks/{pair}           -> TickResponse
GET  /api/v1/market/ohlcv/{pair}           -> list[OHLCVResponse]
GET  /api/v1/market/orderbook/{pair}       -> OrderBookResponse

# 戦略管理
GET  /api/v1/strategies                    -> list[StrategyResponse]
POST /api/v1/strategies                    -> StrategyResponse
PUT  /api/v1/strategies/{id}/parameters    -> StrategyResponse
PUT  /api/v1/strategies/{id}/toggle        -> StrategyResponse

# バックテスト
POST /api/v1/backtest                      -> BacktestResultResponse
GET  /api/v1/backtest/{id}                 -> BacktestResultResponse
GET  /api/v1/backtest/compare              -> list[BacktestResultResponse]

# 注文管理
GET  /api/v1/orders                        -> list[OrderResponse]
GET  /api/v1/orders/{id}                   -> OrderResponse
POST /api/v1/orders/{id}/cancel            -> OrderResponse

# ポートフォリオ
GET  /api/v1/portfolio                     -> PortfolioResponse
GET  /api/v1/portfolio/performance         -> PerformanceResponse
GET  /api/v1/portfolio/pnl                 -> list[PnLResponse]

# リスク管理
GET  /api/v1/risk/rules                    -> list[RiskRuleResponse]
PUT  /api/v1/risk/rules/{id}               -> RiskRuleResponse
GET  /api/v1/risk/status                   -> RiskStatusResponse

# 設定
GET  /api/v1/config                        -> ConfigResponse
PUT  /api/v1/config                        -> ConfigResponse
POST /api/v1/config/export                 -> FileResponse
POST /api/v1/config/import                 -> ConfigResponse

# システム
GET  /api/v1/system/health                 -> HealthResponse
GET  /api/v1/system/metrics                -> MetricsResponse
POST /api/v1/system/stop                   -> SystemStatusResponse
POST /api/v1/system/start                  -> SystemStatusResponse

# 認証
POST /api/v1/auth/login                    -> AuthTokenResponse
POST /api/v1/auth/logout                   -> None
POST /api/v1/auth/rotate-key/{exchange_id} -> None

認証: 全エンドポイントにJWTベース認証を適用（/auth/login を除く）
通信: HTTPS/TLS 必須
```

---

## 6. Frameworks & Drivers層

### 6.1 取引所アダプター（CCXT 実装）

```
Class: CcxtExchangeGateway implements ExchangeGateway
依存:
├── ccxt.pro (WebSocket対応版)
├── aiohttp (非同期HTTP)
└── asyncio

構成:
├── _exchanges: dict[str, ccxt.Exchange]  # 取引所インスタンスプール
├── _ws_connections: dict[str, WebSocketConnection]
├── _rate_limiters: dict[str, AsyncRateLimiter]
└── _reconnect_policy: ReconnectPolicy

実装詳細:
├── connect(): ccxt インスタンス生成、認証情報復号・設定
├── subscribe_ticks(): ccxt.pro の watchTicker/watchTrades を利用
├── place_order(): ccxt.create_order() を呼び出し
├── fetch_balances(): ccxt.fetch_balance() を呼び出し
├── レートリミット: ccxt 内蔵 + 独自 AsyncRateLimiter で二重制御
└── エラーハンドリング: ccxt 例外を独自ドメイン例外にマッピング

例外マッピング:
├── ccxt.NetworkError       -> ExchangeConnectionError
├── ccxt.ExchangeNotAvailable -> ExchangeUnavailableError
├── ccxt.RateLimitExceeded  -> RateLimitError
├── ccxt.InsufficientFunds  -> InsufficientFundsError
├── ccxt.InvalidOrder       -> InvalidOrderError
└── ccxt.AuthenticationError -> ExchangeAuthError
```

### 6.2 データベースアダプター

```
Class: PostgresMarketDataRepository implements MarketDataRepository
依存:
├── asyncpg (非同期PostgreSQLドライバ)
├── TimescaleDB (時系列拡張)
└── SQLAlchemy Core (クエリビルダーとして使用、ORMは使用しない)

テーブル設計:
├── ticks: hypertable (TimescaleDB)
│   ├── timestamp TIMESTAMPTZ NOT NULL
│   ├── exchange_id VARCHAR(32) NOT NULL
│   ├── base_currency VARCHAR(16) NOT NULL
│   ├── quote_currency VARCHAR(16) NOT NULL
│   ├── price NUMERIC(20,8) NOT NULL
│   ├── volume NUMERIC(20,8)
│   ├── bid NUMERIC(20,8)
│   └── ask NUMERIC(20,8)
│   INDEX: (exchange_id, base_currency, quote_currency, timestamp DESC)
│
├── ohlcv: hypertable (TimescaleDB)
│   ├── timestamp TIMESTAMPTZ NOT NULL
│   ├── exchange_id VARCHAR(32) NOT NULL
│   ├── base_currency VARCHAR(16) NOT NULL
│   ├── quote_currency VARCHAR(16) NOT NULL
│   ├── timeframe VARCHAR(4) NOT NULL
│   ├── open NUMERIC(20,8) NOT NULL
│   ├── high NUMERIC(20,8) NOT NULL
│   ├── low NUMERIC(20,8) NOT NULL
│   ├── close NUMERIC(20,8) NOT NULL
│   ├── volume NUMERIC(20,8) NOT NULL
│   └── is_closed BOOLEAN DEFAULT FALSE
│   INDEX: (exchange_id, base_currency, quote_currency, timeframe, timestamp DESC)
│   UNIQUE: (exchange_id, base_currency, quote_currency, timeframe, timestamp)
│
├── orders:
│   ├── order_id UUID PRIMARY KEY
│   ├── exchange_order_id VARCHAR(128)
│   ├── exchange_id VARCHAR(32) NOT NULL
│   ├── base_currency VARCHAR(16) NOT NULL
│   ├── quote_currency VARCHAR(16) NOT NULL
│   ├── order_type VARCHAR(16) NOT NULL
│   ├── side VARCHAR(4) NOT NULL
│   ├── quantity NUMERIC(20,8) NOT NULL
│   ├── price NUMERIC(20,8)
│   ├── stop_price NUMERIC(20,8)
│   ├── status VARCHAR(16) NOT NULL
│   ├── filled_quantity NUMERIC(20,8) DEFAULT 0
│   ├── average_fill_price NUMERIC(20,8)
│   ├── signal_id UUID
│   ├── error_message TEXT
│   ├── created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
│   └── updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
│   INDEX: (status), (signal_id), (exchange_id, created_at DESC)
│
├── trades:
│   ├── trade_id UUID PRIMARY KEY
│   ├── order_id UUID REFERENCES orders(order_id)
│   ├── exchange_id VARCHAR(32) NOT NULL
│   ├── base_currency VARCHAR(16) NOT NULL
│   ├── quote_currency VARCHAR(16) NOT NULL
│   ├── side VARCHAR(4) NOT NULL
│   ├── quantity NUMERIC(20,8) NOT NULL
│   ├── price NUMERIC(20,8) NOT NULL
│   ├── fee NUMERIC(20,8)
│   ├── fee_currency VARCHAR(16)
│   └── executed_at TIMESTAMPTZ NOT NULL
│   INDEX: (order_id), (executed_at DESC)
│
├── positions:
│   ├── position_id UUID PRIMARY KEY
│   ├── exchange_id VARCHAR(32) NOT NULL
│   ├── base_currency VARCHAR(16) NOT NULL
│   ├── quote_currency VARCHAR(16) NOT NULL
│   ├── side VARCHAR(8) NOT NULL
│   ├── quantity NUMERIC(20,8) NOT NULL
│   ├── entry_price NUMERIC(20,8) NOT NULL
│   ├── stop_loss_price NUMERIC(20,8)
│   ├── opened_at TIMESTAMPTZ NOT NULL
│   └── closed_at TIMESTAMPTZ
│   INDEX: (exchange_id, side), (closed_at)
│
├── portfolio_snapshots:
│   ├── snapshot_id UUID PRIMARY KEY
│   ├── total_equity NUMERIC(20,8) NOT NULL
│   ├── positions_summary JSONB
│   ├── period VARCHAR(16) NOT NULL
│   └── timestamp TIMESTAMPTZ NOT NULL
│   INDEX: (period, timestamp DESC)
│
├── config_changes:
│   ├── change_id UUID PRIMARY KEY
│   ├── field_path VARCHAR(256) NOT NULL
│   ├── old_value TEXT
│   ├── new_value TEXT
│   ├── changed_by VARCHAR(64)
│   └── changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
│   INDEX: (changed_at DESC)
│
├── notifications:
│   ├── notification_id UUID PRIMARY KEY
│   ├── event_type VARCHAR(32) NOT NULL
│   ├── message TEXT NOT NULL
│   ├── details JSONB
│   ├── severity VARCHAR(16)
│   ├── channels_sent JSONB
│   ├── is_sent BOOLEAN DEFAULT FALSE
│   └── sent_at TIMESTAMPTZ
│   INDEX: (event_type, sent_at DESC)
│
└── audit_logs:
    ├── log_id UUID PRIMARY KEY
    ├── action VARCHAR(64) NOT NULL
    ├── user_id VARCHAR(64)
    ├── result VARCHAR(16) NOT NULL
    ├── details JSONB
    └── created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    INDEX: (created_at DESC), (user_id, created_at DESC)

データ保持ポリシー (TimescaleDB):
├── ticks: 30日保持 → 自動圧縮 → 90日でアーカイブ
├── ohlcv (1m, 5m): 90日保持 → 圧縮
├── ohlcv (15m+): 無期限保持
└── audit_logs: 365日保持 → アーカイブ
```

### 6.3 Redis アダプター

```
Class: RedisEventPublisher implements EventPublisher
依存:
├── redis.asyncio (非同期Redisクライアント)
└── msgpack (メッセージシリアライズ)

用途:
├── Pub/Sub: ドメインイベントの非同期配信
│   チャネル例:
│   ├── events:market_data_updated
│   ├── events:signal_generated
│   ├── events:order_placed
│   ├── events:order_filled
│   └── events:anomaly_detected
│
├── キャッシュ:
│   ├── 最新ティックデータ (TTL: 60秒)
│   ├── 板情報スナップショット (TTL: 30秒)
│   └── セッション情報 (TTL: 設定値)
│
└── レートリミットカウンター:
    ├── rate_limit:{exchange_id}:second (TTL: 1秒)
    └── rate_limit:{exchange_id}:minute (TTL: 60秒)
```

### 6.4 通知アダプター

```
Class: SlackNotificationGateway implements NotificationGateway
依存: aiohttp (Webhook呼び出し)
実装: Slack Incoming Webhook API を使用

Class: LineNotificationGateway implements NotificationGateway
依存: aiohttp (Webhook呼び出し)
実装: LINE Notify API を使用

Class: EmailNotificationGateway implements NotificationGateway
依存: aiosmtplib (非同期SMTP)
実装: SMTP経由でメール送信

Class: CompositeNotificationGateway implements NotificationGateway
役割: 複数チャネルへの通知をファサードで統合
├── _gateways: dict[ChannelType, NotificationGateway]
└── send(): チャネルタイプに応じた適切なGatewayに委譲
```

### 6.5 暗号化アダプター

```
Class: FernetEncryptionService implements EncryptionService
依存: cryptography.fernet.Fernet
実装:
├── 暗号化キーは環境変数から取得（ENCRYPTION_KEY）
├── Fernet対称暗号化方式を使用
├── キーローテーション: MultiFernet で旧キーでの復号も可能
└── APIキーの暗号化/復号を提供
```

### 6.6 認証アダプター

```
Class: JWTAuthenticationService implements AuthenticationService
依存: PyJWT
実装:
├── JWTトークン発行・検証
├── アクセストークン有効期限: 1時間
├── リフレッシュトークン有効期限: 7日
├── 認証失敗回数カウント: Redis で管理
└── 閾値超過時: アカウントロック + アラート
```

---

## 7. テクニカル指標サブシステム

**要件トレーサビリティ**: 2

```
Interface: IndicatorCalculator
├── calculate(indicator_type: IndicatorType, data: list[OHLCV], params: dict) -> IndicatorResult
└── calculate_batch(indicators: list[IndicatorRequest], data: list[OHLCV]) -> list[IndicatorResult]

Class: PandasTaIndicatorCalculator implements IndicatorCalculator
依存: pandas-ta
対応指標:
├── SMA (単純移動平均線) - params: {period: int}
├── EMA (指数移動平均線) - params: {period: int}
├── RSI (相対力指数) - params: {period: int}  # デフォルト14
├── MACD (移動平均収束拡散法) - params: {fast: int, slow: int, signal: int}
├── BB (ボリンジャーバンド) - params: {period: int, std_dev: float}
├── ATR (平均真幅) - params: {period: int}
├── STOCH (ストキャスティクス) - params: {k_period: int, d_period: int}
└── VWAP (出来高加重平均価格) - params: {}

実装:
├── OHLCV リストを pandas DataFrame に変換
├── pandas-ta の対応関数を呼び出し
├── 結果を IndicatorResult エンティティにマッピング
└── キャッシュ: 同一データ・パラメータの再計算を回避
```

---

## 8. 取引戦略プラグインアーキテクチャ

**要件トレーサビリティ**: 2

```
Abstract: BaseStrategy
├── strategy_id: str
├── name: str
├── required_indicators: list[IndicatorRequest]
├── abstract evaluate(snapshot: MarketDataSnapshot) -> Optional[Signal]
├── abstract validate_parameters() -> ValidationResult
└── get_required_timeframes() -> list[Timeframe]

Interface: StrategyRegistry
├── register(strategy: BaseStrategy) -> None
├── unregister(strategy_id: str) -> None
├── get(strategy_id: str) -> Optional[BaseStrategy]
├── get_active_strategies() -> list[BaseStrategy]
└── update_parameters(strategy_id: str, params: dict) -> None

ValueObject: MarketDataSnapshot
├── ohlcv: dict[Timeframe, list[OHLCV]]
├── latest_tick: Tick
├── orderbook: Optional[OrderBook]
├── indicators: dict[IndicatorType, IndicatorResult]
└── timestamp: datetime

戦略追加手順:
1. BaseStrategy を継承したクラスを作成
2. evaluate() メソッドにシグナル生成ロジックを実装
3. StrategyRegistry.register() で動的に登録
4. システム停止不要で即時有効化可能

組み込み戦略例:
├── SMA クロスオーバー戦略
├── RSI 逆張り戦略
├── MACD ダイバージェンス戦略
└── ボリンジャーバンド ブレイクアウト戦略
```

---

## 9. 非同期処理・並行性設計

### 9.1 イベント駆動アーキテクチャ

```
┌────────────────────────────────────────────────────────────────┐
│                    メインイベントループ (asyncio)                │
│                                                                │
│  ┌──────────────┐   ┌──────────────┐   ┌──────────────┐      │
│  │ WebSocket    │   │ Strategy     │   │ Order        │      │
│  │ Listener     │   │ Evaluator    │   │ Monitor      │      │
│  │ (per exchange)│   │ (per event)  │   │ (polling)    │      │
│  └──────┬───────┘   └──────┬───────┘   └──────┬───────┘      │
│         │                  │                   │              │
│         └──────────────────┼───────────────────┘              │
│                            │                                  │
│                   ┌────────▼────────┐                         │
│                   │  Redis Pub/Sub  │                         │
│                   │  Event Bus      │                         │
│                   └────────┬────────┘                         │
│                            │                                  │
│         ┌──────────────────┼──────────────────┐              │
│         │                  │                   │              │
│  ┌──────▼───────┐  ┌──────▼───────┐  ┌───────▼──────┐      │
│  │ Risk         │  │ Portfolio    │  │ Notification │      │
│  │ Monitor      │  │ Updater     │  │ Dispatcher   │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### 9.2 並行処理方針

```
方針:
├── 非同期I/O: asyncio を全面採用（WebSocket接続、API呼び出し、DB操作）
├── 並行データ取得: asyncio.gather() で複数取引所からの同時データ収集
├── イベント処理: Redis Pub/Sub + asyncio Task でイベント駆動処理
├── CPU負荷タスク: テクニカル指標算出はスレッドプールで実行（asyncio.to_thread）
├── バックテスト: 独立プロセスで実行（multiprocessing）、メインループに影響なし
└── グレースフルシャットダウン: SIGTERM/SIGINT でタスクの安全な終了を保証

タスク管理:
├── asyncio.TaskGroup (Python 3.11+) を使用
├── 各タスクに適切なエラーハンドリング
├── タスク失敗時: ログ記録 → リトライ → アラート → フォールバック
└── ヘルスチェック: 各タスクの生存確認を定期実行
```

---

## 10. セキュリティ設計

**要件トレーサビリティ**: 9

### 10.1 セキュリティアーキテクチャ

```
┌─────────────────────────────────────────────────┐
│                  セキュリティ層                    │
│                                                   │
│  ┌─────────────┐  ┌─────────────┐               │
│  │ JWT認証      │  │ TLS/HTTPS   │               │
│  │ ミドルウェア  │  │ 強制         │               │
│  └──────┬──────┘  └──────┬──────┘               │
│         │                │                       │
│  ┌──────▼────────────────▼──────┐               │
│  │     API コントローラー         │               │
│  └──────────────┬───────────────┘               │
│                 │                                 │
│  ┌──────────────▼───────────────┐               │
│  │  APIキー暗号化 (Fernet)       │               │
│  │  ├── 保存時: encrypt()        │               │
│  │  ├── 使用時: decrypt()        │               │
│  │  └── ローテーション: MultiFernet│               │
│  └──────────────────────────────┘               │
│                                                   │
│  ┌──────────────────────────────┐               │
│  │  監査ログ                      │               │
│  │  ├── 全APIアクセス記録          │               │
│  │  ├── 認証失敗記録              │               │
│  │  └── 不正利用検知              │               │
│  └──────────────────────────────┘               │
└─────────────────────────────────────────────────┘

セキュリティ要件:
├── APIキー保存: Fernet対称暗号化（環境変数からマスターキー取得）
├── API通信: TLS 1.2+ 必須
├── 認証: JWT (RS256)、アクセストークン + リフレッシュトークン
├── APIキー権限: 取引・参照のみ、出金権限は禁止（起動時検証）
├── 認証失敗: 5回連続で一時ロック（30分）
├── IP制限: 取引所APIキーにIPホワイトリスト設定推奨
└── キーローテーション: 設定された間隔で通知、MultiFernet で移行期間確保
```

---

## 11. ディレクトリ構成

```
crypto-auto-trading/
├── src/
│   ├── domain/                        # Entities層
│   │   ├── entities/
│   │   │   ├── __init__.py
│   │   │   ├── market_data.py         # CurrencyPair, Tick, OHLCV, OrderBook
│   │   │   ├── strategy.py            # TradingStrategy, Signal, IndicatorResult
│   │   │   ├── order.py               # Order, Trade, CancelCondition
│   │   │   ├── risk.py                # RiskRule, RiskContext, AnomalyDetection
│   │   │   ├── portfolio.py           # Position, Portfolio, Balance, PnLRecord
│   │   │   ├── backtest.py            # BacktestConfig, BacktestResult
│   │   │   ├── notification.py        # Notification, NotificationConfig
│   │   │   └── config.py              # ExchangeConfig, TradingConfig
│   │   ├── value_objects/
│   │   │   ├── __init__.py
│   │   │   ├── timeframe.py           # Timeframe enum
│   │   │   ├── order_types.py         # OrderType, OrderSide, OrderStatus enums
│   │   │   └── risk_types.py          # RiskRuleType, RiskScope, Severity enums
│   │   ├── events/
│   │   │   ├── __init__.py
│   │   │   └── domain_events.py       # 全ドメインイベント定義
│   │   └── exceptions/
│   │       ├── __init__.py
│   │       └── domain_exceptions.py   # ドメイン固有例外
│   │
│   ├── use_cases/                     # Use Cases層
│   │   ├── __init__.py
│   │   ├── collect_market_data.py     # CollectMarketDataUseCase
│   │   ├── execute_strategy.py        # ExecuteStrategyUseCase
│   │   ├── run_backtest.py            # RunBacktestUseCase
│   │   ├── manage_orders.py           # ManageOrdersUseCase
│   │   ├── evaluate_risk.py           # EvaluateRiskUseCase
│   │   ├── manage_portfolio.py        # ManagePortfolioUseCase
│   │   ├── send_notification.py       # SendNotificationUseCase
│   │   ├── monitor_system.py          # MonitorSystemUseCase
│   │   ├── manage_config.py           # ManageConfigUseCase
│   │   ├── manage_security.py         # ManageSecurityUseCase
│   │   └── interfaces/               # Use Cases層が定義するインターフェース
│   │       ├── __init__.py
│   │       ├── exchange_gateway.py    # ExchangeGateway
│   │       ├── repositories.py        # 全Repositoryインターフェース
│   │       ├── notification_gateway.py # NotificationGateway
│   │       ├── encryption_service.py  # EncryptionService
│   │       ├── authentication_service.py # AuthenticationService
│   │       ├── event_publisher.py     # EventPublisher
│   │       ├── indicator_calculator.py # IndicatorCalculator
│   │       └── strategy_registry.py   # StrategyRegistry
│   │
│   ├── adapters/                      # Interface Adapters層
│   │   ├── __init__.py
│   │   ├── controllers/
│   │   │   ├── __init__.py
│   │   │   ├── api_router.py          # FastAPI ルーター統合
│   │   │   ├── market_controller.py   # マーケットデータ API
│   │   │   ├── strategy_controller.py # 戦略管理 API
│   │   │   ├── backtest_controller.py # バックテスト API
│   │   │   ├── order_controller.py    # 注文管理 API
│   │   │   ├── portfolio_controller.py # ポートフォリオ API
│   │   │   ├── risk_controller.py     # リスク管理 API
│   │   │   ├── config_controller.py   # 設定管理 API
│   │   │   ├── system_controller.py   # システム監視 API
│   │   │   └── auth_controller.py     # 認証 API
│   │   ├── presenters/
│   │   │   ├── __init__.py
│   │   │   └── response_models.py     # Pydantic レスポンスモデル
│   │   └── gateways/
│   │       ├── __init__.py
│   │       ├── ccxt_exchange_gateway.py     # CCXT取引所アダプター
│   │       ├── slack_notification.py        # Slack通知アダプター
│   │       ├── line_notification.py         # LINE通知アダプター
│   │       ├── email_notification.py        # メール通知アダプター
│   │       └── composite_notification.py    # 複合通知アダプター
│   │
│   ├── frameworks/                    # Frameworks & Drivers層
│   │   ├── __init__.py
│   │   ├── database/
│   │   │   ├── __init__.py
│   │   │   ├── connection.py          # DB接続管理
│   │   │   ├── migrations/            # マイグレーションファイル
│   │   │   └── repositories/
│   │   │       ├── __init__.py
│   │   │       ├── pg_market_data_repo.py
│   │   │       ├── pg_order_repo.py
│   │   │       ├── pg_position_repo.py
│   │   │       ├── pg_portfolio_repo.py
│   │   │       ├── pg_config_repo.py
│   │   │       ├── pg_notification_repo.py
│   │   │       ├── pg_backtest_repo.py
│   │   │       └── pg_audit_log_repo.py
│   │   ├── redis/
│   │   │   ├── __init__.py
│   │   │   ├── connection.py          # Redis接続管理
│   │   │   ├── event_publisher.py     # Redis Pub/Sub イベント発行
│   │   │   ├── cache.py               # キャッシュ管理
│   │   │   └── rate_limiter.py        # レートリミッター
│   │   ├── security/
│   │   │   ├── __init__.py
│   │   │   ├── fernet_encryption.py   # Fernet暗号化
│   │   │   ├── jwt_auth.py            # JWT認証
│   │   │   └── middleware.py          # 認証ミドルウェア
│   │   ├── indicators/
│   │   │   ├── __init__.py
│   │   │   └── pandas_ta_calculator.py # pandas-ta テクニカル指標
│   │   ├── strategies/
│   │   │   ├── __init__.py
│   │   │   ├── registry.py            # InMemoryStrategyRegistry
│   │   │   ├── sma_crossover.py       # SMAクロスオーバー戦略
│   │   │   ├── rsi_reversal.py        # RSI逆張り戦略
│   │   │   ├── macd_divergence.py     # MACDダイバージェンス戦略
│   │   │   └── bollinger_breakout.py  # BBブレイクアウト戦略
│   │   ├── logging/
│   │   │   ├── __init__.py
│   │   │   └── structured_logger.py   # structlog 設定
│   │   └── backup/
│   │       ├── __init__.py
│   │       └── backup_service.py      # バックアップ実装
│   │
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py               # Pydantic Settings（環境変数バインド）
│   │   └── di_container.py           # 依存性注入コンテナ
│   │
│   └── main.py                       # アプリケーションエントリポイント
│
├── tests/
│   ├── unit/
│   │   ├── domain/                    # Entities 単体テスト
│   │   ├── use_cases/                 # Use Cases 単体テスト（モック使用）
│   │   └── adapters/                  # Adapter 単体テスト
│   ├── integration/
│   │   ├── repositories/             # DB統合テスト
│   │   ├── gateways/                 # 外部API統合テスト
│   │   └── redis/                    # Redis統合テスト
│   └── e2e/                          # エンドツーエンドテスト
│
├── alembic/                          # DBマイグレーション
├── docker/
│   ├── Dockerfile
│   ├── Dockerfile.frontend           # Next.js フロントエンド用
│   └── docker-compose.yml            # PostgreSQL, TimescaleDB, Redis, Frontend
├── pyproject.toml                    # プロジェクト設定・依存関係
├── .env.example                      # 環境変数テンプレート
├── .gitignore
│
└── frontend/                         # Next.js Web管理ダッシュボード
    ├── package.json
    ├── tsconfig.json
    ├── next.config.ts
    ├── tailwind.config.ts
    ├── src/
    │   ├── app/
    │   │   ├── layout.tsx            # ルートレイアウト（サイドバー・ヘッダー）
    │   │   ├── page.tsx              # ダッシュボード（概要）
    │   │   ├── login/
    │   │   │   └── page.tsx          # ログインページ
    │   │   ├── portfolio/
    │   │   │   └── page.tsx          # ポートフォリオ管理
    │   │   ├── strategies/
    │   │   │   ├── page.tsx          # 戦略一覧
    │   │   │   └── [id]/
    │   │   │       └── page.tsx      # 戦略詳細・パラメータ編集
    │   │   ├── orders/
    │   │   │   └── page.tsx          # 注文履歴
    │   │   ├── backtest/
    │   │   │   └── page.tsx          # バックテスト実行・結果表示
    │   │   ├── market/
    │   │   │   └── page.tsx          # マーケットデータ・チャート
    │   │   ├── risk/
    │   │   │   └── page.tsx          # リスク管理設定
    │   │   ├── settings/
    │   │   │   └── page.tsx          # システム設定
    │   │   └── system/
    │   │       └── page.tsx          # システム監視・ヘルスチェック
    │   ├── components/
    │   │   ├── ui/                   # shadcn/ui コンポーネント
    │   │   ├── charts/               # TradingView チャートコンポーネント
    │   │   │   ├── price-chart.tsx
    │   │   │   └── pnl-chart.tsx
    │   │   ├── dashboard/            # ダッシュボード固有コンポーネント
    │   │   └── layout/               # レイアウトコンポーネント
    │   │       ├── sidebar.tsx
    │   │       └── header.tsx
    │   ├── lib/
    │   │   ├── api-client.ts         # FastAPI バックエンドAPIクライアント
    │   │   ├── auth.ts               # 認証ユーティリティ（JWT）
    │   │   └── websocket.ts          # WebSocket接続管理
    │   ├── hooks/
    │   │   ├── use-portfolio.ts
    │   │   ├── use-orders.ts
    │   │   ├── use-market-data.ts
    │   │   └── use-strategies.ts
    │   └── types/
    │       └── api.ts                # バックエンドAPI型定義
    └── __tests__/                    # フロントエンドテスト
```

---

## 12. 依存性注入設計

```
Class: DIContainer
役割: 全レイヤーの依存関係を解決し、Use Cases にインジェクション

構成:
├── Settings: Pydantic Settings から環境変数をロード
│
├── Frameworks層のインスタンス生成:
│   ├── db_pool = asyncpg.create_pool(settings.database_url)
│   ├── redis_client = redis.asyncio.Redis(settings.redis_url)
│   ├── encryption = FernetEncryptionService(settings.encryption_key)
│   └── jwt_auth = JWTAuthenticationService(settings.jwt_secret)
│
├── Repository 実装の生成:
│   ├── market_data_repo = PostgresMarketDataRepository(db_pool)
│   ├── order_repo = PostgresOrderRepository(db_pool)
│   ├── position_repo = PostgresPositionRepository(db_pool)
│   ├── portfolio_repo = PostgresPortfolioRepository(db_pool)
│   ├── config_repo = PostgresConfigRepository(db_pool)
│   └── ...
│
├── Gateway 実装の生成:
│   ├── exchange_gateway = CcxtExchangeGateway(encryption)
│   ├── notification_gateway = CompositeNotificationGateway(
│   │       slack=SlackNotificationGateway(settings.slack_webhook_url),
│   │       line=LineNotificationGateway(settings.line_token),
│   │       email=EmailNotificationGateway(settings.smtp_config)
│   │   )
│   └── ...
│
├── Event Publisher の生成:
│   └── event_publisher = RedisEventPublisher(redis_client)
│
└── Use Cases の生成（インターフェース経由で依存注入）:
    ├── collect_market_data = CollectMarketDataUseCase(
    │       exchange_gateway, market_data_repo, event_publisher, rate_limiter)
    ├── execute_strategy = ExecuteStrategyUseCase(
    │       strategy_registry, market_data_repo, indicator_calculator, event_publisher)
    ├── manage_orders = ManageOrdersUseCase(
    │       exchange_gateway, order_repo, risk_evaluator, event_publisher, notification)
    └── ...
```

---

## 13. エラーハンドリング戦略

```
例外階層:

DomainException (基底)
├── MarketDataException
│   ├── ExchangeConnectionError      # 取引所接続失敗
│   ├── ExchangeUnavailableError     # 取引所利用不可
│   ├── RateLimitError               # レートリミット超過
│   └── DataValidationError          # データ不正
│
├── TradingException
│   ├── InsufficientFundsError       # 残高不足
│   ├── InvalidOrderError            # 無効な注文
│   ├── OrderExecutionError          # 注文実行失敗
│   └── StrategyEvaluationError      # 戦略評価エラー
│
├── RiskException
│   ├── RiskRuleViolationError       # リスクルール違反
│   ├── DailyLossLimitError          # 日次損失上限
│   └── AnomalyDetectedError        # 異常検知
│
├── SecurityException
│   ├── ExchangeAuthError            # 取引所認証失敗
│   ├── AuthenticationFailedError    # システム認証失敗
│   └── EncryptionError              # 暗号化/復号エラー
│
└── ConfigException
    ├── InvalidConfigError           # 設定値不正
    └── ConfigNotFoundError          # 設定未検出

エラーハンドリング方針:
├── Entities層: ドメイン例外を定義するのみ（副作用なし）
├── Use Cases層: 例外をキャッチし、ログ記録・通知・リトライ判断
├── Interface Adapters層: 外部例外をドメイン例外にマッピング
├── Frameworks層: フレームワーク固有の例外をキャッチし、Adapter層例外に変換
└── REST API: 例外を適切なHTTPステータスコード・レスポンスに変換
```

---

## 14. テスト戦略

```
テストピラミッド:

        ┌──────────┐
        │   E2E    │  少数: システム全体の主要シナリオ
        │  テスト   │
        ├──────────┤
        │  統合    │  中量: DB, Redis, 外部API との統合
        │  テスト   │
        ├──────────┤
        │  単体    │  多数: Entities, Use Cases の全ロジック
        │  テスト   │
        └──────────┘

単体テスト:
├── Entities層:
│   ├── エンティティのビジネスロジック（PnL計算、バリデーション等）
│   ├── Value Object の等値性・不変性
│   └── ドメインイベントの生成
│
├── Use Cases層:
│   ├── 全ユースケースの正常系・異常系
│   ├── モック: Repository, Gateway, EventPublisher をモック
│   ├── リスク評価ロジックの網羅テスト
│   └── 並行シグナル処理の優先度テスト
│
└── Interface Adapters層:
    ├── コントローラーのリクエスト/レスポンス変換
    └── 例外マッピングの正確性

統合テスト:
├── PostgreSQL/TimescaleDB: testcontainers を使用
├── Redis: testcontainers を使用
├── CCXT: テスト用取引所（sandbox mode）
└── 通知: モックWebhookサーバー

E2Eテスト:
├── マーケットデータ取得 → 戦略評価 → 注文発行の一連フロー
├── リスクルール違反時の注文拒否フロー
└── 異常検知 → 取引停止 → アラートの一連フロー

テスト全てに対する注意事項:
├── メモリ使用量には注意
└── 1回のテスト実行でメモリ使用量が1GBを超える場合、なるべく分割実行を行う
```

---

## 15. 要件トレーサビリティマトリクス

| 要件ID | 要件名 | 関連コンポーネント | 関連Use Case |
|--------|--------|-------------------|-------------|
| 1 | マーケットデータ収集 | CurrencyPair, Tick, OHLCV, OrderBook, ExchangeGateway, MarketDataRepository | CollectMarketDataUseCase |
| 2 | 取引戦略エンジン | TradingStrategy, Signal, IndicatorResult, StrategyRegistry, IndicatorCalculator | ExecuteStrategyUseCase |
| 3 | バックテスト | BacktestConfig, BacktestResult, BacktestTrade | RunBacktestUseCase |
| 4 | 注文管理 | Order, Trade, CancelCondition, OrderRepository | ManageOrdersUseCase |
| 5 | リスク管理 | RiskRule, RiskContext, AnomalyDetection, RiskRuleRepository | EvaluateRiskUseCase |
| 6 | ポートフォリオ管理 | Position, Portfolio, Balance, PnLRecord, PortfolioSnapshot | ManagePortfolioUseCase |
| 7 | 通知・アラート | Notification, NotificationConfig, NotificationGateway | SendNotificationUseCase |
| 8 | システム監視・運用 | HealthCheckRegistry, MetricsCollector, BackupService | MonitorSystemUseCase |
| 9 | 認証・セキュリティ | ExchangeConfig, EncryptionService, AuthenticationService | ManageSecurityUseCase |
| 10 | 設定管理 | TradingConfig, ConfigChange, ConfigRepository | ManageConfigUseCase |
| 11 | Web管理ダッシュボード | Next.js App Router, shadcn/ui, TradingView Charts, TanStack Query, WebSocket | 全Use Caseを REST API 経由で利用 |

---

## 16. 非機能要件への対応

| 非機能要件 | 設計上の対応 |
|-----------|------------|
| リアルタイム性 | WebSocket接続 + asyncio イベントループ、Redis Pub/Sub |
| 高可用性 | ヘルスチェック、自動リトライ、グレースフルシャットダウン |
| データ整合性 | PostgreSQLトランザクション、楽観的ロック |
| スケーラビリティ | TimescaleDB時系列パーティション、Redis キャッシュ |
| セキュリティ | Fernet暗号化、JWT認証、TLS必須、監査ログ |
| テスタビリティ | クリーンアーキテクチャ + DI、全レイヤー独立テスト可能 |
| 拡張性 | 戦略プラグイン、通知チャネル追加、取引所追加が容易 |
| 運用性 | 構造化ログ、メトリクス収集、自動バックアップ |
| レートリミット対応 | CCXT内蔵 + 独自AsyncRateLimiter の二重制御 |
| 異常検知 | フラッシュクラッシュ検知、自動取引停止、即時アラート |

---

## 17. 金融取引リスク対策

### 17.1 べき等性（Idempotency）の保証

```
注文送信のべき等性設計:

1. べき等キー生成:
├── 形式: "{strategy_id}:{symbol}:{signal_type}:{timestamp_bucket}"
├── timestamp_bucket: シグナル生成時刻を1秒単位で丸めた値
├── 生成タイミング: シグナル生成時にUse Cases層で付与
└── 保存先: Redis (TTL: 24時間) + Orderエンティティのフィールド

2. 二重送信防止フロー:
├── ManageOrdersUseCase.place_order(signal, idempotency_key)
│   ├── Step 1: Redis で idempotency_key の存在チェック
│   │   ├── 存在する → 既存の注文結果を返却（再送信しない）
│   │   └── 存在しない → Step 2 へ
│   ├── Step 2: Redis に idempotency_key を SET NX（排他的に書き込み）
│   │   ├── 成功 → Step 3 へ
│   │   └── 失敗（他プロセスが先行） → 既存結果を待機して返却
│   ├── Step 3: 取引所APIに注文送信
│   ├── Step 4: 注文結果を DB に保存（idempotency_key を含む）
│   └── Step 5: Redis の値を注文結果で更新
└── 取引所API側のべき等性: CCXT の createOrder に clientOrderId を付与

3. ネットワークタイムアウト時:
├── 注文送信後に応答がない場合:
│   ├── idempotency_key を "pending" ステータスで Redis に保持
│   ├── 取引所APIに注文照会（fetchOrder / fetchOpenOrders）を実行
│   ├── 注文が存在 → ステータスを同期
│   └── 注文が不存在 → idempotency_key を解放、リトライ可能に
└── リトライ上限: 3回（指数バックオフ: 1s, 2s, 4s）
```

### 17.2 排他制御（Concurrency Control）

```
ポジション更新の排他制御:

1. データベースレベルのロック戦略:
├── PostgreSQL Advisory Lock を使用
├── ロックキー: hash(exchange_id + symbol) → bigint
├── 適用箇所: ポジションサイズの更新、残高の更新
└── ロック粒度: 通貨ペア × 取引所 単位

2. 排他制御フロー（注文約定時）:
├── ManageOrdersUseCase.on_order_filled(order)
│   ├── Step 1: pg_advisory_xact_lock(lock_key) を取得
│   │          （トランザクション終了時に自動解放）
│   ├── Step 2: 現在のポジションを DB から取得
│   ├── Step 3: ポジションサイズを更新
│   ├── Step 4: リスクルール再評価（更新後のポジション）
│   ├── Step 5: ポートフォリオ残高を更新
│   └── Step 6: トランザクション COMMIT → ロック解放
└── デッドロック防止: ロック取得順序を (exchange_id, symbol) の辞書順に統一

3. 楽観的ロックの適用対象:
├── TradingConfig: version カラムで設定の同時更新を検知
├── RiskRule: version カラムでルール変更の競合を検知
└── 更新失敗時: OptimisticLockError を発行 → リトライ（最大3回）

4. 同時シグナル処理:
├── 同一通貨ペアへの複数シグナル → asyncio.Lock でシリアライズ
├── 異なる通貨ペアへのシグナル → 並行処理可能
└── リスク評価: ポジション合計はDB Advisory Lock内で一貫性保証
```

### 17.3 システムリカバリ手順

```
起動時リカバリフロー:

1. プロセス起動 → RecoveryUseCase.execute()
│
├── Phase 1: 接続確認
│   ├── PostgreSQL 接続確認
│   ├── Redis 接続確認
│   └── 取引所API 接続確認（各取引所）
│
├── Phase 2: ポジション同期
│   ├── Step 1: 各取引所のAPI から現在のポジション・残高を取得
│   ├── Step 2: DB上のポジション記録と比較
│   ├── Step 3: 差分がある場合:
│   │   ├── 差分を構造化ログに詳細記録
│   │   ├── 取引所側の値を正（Source of Truth）としてDB更新
│   │   └── 差分が閾値（設定可能、デフォルト: 残高の5%）超過時
│   │       → アラート発報 + 自動取引を一時停止
│   └── Step 4: ポートフォリオ評価額を再計算
│
├── Phase 3: 注文ステータス復旧
│   ├── Step 1: DB上の "pending" / "submitted" ステータス注文を取得
│   ├── Step 2: 各注文について取引所APIに照会
│   │   ├── 約定済み → DB ステータスを "filled" に更新、ポジション反映
│   │   ├── 部分約定 → DB ステータスを "partially_filled" に更新
│   │   ├── キャンセル済み → DB ステータスを "cancelled" に更新
│   │   └── 取引所に存在しない → DB ステータスを "lost" に更新、アラート発報
│   └── Step 3: idempotency キャッシュ（Redis）の再構築
│       └── 直近24時間の注文から idempotency_key を Redis に復元
│
├── Phase 4: リスク状態再評価
│   ├── 日次損失の再計算（当日の約定履歴から）
│   ├── 各ポジションのストップロス距離の確認
│   └── リスクルール違反があれば自動取引を停止状態で起動
│
└── Phase 5: 通常運用開始
    ├── 全フェーズ正常完了 → 自動取引を開始
    ├── 警告あり → アラート発報の上、自動取引を開始
    └── 重大異常あり → 自動取引を停止状態で起動、手動確認を要求

異常終了時の安全策:
├── グレースフルシャットダウン:
│   ├── SIGTERM 受信 → 新規シグナル処理を停止
│   ├── 進行中の注文送信を完了待ち（タイムアウト: 30秒）
│   ├── 全WebSocket接続をクローズ
│   └── シャットダウン完了をログに記録
└── 強制終了（SIGKILL / クラッシュ）:
    ├── 次回起動時に Phase 2-4 のリカバリで整合性を回復
    └── Advisory Lock は PostgreSQL セッション切断で自動解放
```

---

## 18. MVPフェーズ戦略

```
Phase 1 (MVP): コア取引機能
├── 対象要件:
│   ├── 要件1: マーケットデータ収集（1取引所、主要通貨ペアのみ）
│   ├── 要件2: 取引戦略エンジン（SMAクロスオーバー戦略1つ）
│   ├── 要件4: 注文管理（成行注文のみ）
│   ├── 要件5: リスク管理（ストップロス、日次損失上限）
│   ├── 要件9: 認証・セキュリティ（APIキー暗号化、TLS）
│   └── 要件10: 設定管理（基本設定のみ）
├── 成果物:
│   ├── 1取引所での自動取引が動作するバックエンド
│   ├── CLI による操作・監視
│   └── 基本的なリスク制御
└── 完了基準: 1取引所・1戦略で自動取引が安全に動作すること

Phase 2: 監視・分析機能
├── 対象要件:
│   ├── 要件3: バックテスト
│   ├── 要件6: ポートフォリオ管理
│   ├── 要件7: 通知・アラート（Slack 1チャネル）
│   └── 要件8: システム監視・運用
├── 成果物:
│   ├── バックテストによる戦略検証
│   ├── ポートフォリオの損益追跡
│   └── 異常時の通知機能
└── 完了基準: 取引の監視・分析・通知が機能すること

Phase 3: ダッシュボード・拡張
├── 対象要件:
│   ├── 要件11: Web管理ダッシュボード（Next.js）
│   ├── 要件2 拡張: 複数戦略の同時実行
│   ├── 要件4 拡張: 指値・逆指値注文対応
│   ├── 要件7 拡張: LINE・メール通知対応
│   └── 要件1 拡張: 複数取引所対応
├── 成果物:
│   ├── Web ダッシュボードによる視覚的な監視・操作
│   ├── 複数戦略・複数取引所対応
│   └── 全通知チャネル対応
└── 完了基準: Web UIから全機能を操作・監視できること
```

---

*生成日時: 2026-02-07*
*ステータス: 設計書生成済み - 承認待ち*
