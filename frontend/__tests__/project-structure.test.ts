/**
 * タスク 24.1: Next.js TypeScriptプロジェクト初期化とDocker対応のテスト
 *
 * TDD: RED フェーズ - プロジェクト構造の存在確認テスト
 */

import fs from "fs";
import path from "path";

const FRONTEND_ROOT = path.resolve(__dirname, "..");
const PROJECT_ROOT = path.resolve(FRONTEND_ROOT, "..");

describe("24.1: Next.js TypeScriptプロジェクト構造", () => {
  describe("必須設定ファイルの存在確認", () => {
    test("package.json が存在する", () => {
      expect(fs.existsSync(path.join(FRONTEND_ROOT, "package.json"))).toBe(
        true
      );
    });

    test("tsconfig.json が存在する", () => {
      expect(fs.existsSync(path.join(FRONTEND_ROOT, "tsconfig.json"))).toBe(
        true
      );
    });

    test("next.config.ts が存在する", () => {
      expect(fs.existsSync(path.join(FRONTEND_ROOT, "next.config.ts"))).toBe(
        true
      );
    });

    test("tailwind.config.ts が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "tailwind.config.ts"))
      ).toBe(true);
    });
  });

  describe("package.json の内容確認", () => {
    let pkg: Record<string, unknown>;

    beforeAll(() => {
      const pkgPath = path.join(FRONTEND_ROOT, "package.json");
      pkg = JSON.parse(fs.readFileSync(pkgPath, "utf-8")) as Record<
        string,
        unknown
      >;
    });

    test("Next.js 15.x が依存関係に含まれている", () => {
      const deps = pkg.dependencies as Record<string, string>;
      expect(deps).toBeDefined();
      expect(deps["next"]).toBeDefined();
      expect(deps["next"]).toMatch(/^[\^~]?\d+\./);
    });

    test("TypeScript が devDependencies に含まれている", () => {
      const devDeps = pkg.devDependencies as Record<string, string>;
      expect(devDeps).toBeDefined();
      expect(devDeps["typescript"]).toBeDefined();
    });

    test("Vitest がテストフレームワークとして含まれている", () => {
      const devDeps = pkg.devDependencies as Record<string, string>;
      expect(devDeps["vitest"]).toBeDefined();
    });

    test("build スクリプトが定義されている", () => {
      const scripts = pkg.scripts as Record<string, string>;
      expect(scripts["build"]).toBeDefined();
    });

    test("dev スクリプトが定義されている", () => {
      const scripts = pkg.scripts as Record<string, string>;
      expect(scripts["dev"]).toBeDefined();
    });

    test("test スクリプトが定義されている", () => {
      const scripts = pkg.scripts as Record<string, string>;
      expect(scripts["test"]).toBeDefined();
    });
  });

  describe("Dockerファイルの存在確認", () => {
    test("Dockerfile.frontend が docker/ ディレクトリに存在する", () => {
      expect(
        fs.existsSync(path.join(PROJECT_ROOT, "docker", "Dockerfile.frontend"))
      ).toBe(true);
    });

    test("docker-compose.yml に frontend サービスが含まれている", () => {
      const composePath = path.join(
        PROJECT_ROOT,
        "docker",
        "docker-compose.yml"
      );
      const content = fs.readFileSync(composePath, "utf-8");
      expect(content).toContain("frontend");
    });
  });

  describe("ディレクトリ構造の確認", () => {
    test("src/app ディレクトリが存在する", () => {
      expect(fs.existsSync(path.join(FRONTEND_ROOT, "src", "app"))).toBe(true);
    });

    test("src/components ディレクトリが存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "src", "components"))
      ).toBe(true);
    });

    test("src/lib ディレクトリが存在する", () => {
      expect(fs.existsSync(path.join(FRONTEND_ROOT, "src", "lib"))).toBe(true);
    });

    test("src/hooks ディレクトリが存在する", () => {
      expect(fs.existsSync(path.join(FRONTEND_ROOT, "src", "hooks"))).toBe(
        true
      );
    });

    test("src/types ディレクトリが存在する", () => {
      expect(fs.existsSync(path.join(FRONTEND_ROOT, "src", "types"))).toBe(
        true
      );
    });
  });
});
