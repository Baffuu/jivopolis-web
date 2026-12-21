import { useEffect, useRef } from "react";
import { getInitData } from "./telegram";

export interface RealtimeEvent {
  type: string;
  data?: Record<string, unknown>;
  ts?: string;
}

/**
 * Authenticated fetch-based SSE client so Telegram initData stays in headers
 * (never exposed in URL query strings). Reconnects gently on transient drops.
 */
export function useRealtimeStream(
  enabled: boolean,
  onEvent: (ev: RealtimeEvent) => void
): void {
  const cbRef = useRef(onEvent);
  cbRef.current = onEvent;

  useEffect(() => {
    if (!enabled || typeof fetch === "undefined") return;
    let stopped = false;
    let retryMs = 2000;
    let activeAbort: AbortController | null = null;
    let timer: number | null = null;

    const connect = async () => {
      if (stopped) return;
      activeAbort = new AbortController();
      try {
        const headers: Record<string, string> = { Accept: "text/event-stream" };
        const initData = getInitData();
        if (initData) headers["X-Telegram-Init-Data"] = initData;

        const res = await fetch("/api/events/stream", {
          headers,
          signal: activeAbort.signal,
          cache: "no-store",
        });
        if (!res.ok || !res.body) {
          throw new Error(`SSE HTTP ${res.status}`);
        }
        retryMs = 2000;
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!stopped) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";
          for (const frame of frames) {
            for (const rawLine of frame.split("\n")) {
              const line = rawLine.trim();
              if (!line.startsWith("data:")) continue;
              const jsonStr = line.slice(5).trim();
              if (!jsonStr) continue;
              try {
                const parsed = JSON.parse(jsonStr) as RealtimeEvent;
                if (parsed && parsed.type && parsed.type !== "connected") {
                  cbRef.current(parsed);
                }
              } catch {
                // ignore malformed frame
              }
            }
          }
        }
      } catch {
        // transient disconnect or abort
      }
      if (!stopped) {
        timer = window.setTimeout(() => void connect(), retryMs);
        retryMs = Math.min(15000, Math.round(retryMs * 1.6));
      }
    };

    void connect();
    return () => {
      stopped = true;
      if (timer !== null) window.clearTimeout(timer);
      activeAbort?.abort();
    };
  }, [enabled]);
}
