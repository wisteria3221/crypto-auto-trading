/**
 * タスク 25.4: 注文ページのテスト
 *
 * TDD: テストファースト実装
 * 注文履歴をフィルタリング・検索できるページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "orders",
  "page.tsx"
);

describe("25.4: 注文ページ", () => {
  describe("ファイルの存在確認", () => {
    test("注文ページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("注文テーブルが含まれる", () => {
      expect(content).toMatch(/order|注文.*一覧|Table|table/i);
    });

    test("フィルタリング機能が含まれる", () => {
      expect(content).toMatch(/filter|フィルタ|status.*filter|select|Select/i);
    });

    test("検索機能が含まれる", () => {
      expect(content).toMatch(/search|検索|Input|input/i);
    });

    test("注文フックが使われている", () => {
      expect(content).toMatch(/useOrders|use-orders|ordersApi/);
    });

    test("注文ステータスが表示される", () => {
      expect(content).toMatch(
        /status|filled|cancelled|pending|open|ステータス/i
      );
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
