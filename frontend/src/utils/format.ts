import type { ControllerType, DecisionSource, ObservationSource, RunStatus } from "../api/types";

export const STATUS_LABEL: Record<RunStatus, string> = {
  queued: "Đang chờ",
  running: "Đang chạy",
  paused: "Tạm dừng",
  stopping: "Đang dừng",
  finished: "Hoàn tất",
  stopped: "Đã dừng",
  failed: "Lỗi",
};

export const STATUS_COLOR: Record<RunStatus, string> = {
  queued: "bg-slate-100 text-black",
  running: "bg-green-100 text-black",
  paused: "bg-amber-100 text-black",
  stopping: "bg-amber-100 text-black",
  finished: "bg-blue-100 text-black",
  stopped: "bg-slate-200 text-black",
  failed: "bg-red-100 text-black",
};

export const CONTROLLER_LABEL: Record<ControllerType, string> = {
  llm: "LLM (LA-Light)",
  maxpressure: "Max-Pressure",
  fixtime: "Đèn cố định",
  manual: "Thủ công",
};

export const OBS_LABEL: Record<ObservationSource, string> = {
  detector: "Cảm biến vòng từ",
  camera: "Camera",
  fused: "Cảm biến + camera",
};

export const SOURCE_LABEL: Record<DecisionSource, string> = {
  llm: "LLM",
  traditional_fallback: "LLM lỗi, dùng MP",
  maxpressure: "Max-Pressure",
  fixtime: "Cố định",
  manual: "Thủ công",
  manual_override: "Can thiệp",
};

export const SOURCE_COLOR: Record<DecisionSource, string> = {
  llm: "bg-violet-100 text-black",
  traditional_fallback: "bg-amber-100 text-black",
  maxpressure: "bg-sky-100 text-black",
  fixtime: "bg-slate-100 text-black",
  manual: "bg-slate-100 text-black",
  manual_override: "bg-rose-100 text-black",
};

const TURN: Record<string, string> = { l: "rẽ trái", s: "đi thẳng", r: "rẽ phải" };

/** "E0--s" -> { edge: "E0", turn: "s" } */
export function splitMovement(movement: string): { edge: string; turn: string } {
  const index = movement.lastIndexOf("--");
  return { edge: movement.slice(0, index), turn: movement.slice(index + 2) };
}

export function movementLabel(movement: string): string {
  const { edge, turn } = splitMovement(movement);
  return `${edge} ${TURN[turn] ?? turn}`;
}

export function formatSimTime(seconds: number | null | undefined): string {
  if (seconds == null) return "–";
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  return new Date(iso).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" });
}

export function fmt(value: number | null | undefined, digits = 1, suffix = ""): string {
  return value == null ? "–" : `${value.toFixed(digits)}${suffix}`;
}

/** Green (0%), amber, red (>= 60%) for occupancy fills. */
export function occupancyColor(value: number | null | undefined): string {
  if (value == null) return "#cbd5e1";
  if (value < 15) return "#22c55e";
  if (value < 35) return "#a3e635";
  if (value < 60) return "#f59e0b";
  return "#ef4444";
}

export function phaseSums(phaseMovements: Record<string, string[]>, occupancy: Record<string, number | null>) {
  return Object.fromEntries(
    Object.entries(phaseMovements).map(([phase, movements]) => [
      phase,
      Math.round(movements.reduce((sum, m) => sum + (occupancy[m] ?? 0), 0) * 10) / 10,
    ]),
  );
}
