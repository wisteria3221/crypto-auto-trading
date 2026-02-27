/**
 * タスク 24.4: バックエンドへの認証付きREST API呼び出しをTanStack Queryで統合するテスト
 *
 * TDD: RED フェーズ
 */

import fs from "fs";
import path from "path";
import { describe, test, expect, vi, beforeEach, afterEach } from "vitest";

const FRONTEND_ROOT = path.resolve(__dirname, "..");

describe("24.4: TanStack Query によるREST API統合", () => {
  describe("ファイル構造の確認", () => {
    test("src/lib/api-client.ts が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "src", "lib", "api-client.ts"))
      ).toBe(true);
    });

    test("src/types/api.ts が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "src", "types", "api.ts"))
      ).toBe(true);
    });

    test("src/hooks/use-portfolio.ts が存在する", () => {
      expect(
        fs.existsSync(
          path.join(FRONTEND_ROOT, "src", "hooks", "use-portfolio.ts")
        )
      ).toBe(true);
    });

    test("src/hooks/use-orders.ts が存在する", () => {
      expect(
        fs.existsSync(
          path.join(FRONTEND_ROOT, "src", "hooks", "use-orders.ts")
        )
      ).toBe(true);
    });

    test("src/hooks/use-market-data.ts が存在する", () => {
      expect(
        fs.existsSync(
          path.join(FRONTEND_ROOT, "src", "hooks", "use-market-data.ts")
        )
      ).toBe(true);
    });

    test("src/hooks/use-strategies.ts が存在する", () => {
      expect(
        fs.existsSync(
          path.join(FRONTEND_ROOT, "src", "hooks", "use-strategies.ts")
        )
      ).toBe(true);
    });
  });

  describe("api-client.ts の内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "lib", "api-client.ts"),
        "utf-8"
      );
    });

    test("axios インスタンスを作成している", () => {
      expect(content).toContain("axios");
    });

    test("Authorization ヘッダーを設定するインターセプターがある", () => {
      expect(content).toContain("Authorization");
      expect(content).toContain("Bearer");
    });

    test("401エラー時にトークンリフレッシュを試みる", () => {
      expect(content).toContain("401");
    });

    test("ベースURLが環境変数から設定される", () => {
      expect(content).toContain("NEXT_PUBLIC_API_URL");
    });
  });

  describe("types/api.ts の内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "types", "api.ts"),
        "utf-8"
      );
    });

    test("Portfolio 型が定義されている", () => {
      expect(content).toContain("Portfolio");
    });

    test("Order 型が定義されている", () => {
      expect(content).toContain("Order");
    });

    test("Strategy 型が定義されている", () => {
      expect(content).toContain("Strategy");
    });

    test("MarketData 型が定義されている", () => {
      expect(content).toContain("MarketData");
    });

    test("ApiResponse 型が定義されている", () => {
      expect(content).toContain("ApiResponse");
    });
  });

  describe("TanStack Query フックの内容確認", () => {
    test("use-portfolio.ts が useQuery を使用している", () => {
      const content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "hooks", "use-portfolio.ts"),
        "utf-8"
      );
      expect(content).toContain("useQuery");
    });

    test("use-orders.ts が useQuery を使用している", () => {
      const content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "hooks", "use-orders.ts"),
        "utf-8"
      );
      expect(content).toContain("useQuery");
    });

    test("use-market-data.ts が useQuery を使用している", () => {
      const content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "hooks", "use-market-data.ts"),
        "utf-8"
      );
      expect(content).toContain("useQuery");
    });

    test("use-strategies.ts が useQuery を使用している", () => {
      const content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "hooks", "use-strategies.ts"),
        "utf-8"
      );
      expect(content).toContain("useQuery");
    });
  });

  describe("APIクライアントの動作テスト", () => {
    beforeEach(() => {
      vi.stubGlobal("localStorage", {
        getItem: vi.fn().mockReturnValue("test-token"),
        setItem: vi.fn(),
        removeItem: vi.fn(),
      });
    });

    afterEach(() => {
      vi.unstubAllGlobals();
    });

    test("apiClient モジュールをインポートできる", async () => {
      const mod = await import("@/lib/api-client");
      expect(mod).toBeDefined();
      expect(mod.apiClient).toBeDefined();
    });

    test("apiClient に get メソッドがある", async () => {
      const { apiClient } = await import("@/lib/api-client");
      expect(typeof apiClient.get).toBe("function");
    });

    test("apiClient に post メソッドがある", async () => {
      const { apiClient } = await import("@/lib/api-client");
      expect(typeof apiClient.post).toBe("function");
    });
  });
});
