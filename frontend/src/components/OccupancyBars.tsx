import type { IntersectionState, RunStatic } from "../api/types";
import { movementLabel, occupancyColor } from "../utils/format";

export default function OccupancyBars({ staticInfo, state, phaseId }: {
  staticInfo: RunStatic;
  state: IntersectionState | null;
  phaseId: number | null;
}) {
  const served = new Set(phaseId == null ? [] : staticInfo.phase_movements[String(phaseId)] ?? []);
  const camera = state?.camera;
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs text-black">
        <span>
          Nguồn: <b>{state?.occupancy_source === "camera" ? "camera" : "cảm biến"}</b>
        </span>
        {camera && (
          <span>
            Camera: <b>{camera.status}</b>
          </span>
        )}
      </div>
      {staticInfo.movements.map((movement) => {
        const value = state?.occupancy[movement] ?? null;
        const failed = state?.detector_state[movement] === "Not Work";
        const cam = camera?.movements?.[movement];
        return (
          <div key={movement} className="grid grid-cols-[110px_1fr_64px] items-center gap-2 text-xs">
            <span className={`truncate ${served.has(movement) ? "font-bold underline" : ""}`} title={movement}>
              {movementLabel(movement)}
            </span>
            <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
              <div className="h-full rounded-full transition-all duration-500"
                style={{ width: `${Math.min(100, value ?? 0)}%`, background: occupancyColor(value) }} />
            </div>
            <span className="text-right tabular-nums text-black">
              {value == null ? (failed ? "hỏng" : "–") : `${value.toFixed(1)}%`}
              {cam && state?.occupancy_source !== "camera" ? (
                <span className="block text-[10px] text-black">cam {cam.vehicle_count} xe</span>
              ) : null}
            </span>
          </div>
        );
      })}
    </div>
  );
}
