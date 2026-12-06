import type { IntersectionState, RunStatic } from "../api/types";
import { movementLabel, occupancyColor, splitMovement } from "../utils/format";

const SIZE = 400;
const MID = SIZE / 2;
const LANE = 13;
const LO = MID - 3 * LANE - 1;
const HI = MID + 3 * LANE + 1;
type Side = "west" | "east" | "north" | "south";
const SIDES: Side[] = ["west", "east", "north", "south"];

// Same approach placement as the mock camera (vision/sources.py) so both views match.
const KNOWN_SIDES: Record<string, Record<string, Side>> = {
  "4way": { E0: "west", "-E1": "east", E2: "north", "-E3": "south" },
  "3way": { E0: "west", "-E1": "east", E2: "south" },
};

const ROAD = "#94a3b8";
const EMERGENCY_STROKE = "#1d4ed8";

interface Lane {
  movement: string;
  side: Side;
  rect: { x: number; y: number; w: number; h: number };
  stop: { x: number; y: number };
}

export function sideForEdges(scenario: string, edges: string[]): Record<string, Side> {
  const known = KNOWN_SIDES[scenario] ?? {};
  const result: Record<string, Side> = {};
  const free = SIDES.filter((side) => !Object.values(known).includes(side));
  for (const edge of edges) result[edge] = known[edge] ?? free.shift() ?? "west";
  return result;
}

export function layoutLanes(staticInfo: RunStatic): Lane[] {
  const edges = [...new Set(staticInfo.movements.map((m) => splitMovement(m).edge))];
  const sides = sideForEdges(staticInfo.scenario, edges);
  return staticInfo.movements.map((movement) => {
    const { edge, turn } = splitMovement(movement);
    const side = sides[edge];
    const slot = Math.max(0, "lsr".indexOf(turn));
    let rect;
    if (side === "west") rect = { x: 0, y: MID + slot * LANE, w: LO, h: LANE };
    else if (side === "east") rect = { x: HI, y: MID - (slot + 1) * LANE, w: SIZE - HI, h: LANE };
    else if (side === "north") rect = { x: MID - (slot + 1) * LANE, y: 0, w: LANE, h: LO };
    else rect = { x: MID + slot * LANE, y: HI, w: LANE, h: SIZE - HI };
    const cx = rect.x + rect.w / 2;
    const cy = rect.y + rect.h / 2;
    const stop =
      side === "west" ? { x: LO - 6, y: cy } : side === "east" ? { x: HI + 6, y: cy } : side === "north" ? { x: cx, y: LO - 6 } : { x: cx, y: HI + 6 };
    return { movement, side, rect, stop };
  });
}

export default function IntersectionView({ staticInfo, state, phaseId }: {
  staticInfo: RunStatic;
  state: IntersectionState | null;
  phaseId: number | null;
}) {
  const lanes = layoutLanes(staticInfo);
  const green = new Set(phaseId == null ? [] : staticInfo.phase_movements[String(phaseId)] ?? []);
  const permissive = new Set(phaseId == null ? [] : staticInfo.permissive_movements?.[String(phaseId)] ?? []);
  const emergency = new Map((state?.emergency_vehicles ?? []).map((v) => [v.movement_id, v]));
  const accidentMovements = new Set((state?.accidents ?? []).filter((a) => a.inserted).flatMap((a) => a.affected_movements));
  const sidesUsed = new Set(lanes.map((l) => l.side));
  const edgeLabels = new Map<string, Lane>();
  for (const lane of lanes) {
    const edge = splitMovement(lane.movement).edge;
    if (!edgeLabels.has(edge) || splitMovement(lane.movement).turn === "s") edgeLabels.set(edge, lane);
  }

  return (
    <svg viewBox={`0 0 ${SIZE} ${SIZE}`} className="h-auto w-full max-w-[420px]" role="img" aria-label="Sơ đồ nút giao">
      <rect width={SIZE} height={SIZE} rx={14} fill="#dcfce7" />
      {(sidesUsed.has("west") || sidesUsed.has("east")) && <rect x={0} y={LO} width={SIZE} height={HI - LO} fill={ROAD} />}
      {sidesUsed.has("north") && <rect x={LO} y={0} width={HI - LO} height={MID} fill={ROAD} />}
      {sidesUsed.has("south") && <rect x={LO} y={MID} width={HI - LO} height={MID} fill={ROAD} />}
      <rect x={LO} y={LO} width={HI - LO} height={HI - LO} fill={ROAD} />
      <rect x={MID - 30} y={MID - 12} width={60} height={24} rx={4} fill="#fff" stroke="#000" />
      <text x={MID} y={MID + 5} textAnchor="middle" fontSize={14} fontWeight={700} fill="#000">
        {phaseId == null ? "–" : `Pha ${phaseId}`}
      </text>

      {lanes.map((lane) => {
        const value = state?.occupancy[lane.movement];
        const unknown = state != null && value == null;
        const isGreen = green.has(lane.movement);
        const hasEmergency = emergency.has(lane.movement);
        const hasAccident = accidentMovements.has(lane.movement);
        const notes = [hasEmergency && "có xe ưu tiên", hasAccident && "có sự cố"].filter(Boolean).join(", ");
        return (
          <g key={lane.movement} data-emergency={hasEmergency || undefined} data-accident={hasAccident || undefined}>
            <title>
              {`${movementLabel(lane.movement)} (${lane.movement}): ${value == null ? "không có dữ liệu" : value.toFixed(1) + "%"}${notes ? ", " + notes : ""}`}
            </title>
            <rect x={lane.rect.x + 1} y={lane.rect.y + 1} width={lane.rect.w - 2} height={lane.rect.h - 2} rx={2}
              fill={occupancyColor(value)} opacity={state ? 0.85 : 0.25} />
            {hasEmergency && (
              <rect x={lane.rect.x + 1} y={lane.rect.y + 1} width={lane.rect.w - 2} height={lane.rect.h - 2} rx={2}
                fill="none" stroke={EMERGENCY_STROKE} strokeWidth={3} />
            )}
            {hasAccident && (
              <rect x={lane.rect.x + 2} y={lane.rect.y + 2} width={lane.rect.w - 4} height={lane.rect.h - 4} rx={2}
                fill="none" stroke="#000" strokeWidth={2} strokeDasharray="5 3" />
            )}
            {unknown && (
              <text x={(lane.rect.x + lane.rect.w / 2)} y={lane.rect.y + lane.rect.h / 2 + 4} textAnchor="middle" fontSize={10} fill="#000">?</text>
            )}
            <circle cx={lane.stop.x} cy={lane.stop.y} r={4.5} stroke="#000" strokeWidth={1}
              fill={isGreen ? (permissive.has(lane.movement) ? "#86efac" : "#22c55e") : "#ef4444"} />
          </g>
        );
      })}

      {[...edgeLabels.entries()].map(([edge, lane]) => {
        const offset = 30;
        const pos =
          lane.side === "west" ? { x: 30, y: LO - 8 } : lane.side === "east" ? { x: SIZE - 30, y: HI + 16 } :
          lane.side === "north" ? { x: HI + offset - 18, y: 24 } : { x: LO - offset + 12, y: SIZE - 16 };
        return (
          <text key={edge} x={pos.x} y={pos.y} textAnchor="middle" fontSize={11} fontWeight={600} fill="#000">
            {edge}
          </text>
        );
      })}
    </svg>
  );
}
