/**
 * タスク 25.3: 戦略ページのテスト
 *
 * TDD: テストファースト実装
 * 戦略一覧とパラメータ編集フォームを表示するページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "strategies",
  "page.tsx"
);

describe("25.3: 戦略ページ", () => {
  describe("ファイルの存在確認", () => {
    test("戦略ページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("戦略一覧が含まれる", () => {
      expect(content).toMatch(/strateg|戦略.*一覧|strategy.*list/i);
    });

    test("パラメータ編集が含まれる", () => {
      expect(content).toMatch(/param|パラメータ|setting.*strategy/i);
    });

    test("戦略フックが使われている", () => {
      expect(content).toMatch(
        /useStrategies|useStrategy|use-strategies|strategiesApi/
      );
    });

    test("有効化・無効化の操作が含まれる", () => {
      expect(content).toMatch(
        /activate|deactivate|有効|無効|active|inactive|enable|disable/i
      );
    });

    test("ステータスバッジが含まれる", () => {
      expect(content).toMatch(/status|Badge|badge|ステータス/i);
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
