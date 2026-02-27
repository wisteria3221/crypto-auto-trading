# 技術調査レポート: crypto-auto-trading

## 1. 調査概要

本レポートは、仮想通貨自動取引システムの技術設計に先立ち実施した技術調査の結果をまとめたものである。フィーチャータイプは「新規構築（グリーンフィールド）」と分類され、フルディスカバリープロセスを実施した。

**調査日時**: 2026-02-07
**調査範囲**: 取引所API統合ライブラリ、テクニカル指標ライブラリ、非同期処理アーキテクチャ、セキュリティベストプラクティス

---

## 2. 外部依存ライブラリ調査

### 2.1 CCXT (CryptoCurrency eXchange Trading Library)

**最新バージョン**: 4.5.33 (2026年2月3日公開)
**リポジトリ**: https://github.com/ccxt/ccxt
**ライセンス**: MIT

**概要**:
- 108以上の仮想通貨取引所をサポートするオープンソースライブラリ
- JavaScript / TypeScript / Python / C# / PHP / Go 対応
- REST API および WebSocket API の両方を統一インターフェースで提供
- 週間ダウンロード数: 331,730 (PyPI)

**WebSocket 対応 (CCXT Pro)**:
- 34の取引所でWebSocket APIをサポート
- `watchTicker`, `watchTrades`, `watchOrderBook` 等のストリーミングメソッド
- `orjson` パーサー対応により、大量メッセージの高速パース可能
- `Coincurve` ライブラリ対応により、署名処理を45msから0.05ms未満に高速化

**レートリミット管理**:
- CCXT内蔵のレートリミッター搭載
- 取引所ごとの制限値を自動取得・適用
- 追加で独自のレートリミッターを重ねることを推奨（二重制御）

**主要対応取引所**: Binance, Bybit, Coinbase, Kraken, OKX, Bitget, HTX 等

**設計への影響**:
- ExchangeGateway の実装を CCXT に委譲することで、取引所固有ロジックの吸収が可能
- WebSocket接続は ccxt.pro を使用し、asyncio イベントループと統合
- 例外型が明確に定義されており、ドメイン例外へのマッピングが容易

---

### 2.2 テクニカル指標ライブラリ

#### pandas-ta (推奨)

**最新バージョン**: 0.3.14b
**リポジトリ**: https://github.com/twopirllc/pandas-ta
**ライセンス**: MIT

**概要**:
- 150以上のテクニカル指標を提供
- Pandas DataFrame との直接統合
- NumPy / Numba による高速演算
- TA-Lib インストール時は追加で60のローソク足パターンも利用可能

**対応指標 (要件で指定されたもの)**:
- 移動平均線 (SMA, EMA, WMA, DEMA 等)
- RSI (Relative Strength Index)
- MACD (Moving Average Convergence Divergence)
- ボリンジャーバンド (Bollinger Bands)
- ATR, ストキャスティクス, VWAP 等

#### TA-Lib (代替)

**概要**:
- 150以上の指標を提供するC言語ベースライブラリ
- Python ラッパー (ta-lib-python) 経由で利用
- Cython + NumPy バインディングにより SWIG 比 2-4倍高速
- ただし C 依存のためインストール環境に制約あり

**選定判断**:
- pandas-ta を主要ライブラリとして採用
- 理由: Pure Python で環境依存なし、Pandas統合が自然、十分な指標数
- TA-Lib はオプション高速化として位置づけ（インストール可能な場合は利用）

---

### 2.3 非同期処理フレームワーク

**Python asyncio (標準ライブラリ)**:
- Python 3.11+ で大幅なパフォーマンス改善
- Python 3.12 では TaskGroup の安定化
- WebSocket接続、API呼び出し、DB操作すべてを非同期で統一可能

**aiohttp**:
- 非同期HTTPクライアント/サーバーフレームワーク
- WebSocket プロトコル対応
- CCXT の非同期モードと親和性が高い

**FastAPI**:
- 非同期対応のモダンWeb APIフレームワーク
- 自動OpenAPIドキュメント生成
- Pydantic 統合による型安全なリクエスト/レスポンス

**Redis (非同期クライアント: redis.asyncio)**:
- Pub/Sub によるイベント駆動アーキテクチャの実現
- キャッシュとレートリミットカウンターとして活用
- asyncio との統合が成熟

**参考プロジェクト: AsyncAlgoTrading (aat)**:
- Python/C++ ベースの非同期イベント駆動アルゴリズム取引ライブラリ
- 本システムのアーキテクチャ参考として調査
- イベント駆動 + asyncio の実績あるパターンを確認

---

## 3. アーキテクチャパターン調査

### 3.1 クリーンアーキテクチャ x トレーディングシステム

