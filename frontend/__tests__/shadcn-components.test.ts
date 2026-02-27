/**
 * タスク 24.2: shadcn/ui基本コンポーネントのテスト
 *
 * TDD: RED フェーズ - shadcn/uiコンポーネントの存在・動作確認テスト
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "..");
const UI_DIR = path.join(FRONTEND_ROOT, "src", "components", "ui");

describe("24.2: shadcn/ui基本コンポーネント", () => {
  describe("UIコンポーネントファイルの存在確認", () => {
    const requiredComponents = [
      "button.tsx",
      "card.tsx",
      "input.tsx",
      "label.tsx",
      "badge.tsx",
      "separator.tsx",
      "avatar.tsx",
      "dropdown-menu.tsx",
      "dialog.tsx",
      "toast.tsx",
      "tooltip.tsx",
      "select.tsx",
      "switch.tsx",
      "tabs.tsx",
      "scroll-area.tsx",
      "table.tsx",
      "skeleton.tsx",
    ];

    requiredComponents.forEach((component) => {
      test(`${component} が存在する`, () => {
        expect(fs.existsSync(path.join(UI_DIR, component))).toBe(true);
      });
    });
  });

  describe("components.json の設定確認", () => {
    test("components.json が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "components.json"))
      ).toBe(true);
    });

    test("components.json に正しい設定が含まれている", () => {
      const config = JSON.parse(
        fs.readFileSync(path.join(FRONTEND_ROOT, "components.json"), "utf-8")
      ) as Record<string, unknown>;
      expect(config["$schema"]).toBeDefined();
      expect(config["tailwind"]).toBeDefined();
    });
  });

  describe("グローバルCSSの確認", () => {
    test("src/app/globals.css が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "src", "app", "globals.css"))
      ).toBe(true);
    });

    test("globals.css にCSSカスタムプロパティが定義されている", () => {
      const css = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "app", "globals.css"),
        "utf-8"
      );
      expect(css).toContain("--background");
      expect(css).toContain("--foreground");
      expect(css).toContain("--primary");
    });
  });

  describe("lib/utils.ts の確認", () => {
    test("src/lib/utils.ts が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "src", "lib", "utils.ts"))
      ).toBe(true);
    });

    test("cn ユーティリティ関数が定義されている", () => {
      const content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "lib", "utils.ts"),
        "utf-8"
      );
      expect(content).toContain("cn");
      expect(content).toContain("clsx");
      expect(content).toContain("twMerge");
    });
  });
});
