/**
 * タスク 25.5: マーケットページのテスト
 *
 * TDD: テストファースト実装
 * 価格チャートをインタラクティブに表示するページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "market",
  "page.tsx"
);

describe("25.5: マーケットページ", () => {
  describe("ファイルの存在確認", () => {
    test("マーケットページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("価格チャートが含まれる", () => {
      expect(content).toMatch(
        /Chart|chart|recharts|AreaChart|LineChart|価格.*チャート/i
      );
    });

    test("銘柄選択が含まれる", () => {
      expect(content).toMatch(/symbol|銘柄|pair|通貨|Select|select/i);
    });

    test("時間足選択が含まれる", () => {
      expect(content).toMatch(
        /timeframe|時間足|1h|4h|1d|interval|period/i
      );
    });

    test("マーケットフックが使われている", () => {
      expect(content).toMatch(
        /useTicker|useOHLCV|use-market-data|marketApi|useRealtimeTicker/
      );
    });

    test("ティッカー情報が含まれる", () => {
      expect(content).toMatch(/ticker|bid|ask|last|価格/i);
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
