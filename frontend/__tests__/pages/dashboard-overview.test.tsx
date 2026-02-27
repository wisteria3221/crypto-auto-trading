/**
 * タスク 25.1: 概要ページ (ダッシュボード) のテスト
 *
 * TDD: テストファースト実装
 * ポートフォリオサマリーとシステムステータスを表示するページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "page.tsx"
);

describe("25.1: 概要ページ (ダッシュボード)", () => {
  describe("ファイルの存在確認", () => {
    test("ダッシュボードページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("ポートフォリオサマリーカードが含まれる (総資産)", () => {
      expect(content).toMatch(/総資産|total.*value|totalValue/i);
    });

    test("本日の損益が含まれる", () => {
      expect(content).toMatch(/損益|pnl|daily.*pnl/i);
    });

    test("アクティブ戦略数が含まれる", () => {
      expect(content).toMatch(/戦略|strateg/i);
    });

    test("システムステータスが含まれる", () => {
      expect(content).toMatch(/システム|system.*status|systemStatus/i);
    });

    test("usePortfolioSummaryフックまたはAPIデータ取得が含まれる", () => {
      expect(content).toMatch(
        /usePortfolioSummary|use-portfolio|portfolioApi|useQuery/
      );
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