**調査結果**:
- 仮想通貨取引システムにクリーンアーキテクチャを適用する事例は増加傾向
- 取引所API (外部依存) をGatewayインターフェースで抽象化するパターンが確立
- ドメインロジック（戦略評価、リスク管理）を外部依存から分離することで、バックテストとライブ取引で同一ロジックを再利用可能

**設計上の重要な判断**:
1. **戦略パターン (Strategy Pattern)**: 取引戦略をプラグイン化し、動的な追加・変更を実現
2. **イベント駆動**: Redis Pub/Sub でコンポーネント間の疎結合を実現
3. **依存性注入**: DIコンテナでレイヤー間の依存関係を管理

### 3.2 イベント駆動アーキテクチャ

**調査結果**:
- トレーディングシステムではイベント駆動が事実上の標準
- マーケットデータ更新 → シグナル評価 → 注文実行の一連フローをイベントで連携
- Redis Pub/Sub + asyncio の組み合わせが、中規模システムに適切
- 大規模化時は Kafka / RabbitMQ への移行パスを確保

---

## 4. セキュリティ調査

### 4.1 APIキー管理のベストプラクティス

**調査結果**:
- APIキーは暗号化して保存し、環境変数や設定ファイルに平文で記載しない
- 出金権限は絶対に付与しない（取引・参照権限のみ）
- IPアドレスホワイトリスト設定を推奨
- 定期的なキーローテーションを実施
- Git リポジトリへの誤コミット防止（.gitignore, pre-commit hook）

**暗号化方式**:
- Fernet (対称暗号化) を採用
- マスター暗号化キーは環境変数で管理
- MultiFernet でキーローテーション時の移行期間を確保
- APIキーの漏洩時は即座に無効化し、新キーを発行

### 4.2 通信セキュリティ

- 全API通信は TLS 1.2+ で暗号化
- CCXT は HTTPS をデフォルトで使用
- システム管理APIにはJWT認証を適用
- 認証失敗の連続試行を検知し、アカウントロック

---

## 5. データベース選定

### 5.1 PostgreSQL + TimescaleDB

**選定理由**:
- ティックデータ・OHLCVは典型的な時系列データ
- TimescaleDB のハイパーテーブルにより、時系列データの書き込み・読み取りが最適化
- 自動パーティション、データ圧縮、保持ポリシーの機能が充実
- PostgreSQL の ACID トランザクションで注文・取引データの整合性を保証
- JSONB 型で柔軟な設定・メタデータの保存が可能

### 5.2 Redis

**選定理由**:
- リアルタイムデータのキャッシュ（最新ティック、板情報）
- Pub/Sub によるイベント駆動アーキテクチャの実現
- レートリミットカウンター（TTL付きキー）
- セッション管理
- 低レイテンシーが求められるリアルタイム処理に最適

---

## 6. リスク・課題

### 6.1 識別されたリスク

| リスク | 影響度 | 発生確率 | 対策 |
|--------|--------|---------|------|
| 取引所APIの仕様変更 | 高 | 中 | CCXTが吸収、ExchangeGateway抽象化 |
| WebSocket接続の不安定性 | 高 | 高 | 自動再接続、フォールバックREST API |
| フラッシュクラッシュによる想定外損失 | 高 | 低 | 異常検知 + 即時取引停止 |
| レートリミット超過 | 中 | 中 | 二重レートリミッター、自動調整 |
| APIキー漏洩 | 致命的 | 低 | 暗号化保存、出金権限禁止、IP制限 |
| データベース障害 | 高 | 低 | 定期バックアップ、接続プーリング |
| 戦略ロジックのバグ | 高 | 中 | バックテスト、段階的デプロイ、損失上限 |

### 6.2 技術的制約

- CCXT Pro (WebSocket) は全取引所をサポートしているわけではない（34取引所）
- pandas-ta は計算量が大きい指標で遅延が生じる可能性がある（NumPy最適化で軽減）
- Python の GIL により CPU集約処理には制約がある（multiprocessing で対応）

---

## 7. 参考情報源

- [CCXT GitHub リポジトリ](https://github.com/ccxt/ccxt)
- [CCXT PyPI パッケージ](https://pypi.org/project/ccxt/)
- [CCXT Pro WebSocket マニュアル](https://github.com/ccxt/ccxt/wiki/ccxt.pro.manual)
- [pandas-ta PyPI パッケージ](https://pypi.org/project/pandas-ta/)
- [TA-Lib Python ラッパー](https://github.com/TA-Lib/ta-lib-python)
- [AsyncAlgoTrading (aat)](https://github.com/AsyncAlgoTrading/aat)
- [Python Event-Driven Architecture for Trading](https://www.pyquantnews.com/free-python-resources/event-driven-architecture-in-python-for-trading)

---

*調査完了日時: 2026-02-07*
*調査タイプ: フルディスカバリー (新規構築プロジェクト)*
