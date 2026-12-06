import { render, screen } from "@testing-library/react";
import type { IntersectionState, RunStatic, WsMessage } from "../api/types";
import IntersectionView, { layoutLanes, sideForEdges } from "../components/IntersectionView";
import OccupancyBars from "../components/OccupancyBars";
import { initialLiveState, runSocketReducer } from "../hooks/runSocketReducer";
import { phaseSums, splitMovement } from "../utils/format";

const STATIC: RunStatic = {
  scenario: "4way",
  controller: "llm",
  observation_source: "detector",
  phase_count: 4,
  phase_movements: { "0": ["-E1--s", "E0--s"], "1": ["-E1--l", "E0--l"], "2": ["-E3--s", "E2--s"], "3": ["-E3--l", "E2--l"] },
  movements: ["-E1--l", "-E1--s", "-E3--l", "-E3--s", "E0--l", "E0--s", "E2--l", "E2--s"],
  layout: {},
};

const STATE: IntersectionState = {
  sim_time: 30,
  current_phase_id: 0,
  occupancy: { "E0--s": 40, "-E1--s": 10, "E2--s": null },
  occupancy_source: "detector",
  detector_state: { "E2--s": "Not Work" },
  emergency_vehicles: [{ id: "amb", movement_id: "E0--l", distance_to_junction_m: 50, serving_phases: [1] }],
  accidents: [],
  blocked_movements: [],
  camera: null,
};

const env = <T extends WsMessage["type"]>(type: T, data: unknown) => ({ type, run_id: "run_1", ts: "2026-01-01T00:00:00Z", data }) as WsMessage;

describe("utils", () => {
  it("splits movement ids with negative edges", () => {
    expect(splitMovement("-E1--l")).toEqual({ edge: "-E1", turn: "l" });
  });
  it("sums occupancy per phase, unknown readings as 0", () => {
    expect(phaseSums(STATIC.phase_movements, STATE.occupancy)).toMatchObject({ "0": 50, "2": 0 });
  });
});

describe("intersection layout", () => {
  it("places known 4way edges like the mock camera", () => {
    expect(sideForEdges("4way", ["E0", "-E1", "E2", "-E3"])).toEqual({ E0: "west", "-E1": "east", E2: "north", "-E3": "south" });
  });
  it("assigns free sides to unknown edges", () => {
    expect(sideForEdges("3way", ["E0", "X9"])).toEqual({ E0: "west", X9: "north" });
  });
  it("creates one lane per movement inside the canvas", () => {
    const lanes = layoutLanes(STATIC);
    expect(lanes).toHaveLength(8);
    for (const lane of lanes) {
      expect(lane.rect.x).toBeGreaterThanOrEqual(0);
      expect(lane.rect.x + lane.rect.w).toBeLessThanOrEqual(400);
    }
  });
  it("renders the phase and marks the ambulance lane without icons", () => {
    const { container } = render(<IntersectionView staticInfo={STATIC} state={STATE} phaseId={1} />);
    expect(screen.getByText("Pha 1")).toBeInTheDocument();
    expect(container.querySelectorAll("[data-emergency]")).toHaveLength(1);
    expect(screen.getByText(/E0 rẽ trái .*có xe ưu tiên/)).toBeInTheDocument();
  });
});

describe("occupancy bars", () => {
  it("shows broken detectors and served movements", () => {
    render(<OccupancyBars staticInfo={STATIC} state={STATE} phaseId={0} />);
    expect(screen.getByText("hỏng")).toBeInTheDocument();
    expect(screen.getByText("40.0%")).toBeInTheDocument();
  });
});

describe("run socket reducer", () => {
  it("tracks status, state, decisions, alerts and summary", () => {
    let s = runSocketReducer(initialLiveState, env("run.status", { status: "running", error: null }));
    s = runSocketReducer(s, env("run.static", STATIC));
    s = runSocketReducer(s, env("step.state", STATE));
    const decision = { step: 0, sim_time: 30, phase_id: 1, source: "llm", explanation: "x", mp_phase_id: 0, matches_mp: false,
      tool_calls: [], llm_latency_ms: 1, override: null };
    s = runSocketReducer(s, env("step.decision", decision));
    s = runSocketReducer(s, env("step.decision", decision)); // duplicate after reconnect is ignored
    s = runSocketReducer(s, env("event.alert", { level: "warning", code: "ACCIDENT", message: "m" }));
    expect(s.status).toBe("running");
    expect(s.decisions).toHaveLength(1);
    expect(s.history[0].phase_id).toBe(1);
    expect(s.alerts[0].code).toBe("ACCIDENT");
    s = runSocketReducer(s, env("run.summary", { run_id: "run_1", status: "finished", final_sim_time: 60, steps: 1,
      llm_decisions: 1, fallbacks: 0, overrides: 0, tripinfo_path: null, error: null, metrics: {} }));
    expect(s.status).toBe("finished");
    expect(runSocketReducer(s, { type: "reset" })).toEqual(initialLiveState);
  });
});
