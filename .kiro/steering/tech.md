# 技術方針

## アーキテクチャ
- **クリーンアーキテクチャ**を採用する
  - レイヤー構成: Entities → Use Cases → Interface Adapters → Frameworks & Drivers
  - 依存関係は常に外側から内側へ（依存性逆転の原則）
  - ドメインロジックはフレームワークや外部ライブラリに依存しない
  - 各レイヤー間はインターフェース（抽象）を介して通信する

## フロントエンド
- **Next.js 15.x** (App Router) + TypeScript
- UIコンポーネント: shadcn/ui + Tailwind CSS
- 金融チャート: TradingView Lightweight Charts
- サーバー状態管理: TanStack Query 5.x
- バックエンドとの通信: REST API (TanStack Query) + WebSocket (リアルタイムデータ)
- 認証: JWT トークンベース

## 設計原則
- SOLID原則に従う
- ドメイン層（Entities / Use Cases）はインフラストラクチャに依存しない
- 取引所API、データベース、通知サービス等の外部依存はInterface Adapters / Frameworks層で吸収する
- テスタビリティを重視し、各レイヤーを独立してテスト可能にする
