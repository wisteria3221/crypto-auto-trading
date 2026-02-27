/**
 * タスク 25.7: リスク管理ページのテスト
 *
 * TDD: テストファースト実装
 * リスクルール編集フォームを表示するページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "risk",
  "page.tsx"
);

describe("25.7: リスク管理ページ", () => {
  describe("ファイルの存在確認", () => {
    test("リスク管理ページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("リスクルール一覧が含まれる", () => {
      expect(content).toMatch(/risk.*rule|リスク.*ルール|RiskRule/i);
    });

    test("ルール編集フォームが含まれる", () => {
      expect(content).toMatch(/edit|form|編集|threshold|閾値/i);
    });

    test("リスクステータスが含まれる", () => {
      expect(content).toMatch(/risk.*status|RiskStatus|リスク.*状態|overall/i);
    });

    test("アラートが含まれる", () => {
      expect(content).toMatch(/alert|アラート|warning|警告/i);
    });

    test("riskApiまたはリスクフックが使われている", () => {
      expect(content).toMatch(/riskApi|useQuery.*risk|risk.*query/i);
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
