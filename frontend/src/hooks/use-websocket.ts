/**
 * WebSocket接続フック
 *
 * - マウント時に接続、アンマウント時に切断
 * - 接続状態 (isConnected) をリアクティブに返す
 * - チャンネル購読のクリーンアップを自動化
 */

"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import {
  WebSocketManager,
  getWebSocketManager,
  type WebSocketChannel,
  type WebSocketEventHandler,
  type ConnectionState,
} from "@/lib/websocket";

// ---------------------------------------------------------------------------
// useWebSocket: 接続状態管理フック
// ---------------------------------------------------------------------------

interface UseWebSocketOptions {
  /** 自動接続しない場合は false を指定 (デフォルト: true) */
  autoConnect?: boolean;
  /** 専用インスタンスを使う場合に指定 (デフォルト: シングルトン) */
  manager?: WebSocketManager;
}

interface UseWebSocketReturn {
  isConnected: boolean;
  connectionState: ConnectionState;
  connect: () => void;
  disconnect: () => void;
  subscribe: (
    channel: WebSocketChannel,
    handler: WebSocketEventHandler
  ) => () => void;
}

export function useWebSocket(
  options: UseWebSocketOptions = {}
): UseWebSocketReturn {
  const { autoConnect = true, manager: managerProp } = options;
  const manager = managerProp ?? getWebSocketManager();

  const [connectionState, setConnectionState] = useState<ConnectionState>(
    manager.getState()
  );

  useEffect(() => {
    // 接続状態の変化をリスン
    const unsubState = manager.onStateChange(setConnectionState);

    if (autoConnect) {
      manager.connect();
    }

    return () => {
      unsubState();
      // シングルトンは切断しない（他のコンポーネントが使用中の可能性）
      if (managerProp) {
        manager.disconnect();
      }
    };
  }, [autoConnect, manager, managerProp]);

  const connect = useCallback(() => manager.connect(), [manager]);
  const disconnect = useCallback(() => manager.disconnect(), [manager]);
  const subscribe = useCallback(
    (channel: WebSocketChannel, handler: WebSocketEventHandler) =>
      manager.subscribe(channel, handler),
    [manager]
  );

  return {
    isConnected: connectionState === "connected",
    connectionState,
    connect,
    disconnect,
    subscribe,
  };
}

// ---------------------------------------------------------------------------
// useWebSocketChannel: 特定チャンネルのデータ受信フック
// ---------------------------------------------------------------------------

interface UseWebSocketChannelOptions<T> {
  channel: WebSocketChannel;
  /** 初期値 */
  initialData?: T;
  /** データを受け取った際の変換関数 */
  transform?: (raw: unknown) => T;
}

interface UseWebSocketChannelReturn<T> {
  data: T | undefined;
  isConnected: boolean;
  connectionState: ConnectionState;
}

export function useWebSocketChannel<T>(
  options: UseWebSocketChannelOptions<T>
): UseWebSocketChannelReturn<T> {
  const { channel, initialData, transform } = options;
  const [data, setData] = useState<T | undefined>(initialData);
  const { isConnected, connectionState, subscribe } = useWebSocket();
  const transformRef = useRef(transform);
  transformRef.current = transform;

  useEffect(() => {
    const handler: WebSocketEventHandler = (raw) => {
      const processed = transformRef.current
        ? transformRef.current(raw)
        : (raw as T);
      setData(processed);
    };

    const unsubscribe = subscribe(channel, handler);
    return unsubscribe;
  }, [channel, subscribe]);

  return { data, isConnected, connectionState };
}

// ---------------------------------------------------------------------------
// useRealtimeTicker: リアルタイムティッカーフック
// ---------------------------------------------------------------------------

import type { Ticker } from "@/types/api";

export function useRealtimeTicker(symbol: string): {
  ticker: Ticker | undefined;
  isConnected: boolean;
} {
  const { data: ticker, isConnected } = useWebSocketChannel<Ticker>({
    channel: "ticker",
    transform: (raw) => {
      const msg = raw as { symbol?: string } & Ticker;
      // シンボルが一致するデータのみ使用
      if (symbol && msg.symbol !== symbol) return undefined as unknown as Ticker;
      return msg;
    },
  });

  return { ticker, isConnected };
}
