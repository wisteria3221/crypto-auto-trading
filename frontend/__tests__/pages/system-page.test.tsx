/**
 * タスク 25.9: システム監視ページのテスト
 *
 * TDD: テストファースト実装
 * ヘルスステータスと手動停止/再開を行うページを検証する
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "../..");
const PAGE_PATH = path.join(
  FRONTEND_ROOT,
  "src",
  "app",
  "(dashboard)",
  "system",
  "page.tsx"
);

describe("25.9: システム監視ページ", () => {
  describe("ファイルの存在確認", () => {
    test("システム監視ページファイルが存在する", () => {
      expect(fs.existsSync(PAGE_PATH)).toBe(true);
    });
  });

  describe("ページの内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(PAGE_PATH, "utf-8");
    });

    test("ヘルスステータスが含まれる", () => {
      expect(content).toMatch(/health|ヘルス|status|ステータス/i);
    });

    test("コンポーネントヘルスが含まれる", () => {
      expect(content).toMatch(/component|コンポーネント|service|サービス/i);
    });

    test("手動停止ボタンが含まれる", () => {
      expect(content).toMatch(/stop|停止|halt|pause/i);
    });

    test("手動再開ボタンが含まれる", () => {
      expect(content).toMatch(/start|再開|resume|restart/i);
    });

    test("systemApiが使われている", () => {
      expect(content).toMatch(/systemApi|useQuery.*system|system.*health/i);
    });

    test("システムメトリクスが含まれる", () => {
      expect(content).toMatch(
        /metrics|cpu|memory|メトリクス|CPU|メモリ/i
      );
    });

    test("ローディング状態のハンドリングが含まれる", () => {
      expect(content).toMatch(/loading|isLoading|isPending|skeleton|Skeleton/i);
    });
  });
});
