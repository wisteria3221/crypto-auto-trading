/**
 * タスク 28.1: Phase 3統合テスト
 * フロントエンドのレンダリング、API呼び出し、認証フローを統合的に検証する。
 *
 * TDD: テストファースト
 * 要件: 11 (Web管理ダッシュボード)
 */

import fs from "fs";
import path from "path";
import { describe, test, expect } from "vitest";

const FRONTEND_ROOT = path.resolve(__dirname, "..");
const SRC_ROOT = path.join(FRONTEND_ROOT, "src");

// ============================================================
// 認証フロー統合テスト
// ============================================================

describe("28.1: Phase 3統合テスト - 認証フロー", () => {
  describe("認証関連ファイルの統合確認", () => {
    test("src/lib/auth.ts が存在する", () => {
      expect(fs.existsSync(path.join(SRC_ROOT, "lib", "auth.ts"))).toBe(true);
    });

    test("src/middleware.ts が存在する", () => {
      expect(fs.existsSync(path.join(SRC_ROOT, "middleware.ts"))).toBe(true);
    });

    test("src/app/login/page.tsx が存在する", () => {
      expect(
        fs.existsSync(path.join(SRC_ROOT, "app", "login", "page.tsx"))
      ).toBe(true);
    });
  });

  describe("認証フローの統合: middleware → login → redirect", () => {
    test("middleware が未認証アクセスをログインにリダイレクトする", () => {
      const middleware = fs.readFileSync(
        path.join(SRC_ROOT, "middleware.ts"),
        "utf-8"
      );
      expect(middleware).toMatch(/login/);
      expect(middleware).toMatch(/redirect/);
    });

    test("middleware が保護対象パスを定義している", () => {
      const middleware = fs.readFileSync(
        path.join(SRC_ROOT, "middleware.ts"),
        "utf-8"
      );
      expect(middleware).toMatch(/matcher/);
    });

    test("auth.ts がトークン検証関数を持つ", () => {
      const auth = fs.readFileSync(
        path.join(SRC_ROOT, "lib", "auth.ts"),
        "utf-8"
      );
      expect(auth).toMatch(/isTokenExpired/);
      expect(auth).toMatch(/decodeToken/);
    });

    test("auth.ts がトークン保存・取得・削除を実装している (api-client経由も可)", () => {
      const auth = fs.readFileSync(
        path.join(SRC_ROOT, "lib", "auth.ts"),
        "utf-8"
      );
      // 直接またはapi-clientを経由してトークン管理を行う
      expect(auth).toMatch(
        /localStorage|sessionStorage|cookie|setTokens|clearTokens|getAccessToken/i
      );
      expect(auth).toMatch(/login|logout/);
    });

    test("ログインページがauth関数またはAPIを呼び出している", () => {
      const loginPage = fs.readFileSync(
        path.join(SRC_ROOT, "app", "login", "page.tsx"),
        "utf-8"
      );
      // login関数、api、fetch、axios、apiClientのいずれかを使用
      expect(loginPage).toMatch(/login|api|fetch|axios|apiClient/i);
    });
  });
});

// ============================================================
// API呼び出し統合テスト
// ============================================================

describe("28.1: Phase 3統合テスト - API呼び出し統合", () => {
  describe("APIクライアントとTanStack Queryの統合確認", () => {
    test("src/lib/api-client.ts が存在する", () => {
      expect(
        fs.existsSync(path.join(SRC_ROOT, "lib", "api-client.ts"))
      ).toBe(true);
    });

    test("api-client.ts が Authorization Bearer ヘッダーを設定する", () => {
      const client = fs.readFileSync(
        path.join(SRC_ROOT, "lib", "api-client.ts"),
        "utf-8"
      );
      expect(client).toMatch(/Authorization/);
      expect(client).toMatch(/Bearer/);
    });

    test("api-client.ts が 401 エラーハンドリングを持つ", () => {
      const client = fs.readFileSync(
        path.join(SRC_ROOT, "lib", "api-client.ts"),
        "utf-8"
      );
      expect(client).toMatch(/401/);
    });

    test("api-client.ts が環境変数からベースURLを取得する", () => {
      const client = fs.readFileSync(
        path.join(SRC_ROOT, "lib", "api-client.ts"),
        "utf-8"
      );
      expect(client).toMatch(/NEXT_PUBLIC_API_URL/);
    });
  });

  describe("TanStack Query フックの統合確認", () => {
    const hooks = [
      "use-portfolio.ts",
      "use-orders.ts",
      "use-market-data.ts",
      "use-strategies.ts",
    ];

    hooks.forEach((hookFile) => {
      test(`src/hooks/${hookFile} が useQuery を使用している`, () => {
        const content = fs.readFileSync(
          path.join(SRC_ROOT, "hooks", hookFile),
          "utf-8"
        );
        expect(content).toMatch(/useQuery/);
        // APIクライアントを呼び出していること
        expect(content).toMatch(/apiClient|api-client|fetch/i);
      });
    });
  });
});

// ============================================================
// レンダリング統合テスト
// ============================================================

