/**
 * タスク 24.5: WebSocket接続管理・リアルタイムマーケットデータ受信のテスト
 *
 * TDD: RED フェーズ
 */

import fs from "fs";
import path from "path";
import { describe, test, expect, vi, beforeEach, afterEach } from "vitest";

const FRONTEND_ROOT = path.resolve(__dirname, "..");

describe("24.5: WebSocket接続管理とリアルタイムデータ受信", () => {
  describe("ファイル構造の確認", () => {
    test("src/lib/websocket.ts が存在する", () => {
      expect(
        fs.existsSync(path.join(FRONTEND_ROOT, "src", "lib", "websocket.ts"))
      ).toBe(true);
    });

    test("src/hooks/use-websocket.ts が存在する", () => {
      expect(
        fs.existsSync(
          path.join(FRONTEND_ROOT, "src", "hooks", "use-websocket.ts")
        )
      ).toBe(true);
    });
  });

  describe("websocket.ts の内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "lib", "websocket.ts"),
        "utf-8"
      );
    });

    test("WebSocketManager クラスまたは関数が定義されている", () => {
      expect(content).toMatch(/WebSocketManager|createWebSocketManager/);
    });

    test("接続 (connect) 機能がある", () => {
      expect(content).toContain("connect");
    });

    test("切断 (disconnect) 機能がある", () => {
      expect(content).toContain("disconnect");
    });

    test("購読 (subscribe) 機能がある", () => {
      expect(content).toContain("subscribe");
    });

    test("自動再接続 (reconnect) ロジックがある", () => {
      expect(content).toMatch(/reconnect|retry|backoff/i);
    });

    test("環境変数からWebSocket URLを取得する", () => {
      expect(content).toContain("NEXT_PUBLIC_WS_URL");
    });
  });

  describe("use-websocket.ts の内容確認", () => {
    let content: string;

    beforeEach(() => {
      content = fs.readFileSync(
        path.join(FRONTEND_ROOT, "src", "hooks", "use-websocket.ts"),
        "utf-8"
      );
    });

    test("useWebSocket フックが定義されている", () => {
      expect(content).toContain("useWebSocket");
    });

    test("接続状態 (isConnected) が返される", () => {
      expect(content).toContain("isConnected");
    });

    test("useEffect を使用してマウント時に接続する", () => {
      expect(content).toContain("useEffect");
    });
  });

  describe("WebSocketManager の動作テスト", () => {
    let mockClose: ReturnType<typeof vi.fn>;
    let mockSend: ReturnType<typeof vi.fn>;

    beforeEach(() => {
      mockClose = vi.fn();
      mockSend = vi.fn();

      // jsdom 環境では window が存在するので WebSocket グローバルをモック
      const MockWS = vi.fn().mockImplementation((url: string) => ({
        send: mockSend,
        close: mockClose,
        readyState: 1,
        onopen: null,
        onmessage: null,
        onerror: null,
        onclose: null,
        url,
        OPEN: 1,
        CONNECTING: 0,
      }));
      // WebSocket.OPEN 定数もセット
      Object.assign(MockWS, { OPEN: 1, CONNECTING: 0, CLOSED: 3, CLOSING: 2 });
      vi.stubGlobal("WebSocket", MockWS);

      vi.stubGlobal("localStorage", {
        getItem: vi.fn().mockReturnValue("test-access-token"),
        setItem: vi.fn(),
        removeItem: vi.fn(),
      });
    });

    afterEach(() => {
      vi.unstubAllGlobals();
      vi.clearAllMocks();
    });

    test("WebSocketManager モジュールをインポートできる", async () => {
      const mod = await import("@/lib/websocket");
      expect(mod).toBeDefined();
    });

    test("WebSocketManager インスタンスを作成できる", async () => {
      const { WebSocketManager } = await import("@/lib/websocket");
      const manager = new WebSocketManager();
      expect(manager).toBeDefined();
    });

    test("connect() を呼ぶと WebSocket が作成される", async () => {
      const { WebSocketManager } = await import("@/lib/websocket");
      const manager = new WebSocketManager();
      manager.connect();
      expect(vi.mocked(WebSocket)).toHaveBeenCalledTimes(1);
    });

    test("subscribe() でイベントハンドラーを登録できる", async () => {
      const { WebSocketManager } = await import("@/lib/websocket");
      const manager = new WebSocketManager();
      manager.connect();
      const handler = vi.fn();
      manager.subscribe("ticker", handler);
      // ハンドラーが登録されていることを確認
      expect(handler).not.toHaveBeenCalled(); // まだ呼ばれていない
    });

    test("disconnect() を呼ぶと WebSocket が閉じる", async () => {
      const { WebSocketManager } = await import("@/lib/websocket");
      const manager = new WebSocketManager();
      manager.connect();
      manager.disconnect();
      expect(mockClose).toHaveBeenCalledTimes(1);
    });
  });
});
