/**
 * タスク 24.6: JWT認証とトークンリフレッシュ、ログインページのテスト
 *
 * TDD: RED フェーズ
 */

import fs from "fs";
import path from "path";
import { describe, test, expect, vi, beforeEach, afterEach } from "vitest";

const FRONTEND_ROOT = path.resolve(__dirname, "..");

describe("24.6: JWT認証・トークンリフレッシュ・ログインページ", () => {
  describe("ファイル構造の確認", () => {
    test("src/lib/auth.ts が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "src", "lib", "auth.ts"))
      ).toBe(true);
    });

    test("src/app/login/page.tsx が存在する", () => {
      expect(
        fs.existsSync(
          path.join(FRONTEND_ROOT, "src", "app", "login", "page.tsx")
        )
      ).toBe(true);
    });

    test("src/middleware.ts が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "src", "middleware.ts"))
      ).toBe(true);
    });
  });

  describe("src/lib/auth.ts の内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "lib", "auth.ts"),
        "utf-8"
      );
    });

    test("isTokenExpired 関数が定義されている", () => {
      expect(content).toContain("isTokenExpired");
    });

    test("decodeToken 関数が定義されている", () => {
      expect(content).toContain("decodeToken");
    });

    test("login 関数が定義されている", () => {
      expect(content).toContain("login");
    });

    test("logout 関数が定義されている", () => {
      expect(content).toContain("logout");
    });

    test("jose ライブラリを使用している", () => {
      expect(content).toContain("jose");
    });
  });

  describe("middleware.ts の内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "middleware.ts"),
        "utf-8"
      );
    });

    test("未認証の場合にログインページへリダイレクトする", () => {
      expect(content).toContain("login");
      expect(content).toContain("redirect");
    });

    test("認証パスの設定がある", () => {
      expect(content).toContain("matcher");
    });
  });

  describe("login/page.tsx の内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "app", "login", "page.tsx"),
        "utf-8"
      );
    });

    test("ログインフォームが含まれている", () => {
      expect(content).toContain("form");
    });

    test("ユーザー名 (username) フィールドがある", () => {
      expect(content).toContain("username");
    });

    test("パスワード (password) フィールドがある", () => {
      expect(content).toContain("password");
    });

    test("ログインボタンがある", () => {
      expect(content).toContain("ログイン");
    });
  });

  describe("auth.ts の動作テスト", () => {
    beforeEach(() => {
      vi.stubGlobal("localStorage", {
        getItem: vi.fn(),
        setItem: vi.fn(),
        removeItem: vi.fn(),
      });
    });

    afterEach(() => {
      vi.unstubAllGlobals();
    });

    test("auth モジュールをインポートできる", async () => {
      const mod = await import("@/lib/auth");
      expect(mod).toBeDefined();
    });

    test("isTokenExpired は空文字で true を返す", async () => {
      const { isTokenExpired } = await import("@/lib/auth");
      expect(isTokenExpired("")).toBe(true);
    });

    test("isTokenExpired は null で true を返す", async () => {
      const { isTokenExpired } = await import("@/lib/auth");
      expect(isTokenExpired(null)).toBe(true);
    });

    test("decodeToken は無効なトークンで null を返す", async () => {
      const { decodeToken } = await import("@/lib/auth");
      expect(decodeToken("invalid-token")).toBeNull();
    });

    test("decodeToken は正しいJWT形式で payload を返す", async () => {
      const { decodeToken } = await import("@/lib/auth");
      // Base64エンコードされたJWTペイロード (exp付き)
      const future = Math.floor(Date.now() / 1000) + 3600;
      const payload = { sub: "admin", exp: future };
      const encoded = btoa(JSON.stringify(payload))
        .replace(/\+/g, "-")
        .replace(/\//g, "_")
        .replace(/=/g, "");
      const fakeJwt = `header.${encoded}.signature`;
      const result = decodeToken(fakeJwt);
      expect(result).not.toBeNull();
      expect(result?.sub).toBe("admin");
    });
  });
});
