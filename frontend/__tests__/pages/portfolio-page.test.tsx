/**
 * タスク 25.2: ポートフォリオページのテスト
 *
 * TDD: テストファースト実装
 * 保有資産と損益チャートを表示するポートフォリオページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "portfolio",
  "page.tsx"
);

describe("25.2: ポートフォリオページ", () => {
  describe("ファイルの存在確認", () => {
    test("ポートフォリオページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("保有資産テーブルまたはリストが含まれる", () => {
      expect(content).toMatch(/position|保有|holdings/i);
    });

    test("損益情報が含まれる", () => {
      expect(content).toMatch(/pnl|損益|profit.*loss/i);
    });

    test("チャートまたはグラフが含まれる", () => {
      expect(content).toMatch(
        /Chart|chart|recharts|AreaChart|LineChart|グラフ|チャート/
      );
    });

    test("ポートフォリオフックが使われている", () => {
      expect(content).toMatch(
        /usePortfolio|usePositions|use-portfolio|portfolioApi/
      );
    });

    test("パフォーマンス指標が含まれる", () => {
      expect(content).toMatch(
        /performance|sharpe|drawdown|win.*rate|パフォーマンス|勝率/i
      );
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
