import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { authUrl, get } from "../api/client";
import type { Decision, IntersectionState, OverrideLogOut, RunDetail, RunStatic, StepList } from "../api/types";
import { DecisionItem } from "../components/DecisionFeed";
import IntersectionView from "../components/IntersectionView";
import OccupancyBars from "../components/OccupancyBars";
import PhaseChart from "../components/PhaseChart";
import { Card, Empty, Stat, StatusBadge } from "../components/ui";
import { CONTROLLER_LABEL, OBS_LABEL, fmt, formatDate, formatSimTime } from "../utils/format";

type Group = { vehicles?: number; completed?: number; completion_rate?: number; travel_time?: { avg?: number }; waitingTime?: { avg?: number } };

export default function RunDetailPage() {
  const { runId = "" } = useParams();
  const run = useQuery({
    queryKey: ["run", runId],
    queryFn: () => get<RunDetail>(`/runs/${runId}`),
    refetchInterval: (q) => (q.state.data && ["finished", "stopped", "failed"].includes(q.state.data.status) ? false : 3000),
  });
  const steps = useQuery({
    queryKey: ["run-steps", runId, run.data?.steps],
    queryFn: () => get<StepList>(`/runs/${runId}/steps?limit=5000`),
    enabled: Boolean(run.data),
  });
  const overrides = useQuery({ queryKey: ["run-overrides", runId], queryFn: () => get<OverrideLogOut[]>(`/runs/${runId}/overrides`) });
  const [index, setIndex] = useState<number | null>(null);

  const items = useMemo(() => steps.data?.items ?? [], [steps.data]);
  const history = useMemo(
    () => items.filter((s) => s.state).map((s) => ({ state: s.state as unknown as IntersectionState, phase_id: s.phase_id })),
    [items],
  );
  if (run.isLoading) return <Empty>Đang tải…</Empty>;
  if (!run.data) return <Empty>Không tìm thấy lần chạy.</Empty>;
  const r = run.data;
  const staticInfo = r.static_info as unknown as RunStatic | null;
  const selected = items.length ? items[Math.min(index ?? items.length - 1, items.length - 1)] : null;
  const metrics = (r.summary?.metrics ?? {}) as { regular?: Group; special?: Group; all?: Group; mock?: boolean };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/runs" className="text-sm text-black underline">Quay lại danh sách lần chạy</Link>
          <h1 className="text-xl font-bold">
            {r.id} <StatusBadge status={r.status} />
          </h1>
          <p className="text-sm text-black">
            {r.scenario} · {r.event_config} · {CONTROLLER_LABEL[r.controller]} · {OBS_LABEL[r.observation_source]}
            {r.sim_mode === "mock" && <span className="ml-2 text-black">(mock)</span>}
          </p>
          <p className="text-xs text-black">Tạo {formatDate(r.created_at)} · Kết thúc {formatDate(r.finished_at)}</p>
        </div>
        <div className="flex gap-2">
          <Link className="btn-secondary" to={`/?run=${r.id}`}>Theo dõi trực tiếp</Link>
          <a className="btn-secondary" href={authUrl(`/runs/${r.id}/export`, { format: "csv" })}>Tải CSV</a>
          <a className="btn-secondary" href={authUrl(`/runs/${r.id}/export`, { format: "json" })}>Tải JSON</a>
        </div>
      </div>
      {r.error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-black">{r.error}</p>}

      <Card title={metrics.mock ? "Chỉ số (dữ liệu giả lập – chế độ mock)" : "Chỉ số giao thông (tripinfo)"}>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
          <Stat label="Thời gian mô phỏng" value={formatSimTime(r.final_sim_time)} />
          <Stat label="Số bước" value={r.steps} />
          <Stat label="Quyết định LLM" value={(r.summary?.llm_decisions as number | undefined) ?? "–"} />
          <Stat label="LLM lỗi, dùng MP" value={(r.summary?.fallbacks as number | undefined) ?? "–"} />
          <Stat label="Xe thường: di chuyển" value={fmt(metrics.regular?.travel_time?.avg, 1, " s")} />
          <Stat label="Xe thường: chờ" value={fmt(metrics.regular?.waitingTime?.avg, 1, " s")} />
          <Stat label="Xe ưu tiên: di chuyển" value={fmt(metrics.special?.travel_time?.avg, 1, " s")} />
          <Stat label="Xe ưu tiên: chờ" value={fmt(metrics.special?.waitingTime?.avg, 1, " s")} />
        </div>
        {metrics.all && (
          <p className="mt-2 text-xs text-black">
            {metrics.all.completed}/{metrics.all.vehicles} xe hoàn thành ({fmt((metrics.all.completion_rate ?? 0) * 100, 1, "%")}).
            Trung bình tính trên chuyến đã hoàn thành.
          </p>
        )}
      </Card>

      {staticInfo && history.length > 1 && (
        <Card title="Áp lực theo pha qua thời gian">
          <PhaseChart history={history} phaseMovements={staticInfo.phase_movements} height={260} />
        </Card>
      )}

      {staticInfo && selected && (
        <Card title="Phát lại từng bước">
          <div className="mb-3 flex items-center gap-3">
            <input type="range" className="flex-1" min={0} max={items.length - 1} value={Math.min(index ?? items.length - 1, items.length - 1)}
              onChange={(e) => setIndex(Number(e.target.value))} />
            <span className="w-40 text-right text-sm tabular-nums">Bước {selected.step} · {formatSimTime(selected.sim_time)}</span>
          </div>
          <div className="grid gap-4 lg:grid-cols-[420px_1fr]">
            <IntersectionView staticInfo={staticInfo} state={selected.state as unknown as IntersectionState} phaseId={selected.phase_id} />
            <div className="space-y-3">
              <ul><DecisionItem decision={selected.decision as unknown as Decision} /></ul>
              <OccupancyBars staticInfo={staticInfo} state={selected.state as unknown as IntersectionState} phaseId={selected.phase_id} />
            </div>
          </div>
        </Card>
      )}

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <Card title={`Nhật ký quyết định (${items.length})`}>
          {items.length ? (
            <ul className="max-h-[520px] divide-y divide-slate-100 overflow-y-auto pr-1">
              {[...items].reverse().map((s) => <DecisionItem key={s.step} decision={s.decision as unknown as Decision} />)}
            </ul>
          ) : (
            <Empty>Chưa có bước nào.</Empty>
          )}
        </Card>
        <Card title="Nhật ký can thiệp">
          {overrides.data?.length ? (
            <ul className="space-y-1 text-sm">
              {overrides.data.map((o) => (
                <li key={o.id} className="flex justify-between gap-2">
                  <span>{o.phase_id == null ? "Hủy can thiệp" : `Ép pha ${o.phase_id} × ${o.hold_steps} bước`}</span>
                  <span className="text-xs text-black">{o.user_id} · {formatDate(o.created_at)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Không có can thiệp.</Empty>
          )}
        </Card>
      </div>
    </div>
  );
}
