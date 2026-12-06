/**
 * REST types come from contracts/openapi.json (generated: `npm run gen:api`).
 * WebSocket types mirror contracts/ws_messages.schema.json.
 * Do not hand-edit schema.d.ts; change the backend schemas and re-export instead.
 */
import type { components } from "./schema";

type S = components["schemas"];
export type UserOut = S["UserOut"];
export type Role = UserOut["role"];
export type TokenResponse = S["TokenResponse"];
export type UserCreate = S["UserCreate"];
export type UserUpdate = S["UserUpdate"];
export type LLMProfileOut = S["LLMProfileOut"];
export type LLMProfileCreate = S["LLMProfileCreate"];
export type LLMProfileUpdate = S["LLMProfileUpdate"];
export type LLMTestResult = S["LLMTestResult"];
export type CameraOut = S["CameraOut"];
export type CameraCreate = S["CameraCreate"];
export type CameraUpdate = S["CameraUpdate"];
export type RoiIn = S["RoiIn"];
export type CameraObservationOut = S["CameraObservation"];
export type LocationOut = S["LocationOut"];
export type LocationCreate = S["LocationCreate"];
export type LocationUpdate = S["LocationUpdate"];
export type ScenarioOut = S["ScenarioOut"];
export type EventConfigCreate = S["EventConfigCreate"];
export type EventConfigDetail = S["EventConfigDetail"];
export type RunCreate = S["RunCreate"];
export type RunOut = S["RunOut"];
export type RunDetail = S["RunDetail"];
export type RunList = S["RunList"];
export type StepOut = S["StepOut"];
export type StepList = S["StepList"];
export type OverrideLogOut = S["OverrideLogOut"];
export type CompareRow = S["CompareRow"];
export type CompareResult = S["CompareResult"];
export type Health = S["Health"];
export type RunStatus = RunOut["status"];
export type ControllerType = RunOut["controller"];
export type ObservationSource = RunOut["observation_source"];

// ---- WebSocket (contracts/ws_messages.schema.json) ----
export interface RunStatic {
  scenario: "3way" | "4way";
  controller: ControllerType;
  observation_source: ObservationSource;
  phase_count: number;
  phase_movements: Record<string, string[]>;
  permissive_movements?: Record<string, string[]>;
  movements: string[];
  layout: Record<string, { direction: string | null; number_of_lanes: number | null; lane_ids: string[] }>;
  control_constraints?: Record<string, unknown>;
  mock?: boolean;
}

export interface CameraObservation {
  camera_id?: string | null;
  captured_at?: string | null;
  status: "ok" | "degraded" | "offline";
  fps?: number | null;
  total_detections?: number | null;
  error?: string | null;
  movements: Record<string, { vehicle_count: number; occupancy_est: number; classes?: Record<string, number> }>;
}

export interface EmergencyVehicle {
  id: string;
  vehicle_type?: string | null;
  movement_id: string | null;
  distance_to_junction_m: number | null;
  speed_mps?: number | null;
  waiting_time_s?: number | null;
  serving_phases: number[];
  eligible_phases?: number[];
  priority?: number;
}

export interface Accident {
  id: string;
  edge_id: string;
  lane_id: string;
  lane_index: number;
  type?: string;
  inserted: boolean;
  affected_movements: string[];
}

export interface IntersectionState {
  sim_time: number;
  current_phase_id: number | null;
  occupancy: Record<string, number | null>;
  occupancy_source: "detector" | "camera";
  detector_state: Record<string, "Work" | "Not Work">;
  emergency_vehicles: EmergencyVehicle[];
  accidents: Accident[];
  blocked_movements: string[];
  camera: CameraObservation | null;
}

export type DecisionSource = "llm" | "traditional_fallback" | "maxpressure" | "fixtime" | "manual" | "manual_override";

export interface Decision {
  step: number;
  sim_time: number;
  phase_id: number;
  source: DecisionSource;
  explanation: string;
  mp_phase_id: number | null;
  matches_mp: boolean | null;
  tool_calls: { name: string; arguments?: Record<string, unknown>; success: boolean; latency_ms: number }[];
  llm_latency_ms: number;
  decision_latency_ms?: number;
  override: { user_id: string; remaining_steps: number } | null;
}

export interface Alert {
  level: "info" | "warning" | "error";
  code: "LLM_FALLBACK" | "CAMERA_OFFLINE" | "EMERGENCY_APPROACHING" | "ACCIDENT" | "SENSOR_FAILURE" | "OVERRIDE";
  message: string;
  details?: Record<string, unknown>;
}

export interface RunSummary {
  run_id: string;
  status: "finished" | "stopped" | "failed";
  final_sim_time: number;
  steps: number;
  llm_decisions: number;
  fallbacks: number;
  overrides: number;
  tripinfo_path: string | null;
  error: string | null;
  termination_reason?: string | null;
  metrics: Record<string, unknown>;
}

interface Envelope<T extends string, D> {
  type: T;
  run_id: string;
  ts: string;
  data: D;
}

export type WsMessage =
  | Envelope<"run.status", { status: RunStatus; error: string | null }>
  | Envelope<"run.static", RunStatic>
  | Envelope<"step.state", IntersectionState>
  | Envelope<"step.decision", Decision>
  | Envelope<"event.alert", Alert>
  | Envelope<"run.summary", RunSummary>
  | { type: "pong" };
