import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { get } from "../api/client";
import type { Health, RunDetail, RunList } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import AlertList from "../components/AlertList";
import CameraStream from "../components/CameraStream";
import DecisionFeed from "../components/DecisionFeed";
import IntersectionView from "../components/IntersectionView";
import OccupancyBars from "../components/OccupancyBars";
import PhaseChart from "../components/PhaseChart";
import RunControls from "../components/RunControls";
import { Card, Empty, SourceBadge, Stat, StatusBadge } from "../components/ui";
import { useRunSocket } from "../hooks/useRunSocket";
import { CONTROLLER_LABEL, OBS_LABEL, formatSimTime } from "../utils/format";

export default function DashboardPage() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/health"), refetchInterval: 3000 });
  const recent = useQuery({ queryKey: ["runs", "recent"], queryFn: () => get<RunList>("/runs?limit=20"), refetchInterval: 5000 });
  const runId = params.get("run") ?? health.data?.active_run_id ?? recent.data?.items[0]?.id ?? null;
  const run = useQuery({
    queryKey: ["run", runId],
    queryFn: () => get<RunDetail>(`/runs/${runId}`),
    enabled: Boolean(runId),
  });
  const live = useRunSocket(runId);
  const latest = live.decisions[0] ?? null;
  const phaseId = latest?.phase_id ?? live.state?.current_phase_id ?? null;
  const staticInfo = live.static;

  if (!runId && !recent.isLoading) {
    return (
      <Card title="Giám sát trực tiếp">
        <Empty>
          Chưa có lần chạy nào. {can("admin", "operator") && <Link className="text-black underline" to="/runs?new=1">Tạo lần chạy đầu tiên</Link>}
        </Empty>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Giám sát trực tiếp</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-black">
            <StatusBadge status={live.status ?? run.data?.status ?? null} />
            {run.data && (
              <>
                <span>{run.data.scenario}</span>·<span>{CONTROLLER_LABEL[run.data.controller]}</span>·
                <span>{OBS_LABEL[run.data.observation_source]}</span>
              </>
            )}
            <span className="text-xs">
              {live.connected ? "(trực tuyến)" : "(mất kết nối)"}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <select className="input w-72" value={runId ?? ""} onChange={(e) => setParams({ run: e.target.value })}>
            {recent.data?.items.map((r) => (
              <option key={r.id} value={r.id}>
                {r.id} · {r.scenario} · {CONTROLLER_LABEL[r.controller]} · {r.status}
              </option>
            ))}
          </select>
          {runId && <Link className="btn-secondary" to={`/runs/${runId}`}>Chi tiết</Link>}
        </div>
      </div>
      {live.error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-black">Lỗi: {live.error}</p>}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Thời gian mô phỏng" value={formatSimTime(live.state?.sim_time)} />
        <Stat label="Pha hiện tại" value={phaseId ?? "–"} sub={latest ? <SourceBadge source={latest.source} /> : null} />
        <Stat label="Số quyết định" value={latest ? latest.step + 1 : 0} />
        <Stat label="Xe ưu tiên" value={live.state?.emergency_vehicles.length ?? 0}
          sub={live.state?.emergency_vehicles[0] ? `${live.state.emergency_vehicles[0].distance_to_junction_m} m` : null} />
        <Stat label="Sự cố / cảm biến hỏng" value={`${live.state?.accidents.filter((a) => a.inserted).length ?? 0} / ${
          Object.values(live.state?.detector_state ?? {}).filter((s) => s !== "Work").length}`} />
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_380px]">
        <Card title="Nút giao">
          {staticInfo ? (
            <div className="flex justify-center"><IntersectionView staticInfo={staticInfo} state={live.state} phaseId={phaseId} /></div>
          ) : (
            <Empty>Đang chờ dữ liệu…</Empty>
          )}
          <p className="mt-2 text-center text-xs text-black">
            Màu làn: độ chiếm dụng. Chấm xanh/đỏ: đèn. Viền xanh dương: có xe ưu tiên. Viền đen đứt nét: sự cố. Dấu ?: thiếu dữ liệu.
          </p>
        </Card>
        <div className="space-y-4">
          {run.data?.camera_id && (
            <Card title="Camera">
              <CameraStream cameraId={run.data.camera_id} />
            </Card>
          )}
          <Card title="Độ chiếm dụng theo hướng">
            {staticInfo ? <OccupancyBars staticInfo={staticInfo} state={live.state} phaseId={phaseId} /> : <Empty>–</Empty>}
          </Card>
        </div>
        <div className="space-y-4">
          {can("admin", "operator") && runId && (
            <Card title="Điều khiển">
              <RunControls runId={runId} status={live.status} staticInfo={staticInfo} />
            </Card>
          )}
          <Card title="Cảnh báo">
            <AlertList alerts={live.alerts} />
          </Card>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Quyết định & giải thích">
          <DecisionFeed decisions={live.decisions} />
        </Card>
        <Card title="Áp lực theo pha (tổng % chiếm dụng)">
          {staticInfo && live.history.length > 1 ? (
            <PhaseChart history={live.history} phaseMovements={staticInfo.phase_movements} height={300} />
          ) : (
            <Empty>Đang thu thập dữ liệu…</Empty>
          )}
        </Card>
      </div>

      {live.summary && (
        <Card title="Kết quả">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <Stat label="Trạng thái" value={<StatusBadge status={live.summary.status} />} sub={live.summary.termination_reason} />
            <Stat label="Số bước" value={live.summary.steps} />
            <Stat label="Quyết định LLM" value={live.summary.llm_decisions} />
            <Stat label="Chuyển sang MP" value={live.summary.fallbacks} />
            <Stat label="Can thiệp" value={live.summary.overrides} />
          </div>
          <Link to={`/runs/${live.summary.run_id}`} className="mt-3 inline-block text-sm text-black underline">Xem chi tiết và chỉ số</Link>
        </Card>
      )}
    </div>
  );
}
