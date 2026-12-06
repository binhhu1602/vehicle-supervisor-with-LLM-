import type { Alert, Decision, IntersectionState, RunStatic, RunStatus, RunSummary, WsMessage } from "../api/types";

export const MAX_DECISIONS = 200;
export const MAX_HISTORY = 120;
export const MAX_ALERTS = 50;

export interface RunLiveState {
  status: RunStatus | null;
  error: string | null;
  static: RunStatic | null;
  state: IntersectionState | null;
  decisions: Decision[]; // newest first
  history: { state: IntersectionState; phase_id: number | null }[]; // oldest first
  alerts: (Alert & { ts: string })[]; // newest first
  summary: RunSummary | null;
}

export const initialLiveState: RunLiveState = {
  status: null,
  error: null,
  static: null,
  state: null,
  decisions: [],
  history: [],
  alerts: [],
  summary: null,
};

export function runSocketReducer(prev: RunLiveState, msg: WsMessage | { type: "reset" }): RunLiveState {
  switch (msg.type) {
    case "reset":
      return initialLiveState;
    case "run.status":
      return { ...prev, status: msg.data.status, error: msg.data.error };
    case "run.static":
      return { ...prev, static: msg.data };
    case "step.state": {
      const history = [...prev.history, { state: msg.data, phase_id: null }];
      return { ...prev, state: msg.data, history: history.slice(-MAX_HISTORY) };
    }
    case "step.decision": {
      if (prev.decisions[0]?.step === msg.data.step) return prev; // replayed on reconnect
      const history = prev.history.slice();
      const last = history[history.length - 1];
      if (last && last.state.sim_time === msg.data.sim_time) history[history.length - 1] = { ...last, phase_id: msg.data.phase_id };
      return { ...prev, decisions: [msg.data, ...prev.decisions].slice(0, MAX_DECISIONS), history };
    }
    case "event.alert":
      return { ...prev, alerts: [{ ...msg.data, ts: msg.ts }, ...prev.alerts].slice(0, MAX_ALERTS) };
    case "run.summary":
      return { ...prev, summary: msg.data, status: msg.data.status };
    default:
      return prev;
  }
}