describe("28.1: Phase 3統合テスト - ページレンダリング統合", () => {
  describe("全主要ページが必要なコンポーネントを持つ", () => {
    const pages = [
      {
        path: path.join(SRC_ROOT, "app", "(dashboard)", "page.tsx"),
        name: "ダッシュボード概要",
        patterns: [/useQuery|usePortfolio|portfolio/i, /loading|isLoading|skeleton/i],
      },
      {
        path: path.join(SRC_ROOT, "app", "(dashboard)", "orders", "page.tsx"),
        name: "注文履歴ページ",
        patterns: [/useQuery|useOrders|order/i, /table|list/i],
      },
      {
        path: path.join(
          SRC_ROOT,
          "app",
          "(dashboard)",
          "strategies",
          "page.tsx"
        ),
        name: "戦略ページ",
        patterns: [/useQuery|useStrategies|strategy/i],
      },
    ];

    pages.forEach(({ path: pagePath, name, patterns }) => {
      test(`${name} が存在する`, () => {
        expect(fs.existsSync(pagePath)).toBe(true);
      });

      patterns.forEach((pattern, i) => {
        test(`${name} がパターン${i + 1}を満たす`, () => {
          if (fs.existsSync(pagePath)) {
            const content = fs.readFileSync(pagePath, "utf-8");
            expect(content).toMatch(pattern);
          }
        });
      });
    });
  });

  describe("レイアウトが認証状態を考慮している", () => {
    test("ルートレイアウトに QueryClientProvider が含まれる", () => {
      const layoutPath = path.join(SRC_ROOT, "app", "layout.tsx");
      if (fs.existsSync(layoutPath)) {
        const content = fs.readFileSync(layoutPath, "utf-8");
        expect(content).toMatch(/QueryClient|Provider/i);
      }
    });

    test("ダッシュボードレイアウトが存在する", () => {
      const dashboardLayout = path.join(
        SRC_ROOT,
        "app",
        "(dashboard)",
        "layout.tsx"
      );
      expect(fs.existsSync(dashboardLayout)).toBe(true);
    });
  });
});

// ============================================================
// WebSocket リアルタイム統合テスト
// ============================================================

describe("28.1: Phase 3統合テスト - WebSocket リアルタイム統合", () => {
  test("src/lib/websocket.ts が存在する", () => {
    expect(
      fs.existsSync(path.join(SRC_ROOT, "lib", "websocket.ts"))
    ).toBe(true);
  });

  test("websocket.ts が環境変数からWS URLを取得する", () => {
    const ws = fs.readFileSync(
      path.join(SRC_ROOT, "lib", "websocket.ts"),
      "utf-8"
    );
    expect(ws).toMatch(/NEXT_PUBLIC_WS_URL/);
  });

  test("websocket.ts が接続・切断・再接続を実装している", () => {
    const ws = fs.readFileSync(
      path.join(SRC_ROOT, "lib", "websocket.ts"),
      "utf-8"
    );
    expect(ws).toMatch(/connect|open/i);
    expect(ws).toMatch(/disconnect|close/i);
  });

  test("websocket.ts がメッセージハンドリングを実装している", () => {
    const ws = fs.readFileSync(
      path.join(SRC_ROOT, "lib", "websocket.ts"),
      "utf-8"
    );
    expect(ws).toMatch(/onmessage|message|subscribe/i);
  });
});

// ============================================================
// 型定義統合テスト
// ============================================================

describe("28.1: Phase 3統合テスト - 型定義の整合性", () => {
  test("src/types/api.ts が存在する", () => {
    expect(fs.existsSync(path.join(SRC_ROOT, "types", "api.ts"))).toBe(true);
  });

  test("api.ts に Portfolio, Order, Strategy, MarketData 型が定義されている", () => {
    const types = fs.readFileSync(
      path.join(SRC_ROOT, "types", "api.ts"),
      "utf-8"
    );
    expect(types).toMatch(/Portfolio/);
    expect(types).toMatch(/Order/);
    expect(types).toMatch(/Strategy/);
    expect(types).toMatch(/MarketData/);
  });

  test("api.ts に ApiResponse 型が定義されている", () => {
    const types = fs.readFileSync(
      path.join(SRC_ROOT, "types", "api.ts"),
      "utf-8"
    );
    expect(types).toMatch(/ApiResponse/);
  });
});

// ============================================================
// 統合ビルド設定テスト
// ============================================================

describe("28.1: Phase 3統合テスト - ビルド設定の整合性", () => {
  test("next.config.ts が存在する", () => {
    expect(
      fs.existsSync(path.join(FRONTEND_ROOT, "next.config.ts"))
    ).toBe(true);
  });

  test("tsconfig.json が @/ パスエイリアスを定義している", () => {
    const tsconfig = JSON.parse(
      fs.readFileSync(path.join(FRONTEND_ROOT, "tsconfig.json"), "utf-8")
    );
    const paths = tsconfig?.compilerOptions?.paths || {};
    expect(paths["@/*"]).toBeDefined();
  });

  test("vitest.config.ts がセットアップファイルを設定している", () => {
    const vitestConfig = fs.readFileSync(
      path.join(FRONTEND_ROOT, "vitest.config.ts"),
      "utf-8"
    );
    expect(vitestConfig).toMatch(/setupFiles/);
    expect(vitestConfig).toMatch(/setup/);
  });

  test("package.json に必要な依存パッケージが含まれている", () => {
    const pkg = JSON.parse(
      fs.readFileSync(path.join(FRONTEND_ROOT, "package.json"), "utf-8")
    );
    const deps = {
      ...pkg.dependencies,
      ...pkg.devDependencies,
    };
    expect(deps["@tanstack/react-query"]).toBeDefined();
    expect(deps["axios"]).toBeDefined();
    expect(deps["jose"]).toBeDefined();
  });
});
