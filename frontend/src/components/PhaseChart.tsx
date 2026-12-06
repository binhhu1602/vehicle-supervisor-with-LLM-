import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { IntersectionState } from "../api/types";
import { formatSimTime, phaseSums } from "../utils/format";

const COLORS = ["#2563eb", "#16a34a", "#d97706", "#9333ea", "#dc2626", "#0891b2"];

/** Summed occupancy of each phase's movements over time, plus the chosen phase. */
export default function PhaseChart({ history, phaseMovements, height = 220 }: {
  history: { state: IntersectionState; phase_id: number | null }[];
  phaseMovements: Record<string, string[]>;
  height?: number;
}) {
  const phases = Object.keys(phaseMovements);
  const data = history.map(({ state, phase_id }) => ({
    t: state.sim_time,
    chosen: phase_id,
    ...Object.fromEntries(Object.entries(phaseSums(phaseMovements, state.occupancy)).map(([p, v]) => [`p${p}`, v])),
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 5, right: 8, bottom: 0, left: -12 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis dataKey="t" tickFormatter={(t: number) => formatSimTime(t)} fontSize={11} tick={{ fill: "#000" }} stroke="#000" />
        <YAxis fontSize={11} tick={{ fill: "#000" }} stroke="#000" />
        <Tooltip labelStyle={{ color: "#000" }} itemStyle={{ color: "#000" }} labelFormatter={(t) => `t = ${formatSimTime(Number(t))}`}
          formatter={(value, name) => [String(value), name === "chosen" ? "Pha chọn" : `Pha ${String(name).slice(1)}`]} />
        <Legend formatter={(name: string) => (name === "chosen" ? "Pha chọn" : `Pha ${name.slice(1)} (tổng %)`)} wrapperStyle={{ fontSize: 11, color: "#000" }} />
        {phases.map((p, i) => (
          <Line key={p} type="monotone" dataKey={`p${p}`} stroke={COLORS[i % COLORS.length]} dot={false} strokeWidth={2} isAnimationActive={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
