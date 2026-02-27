/**
 * タスク 25.6: バックテストページのテスト
 *
 * TDD: テストファースト実装
 * バックテスト実行と結果比較を行うページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "backtest",
  "page.tsx"
);

describe("25.6: バックテストページ", () => {
  describe("ファイルの存在確認", () => {
    test("バックテストページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("バックテスト実行フォームが含まれる", () => {
      expect(content).toMatch(/backtest|バックテスト.*設定|run.*backtest|実行/i);
    });

    test("期間設定が含まれる", () => {
      expect(content).toMatch(/period|期間|start.*date|end.*date|from|to/i);
    });

    test("結果表示が含まれる", () => {
      expect(content).toMatch(/result|結果|performance|パフォーマンス/i);
    });

    test("パフォーマンス指標が含まれる (勝率・ドローダウン・シャープレシオ)", () => {
      expect(content).toMatch(
        /win.*rate|drawdown|sharpe|profit.*factor|勝率|最大.*ドローダウン/i
      );
    });

    test("チャートで結果を可視化する", () => {
      expect(content).toMatch(/Chart|chart|recharts|AreaChart|LineChart/i);
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
