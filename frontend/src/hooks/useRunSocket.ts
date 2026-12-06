import { useEffect, useReducer, useState } from "react";
import { wsUrl } from "../api/client";
import type { WsMessage } from "../api/types";
import { initialLiveState, runSocketReducer, type RunLiveState } from "./runSocketReducer";

const FINAL = new Set(["finished", "stopped", "failed"]);

/** Live view of one run over /ws/runs/{id}; reconnects with backoff while the run is not final. */
export function useRunSocket(runId: string | null): RunLiveState & { connected: boolean } {
  const [state, dispatch] = useReducer(runSocketReducer, initialLiveState);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    dispatch({ type: "reset" });
    if (!runId) return;
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let pinger: ReturnType<typeof setInterval> | undefined;
    let attempt = 0;
    let closedByUs = false;
    let final = false;

    const connect = () => {
      socket = new WebSocket(wsUrl(`/ws/runs/${runId}`));
      socket.onopen = () => {
        attempt = 0;
        setConnected(true);
        pinger = setInterval(() => socket?.readyState === WebSocket.OPEN && socket.send('{"type":"ping"}'), 25000);
      };
      socket.onmessage = (event) => {
        const msg = JSON.parse(event.data) as WsMessage;
        if (msg.type === "run.status" && FINAL.has(msg.data.status)) final = true;
        dispatch(msg);
      };
      socket.onclose = (event) => {
        setConnected(false);
        clearInterval(pinger);
        if (closedByUs || final || event.code === 4401 || event.code === 4404) return;
        attempt += 1;
        timer = setTimeout(connect, Math.min(10000, 500 * 2 ** attempt));
      };
    };
    connect();
    return () => {
      closedByUs = true;
      clearTimeout(timer);
      clearInterval(pinger);
      socket?.close();
    };
  }, [runId]);

  return { ...state, connected };
}
