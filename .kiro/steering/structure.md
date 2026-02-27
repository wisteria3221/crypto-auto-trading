# プロジェクト構成

## リポジトリ構成
- モノリポ構成: バックエンド（Python）+ フロントエンド（Next.js）を同一リポジトリで管理
- バックエンド: プロジェクトルート直下 (`src/`)
- フロントエンド: `frontend/` ディレクトリ

## デプロイ環境
- ホスト先: ConoHa VPS
- Docker Compose による一括デプロイ
- 必要なインフラ: PostgreSQL + TimescaleDB, Redis

## 運用体制
- 個人運用（開発者 = 運用者）
- 24時間自動稼働、異常時はアラート通知で対応

## 開発環境
- 言語: Python 3.12+（バックエンド）、TypeScript（フロントエンド）
- パッケージ管理: pyproject.toml (Python), package.json (Node.js)
- テスト: pytest + pytest-asyncio（バックエンド）、Jest / Vitest（フロントエンド）
- CI/CD: GitHub Actions を使用

## ブランチ戦略
- main: 安定版
- develop: 開発ブランチ
- feature/*: 機能開発ブランチ
