# Crypto Auto-Trading System

仮想通貨取引を自動で行うことで収益を得るアルゴリズム取引システム

## 概要

本システムは、仮想通貨取引所からリアルタイムマーケットデータを収集し、テクニカル指標に基づく取引戦略を実行し、リスク管理の下で自動的に注文を発行・管理する個人トレーダー向けの自動取引プラットフォームです。

## 主な機能

- **マーケットデータ収集**: 取引所APIからリアルタイムおよび過去データを収集
- **取引戦略エンジン**: テクニカル指標に基づく売買シグナル生成
- **バックテスト**: 過去データを用いた戦略検証
- **注文管理**: 自動注文発行・ステータス管理
- **リスク管理**: 損失制限・ポジションサイズ管理
- **ポートフォリオ管理**: 資産追跡・パフォーマンス可視化
- **通知・アラート**: Slack/LINE/メールによる重要イベント通知
- **Web管理ダッシュボード**: リアルタイム監視・操作UI

## 技術スタック

### バックエンド
- Python 3.12+
- FastAPI (Web API)
- PostgreSQL + TimescaleDB (時系列データ)
- Redis (キャッシュ・Pub/Sub)
- CCXT (取引所API統合)
- pandas-ta (テクニカル指標)

### フロントエンド
- Next.js 15.x (App Router)
- TypeScript
- shadcn/ui + Tailwind CSS
- TradingView Lightweight Charts

### インフラ
- Docker + Docker Compose
- ConoHa VPS

## セットアップ

### 前提条件

- Python 3.12 または 3.13 (3.14以降は現在非対応)
- Docker & Docker Compose
- PostgreSQL 16+
- Redis 7+

### インストール

1. リポジトリのクローン:
```bash
git clone <repository-url>
cd crypto-auto-trading
```

2. 環境変数の設定:
```bash
cp .env.example .env
# .env を編集して取引所APIキーなどを設定
```

3. 依存パッケージのインストール:
```bash
pip install -e .
```

4. データベースマイグレーション:
```bash
alembic upgrade head
```

5. アプリケーションの起動:
```bash
python src/main.py
```

### Docker での起動

```bash
docker-compose up -d
```

## 開発

### テストの実行

```bash
pytest
```

### コードフォーマット

```bash
black .
ruff check .
```

### 型チェック

```bash
mypy src/
```

## セキュリティ注意事項

- **APIキーの管理**:
  - 取引所APIキーは必ず出金権限を無効化すること
  - `.env` ファイルは絶対にGitにコミットしないこと
  - IPホワイトリストを設定すること

- **暗号化キーの生成**:
```python
from cryptography.fernet import Fernet
print(Fernet.generate_key().decode())
```

## アーキテクチャ

本システムはクリーンアーキテクチャに基づいて設計されています:

- **Entities**: ドメインモデル (Order, Position, Strategy等)
- **Use Cases**: ビジネスロジック (CollectMarketData, ExecuteStrategy等)
- **Interface Adapters**: Gateway実装、Repository実装、Controller
- **Frameworks & Drivers**: CCXT, PostgreSQL, Redis, FastAPI

## ライセンス

MIT License

## 免責事項

本システムは個人の学習・研究目的で開発されています。実際の資金を使った取引には十分なテストとリスク管理を行った上で、自己責任でご利用ください。開発者は本システムの使用によって生じたいかなる損失についても責任を負いません。
