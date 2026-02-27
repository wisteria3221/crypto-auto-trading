/**
 * タスク 25.8: システム設定ページのテスト
 *
 * TDD: テストファースト実装
 * 通知設定と取引所設定を編集するページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "settings",
  "page.tsx"
);

describe("25.8: システム設定ページ", () => {
  describe("ファイルの存在確認", () => {
    test("設定ページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("通知設定セクションが含まれる", () => {
      expect(content).toMatch(/notification|通知.*設定|alert.*setting|Slack/i);
    });

    test("取引所設定セクションが含まれる", () => {
      expect(content).toMatch(
        /exchange|取引所.*設定|coincheck|api.*key|APIキー/i
      );
    });

    test("タブまたはセクション区分が含まれる", () => {
      expect(content).toMatch(/Tab|tab|section|セクション|Tabs/i);
    });

    test("フォームの保存機能が含まれる", () => {
      expect(content).toMatch(/save|保存|submit|update|更新|onSubmit/i);
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
