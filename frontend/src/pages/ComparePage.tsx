import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { get } from "../api/client";
import type { CompareResult, RunList } from "../api/types";
import { Card, Empty, StatusBadge } from "../components/ui";
import { CONTROLLER_LABEL, OBS_LABEL, fmt, formatDate } from "../utils/format";

export default function ComparePage() {
  const runs = useQuery({ queryKey: ["runs", "finished"], queryFn: () => get<RunList>("/runs?status=finished,stopped&limit=100") });
  const [selected, setSelected] = useState<string[]>([]);
  const compare = useQuery({
    queryKey: ["compare", selected],
    queryFn: () => get<CompareResult>(`/runs/compare?ids=${selected.join(",")}`),
    enabled: selected.length > 0,
  });
  const toggle = (id: string) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length >= 10 ? s : [...s, id]));
  const rows = compare.data?.rows ?? [];
  const chart = rows.map((r) => ({
    name: `${CONTROLLER_LABEL[r.controller as keyof typeof CONTROLLER_LABEL] ?? r.controller} (${r.run_id.slice(-4)})`,
    "Xe thường – di chuyển": r.regular_travel_time,
    "Xe thường – chờ": r.regular_waiting_time,
    "Xe ưu tiên – di chuyển": r.special_travel_time,
    "Xe ưu tiên – chờ": r.special_waiting_time,
  }));

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">So sánh lần chạy</h1>
      <div className="grid gap-4 xl:grid-cols-[420px_1fr]">
        <Card title="Chọn lần chạy (tối đa 10)">
          {runs.data?.items.length ? (
            <ul className="max-h-[560px] space-y-1 overflow-y-auto pr-1">
              {runs.data.items.map((r) => (
                <li key={r.id}>
                  <label className="flex cursor-pointer items-start gap-2 rounded-lg px-2 py-1.5 hover:bg-slate-50">
                    <input type="checkbox" className="mt-1" checked={selected.includes(r.id)} onChange={() => toggle(r.id)} />
                    <span className="text-sm">
                      <span className="font-medium">{CONTROLLER_LABEL[r.controller]}</span> · {r.scenario} · {OBS_LABEL[r.observation_source]}{" "}
                      <StatusBadge status={r.status} />
                      <span className="block text-xs text-black">
                        {r.id} · {r.event_config.split("/").pop()} · {formatDate(r.created_at)} {r.sim_mode === "mock" ? "· mock" : ""}
                      </span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Chưa có lần chạy hoàn tất.</Empty>
          )}
        </Card>
        <div className="space-y-4">
          <Card title="Thời gian trung bình (giây) – thấp hơn là tốt hơn">
            {rows.length ? (
              <ResponsiveContainer width="100%" height={320}>
                <BarChart data={chart} margin={{ top: 5, right: 8, bottom: 5, left: -10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" fontSize={11} tick={{ fill: "#000" }} stroke="#000" />
                  <YAxis fontSize={11} tick={{ fill: "#000" }} stroke="#000" />
                  <Tooltip labelStyle={{ color: "#000" }} itemStyle={{ color: "#000" }} />
                  <Legend wrapperStyle={{ fontSize: 12, color: "#000" }} />
                  <Bar dataKey="Xe thường – di chuyển" fill="#2563eb" />
                  <Bar dataKey="Xe thường – chờ" fill="#93c5fd" />
                  <Bar dataKey="Xe ưu tiên – di chuyển" fill="#dc2626" />
                  <Bar dataKey="Xe ưu tiên – chờ" fill="#fca5a5" />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Empty>Chọn ít nhất một lần chạy ở bên trái.</Empty>
            )}
          </Card>
          {rows.length > 0 && (
            <Card title="Bảng chỉ số">
              <div className="overflow-x-auto">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Lần chạy</th><th>Điều khiển</th><th>Bước</th><th>Xe</th><th>Hoàn thành</th>
                      <th>Thường: đi / chờ</th><th>Ưu tiên: đi / chờ</th><th>LLM / MP lỗi / can thiệp</th><th>LLM trùng MP</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.run_id}>
                        <td className="font-mono text-xs">{r.run_id}{r.sim_mode === "mock" && <span className="ml-1 text-black">mock</span>}</td>
                        <td>{CONTROLLER_LABEL[r.controller as keyof typeof CONTROLLER_LABEL] ?? r.controller}</td>
                        <td>{r.steps}</td>
                        <td>{r.vehicles ?? "–"}</td>
                        <td>{r.completion_rate == null ? "–" : fmt(r.completion_rate * 100, 1, "%")}</td>
                        <td>{fmt(r.regular_travel_time)} / {fmt(r.regular_waiting_time)}</td>
                        <td>{fmt(r.special_travel_time)} / {fmt(r.special_waiting_time)}</td>
                        <td>{r.llm_decisions ?? "–"} / {r.fallbacks ?? "–"} / {r.overrides ?? "–"}</td>
                        <td>{r.llm_match_mp_rate == null ? "–" : fmt(r.llm_match_mp_rate * 100, 0, "%")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
