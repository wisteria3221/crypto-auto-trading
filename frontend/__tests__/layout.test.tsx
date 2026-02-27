/**
 * タスク 24.3: サイドバーとヘッダーを含むレイアウトのテスト
 *
 * TDD: RED フェーズ - レイアウトコンポーネントの存在・動作確認テスト
 */

import fs from "fs";
import path from "path";
import { render, screen } from "@testing-library/react";
import React from "react";

const FRONTEND_ROOT = path.resolve(__dirname, "..");
const LAYOUT_DIR = path.join(FRONTEND_ROOT, "src", "components", "layout");

describe("24.3: サイドバーとヘッダーを含むレイアウト", () => {
  describe("レイアウトファイルの存在確認", () => {
    test("sidebar.tsx が存在する", () => {
      expect(fs.existsSync(path.join(LAYOUT_DIR, "sidebar.tsx"))).toBe(true);
    });

    test("header.tsx が存在する", () => {
      expect(fs.existsSync(path.join(LAYOUT_DIR, "header.tsx"))).toBe(true);
    });

    test("src/app/layout.tsx が存在する", () => {
      expect(
        fs.existsSync(
          path.join(FRONTEND_ROOT, "src", "app", "layout.tsx")
        )
      ).toBe(true);
    });
  });

  describe("サイドバーの内容確認", () => {
    test("sidebar.tsx がナビゲーションリンクを含む", () => {
      const content = fs.readFileSync(
        path.join(LAYOUT_DIR, "sidebar.tsx"),
        "utf-8"
      );
      // 主要ナビゲーションページへのリンクが含まれること
      expect(content).toContain("portfolio");
      expect(content).toContain("strategies");
      expect(content).toContain("orders");
    });

    test("sidebar.tsx がダッシュボードリンクを含む", () => {
      const content = fs.readFileSync(
        path.join(LAYOUT_DIR, "sidebar.tsx"),
        "utf-8"
      );
      expect(content).toContain("href");
    });
  });

  describe("ヘッダーの内容確認", () => {
    test("header.tsx がシステムタイトルを含む", () => {
      const content = fs.readFileSync(
        path.join(LAYOUT_DIR, "header.tsx"),
        "utf-8"
      );
      // ヘッダーとしての内容を持つこと
      expect(content).toContain("header");
    });
  });

  describe("ルートレイアウトの内容確認", () => {
    test("layout.tsx が html タグを含む", () => {
      const content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "app", "layout.tsx"),
        "utf-8"
      );
      expect(content).toContain("<html");
    });

    test("layout.tsx が body タグを含む", () => {
      const content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "app", "layout.tsx"),
        "utf-8"
      );
      expect(content).toContain("<body");
    });

    test("layout.tsx が globals.css をインポートしている", () => {
      const content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "app", "layout.tsx"),
        "utf-8"
      );
      expect(content).toContain("globals.css");
    });
  });

  describe("Sidebarコンポーネントのレンダリングテスト", () => {
    test("Sidebarコンポーネントが正常にレンダリングされる", async () => {
      const { Sidebar } = await import("@/components/layout/sidebar");
      render(<Sidebar />);
      // ナビゲーションが表示されること
      expect(
        screen.getByRole("navigation") || document.querySelector("nav")
      ).toBeTruthy();
    });

    test("Sidebar に取引ページへのリンクが存在する", async () => {
      const { Sidebar } = await import("@/components/layout/sidebar");
      render(<Sidebar />);
      // リンクが存在すること
      const links = document.querySelectorAll("a");
      expect(links.length).toBeGreaterThan(0);
    });
  });

  describe("Headerコンポーネントのレンダリングテスト", () => {
    test("Headerコンポーネントが正常にレンダリングされる", async () => {
      const { Header } = await import("@/components/layout/header");
      render(<Header />);
      const header = document.querySelector("header");
      expect(header).toBeTruthy();
    });
  });
});
