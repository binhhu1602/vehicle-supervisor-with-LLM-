import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { errorMessage, get, post } from "../api/client";
import type { CameraOut, Health, LLMProfileOut, RunCreate, RunList, RunOut, ScenarioOut } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Card, Empty, ErrorText, Field, StatusBadge } from "../components/ui";
import { CONTROLLER_LABEL, OBS_LABEL, formatDate, formatSimTime } from "../utils/format";

/** Reads `?scenario=&camera=` (set by the map page's "Tạo lần chạy tại đây"). */
export function prefillFromParams(params: URLSearchParams): Pick<RunCreate, "scenario" | "camera_id"> {
  const scenario = params.get("scenario");
  return { scenario: scenario === "3way" ? "3way" : "4way", camera_id: params.get("camera") || null };
}

function NewRunForm({ onCreated, prefill }: { onCreated: (run: RunOut) => void; prefill: Pick<RunCreate, "scenario" | "camera_id"> }) {
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/health") });
  const scenarios = useQuery({ queryKey: ["scenarios"], queryFn: () => get<ScenarioOut[]>("/scenarios") });
  const profiles = useQuery({ queryKey: ["llm-profiles"], queryFn: () => get<LLMProfileOut[]>("/llm-profiles") });
  const cameras = useQuery({ queryKey: ["cameras"], queryFn: () => get<CameraOut[]>("/cameras") });
  const [form, setForm] = useState<RunCreate>({
    scenario: prefill.scenario, event_config: "", controller: "llm", observation_source: "detector",
    llm_profile_id: null, camera_id: prefill.camera_id, num_seconds: 600, use_gui: false, fixtime_green_seconds: 20,
  });
  const set = <K extends keyof RunCreate>(key: K, value: RunCreate[K]) => setForm((f) => ({ ...f, [key]: value }));
  const scenario = scenarios.data?.find((s) => s.name === form.scenario);
  const scenarioCameras = useMemo(() => (cameras.data ?? []).filter((c) => c.scenario === form.scenario), [cameras.data, form.scenario]);
  const needsCamera = form.observation_source !== "detector";
  const mock = health.data?.sim_mode === "mock";

  useEffect(() => {
    if (scenario && !scenario.event_configs.some((c) => c.path === form.event_config)) {
      const preferred = scenario.event_configs.find((c) => c.name === "special_vehicles_accident") ?? scenario.event_configs[0];
      setForm((f) => ({ ...f, event_config: preferred?.path ?? "" }));
    }
  }, [scenario, form.event_config]);
  useEffect(() => {
    if (form.controller === "llm" && !form.llm_profile_id && profiles.data?.[0]) set("llm_profile_id", profiles.data[0].id);
  }, [form.controller, form.llm_profile_id, profiles.data]);

  const create = useMutation({
    mutationFn: (body: RunCreate) => post<RunOut>("/runs", body),
    onSuccess: onCreated,
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate({
      ...form,
      llm_profile_id: form.controller === "llm" ? form.llm_profile_id || null : null,
      camera_id: form.camera_id || null,
      num_seconds: form.num_seconds || null,
    });
  };

  return (
    <form onSubmit={submit} className="grid gap-3 md:grid-cols-3">
      <Field label="Kịch bản nút giao">
        <select className="input" value={form.scenario} onChange={(e) => { set("scenario", e.target.value as RunCreate["scenario"]); set("camera_id", null); }}>
          <option value="4way">Ngã tư (4way)</option>
          <option value="3way">Ngã ba (3way)</option>
        </select>
      </Field>
      <Field label="Sự kiện">
        <select className="input" value={form.event_config} onChange={(e) => set("event_config", e.target.value)}>
          {scenario?.event_configs.map((c) => (
            <option key={c.path} value={c.path}>
              {c.name} ({c.special_vehicles} xe ưu tiên, {c.accidents} tai nạn, {c.sensor_failures} hỏng cảm biến)
            </option>
          ))}
        </select>
      </Field>
      <Field label="Bộ điều khiển">
        <select className="input" value={form.controller} onChange={(e) => set("controller", e.target.value as RunCreate["controller"])}>
          {Object.entries(CONTROLLER_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </Field>
      {form.controller === "llm" && (
        <Field label="Cấu hình LLM" hint={mock && !profiles.data?.length ? "Chế độ mock: không cần API key." : undefined}>
          <select className="input" value={form.llm_profile_id ?? ""} onChange={(e) => set("llm_profile_id", e.target.value || null)}>
            {mock && <option value="">(mock – không gọi LLM thật)</option>}
            {profiles.data?.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.model}</option>)}
          </select>
        </Field>
      )}
      {form.controller === "fixtime" && (
        <Field label="Thời gian xanh mỗi pha (giây)">
          <input className="input" type="number" min={4} max={3599} value={form.fixtime_green_seconds}
            onChange={(e) => set("fixtime_green_seconds", Number(e.target.value))} />
        </Field>
      )}
      <Field label="Nguồn quan sát">
        <select className="input" value={form.observation_source} onChange={(e) => set("observation_source", e.target.value as RunCreate["observation_source"])}>
          {Object.entries(OBS_LABEL).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </Field>
      <Field label={needsCamera ? "Camera (bắt buộc)" : "Camera (tùy chọn, để hiển thị)"}>
        <select className="input" value={form.camera_id ?? ""} onChange={(e) => set("camera_id", e.target.value || null)}>
          <option value="">— không dùng —</option>
          {scenarioCameras.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.source_type})</option>)}
        </select>
      </Field>
      <Field label="Giới hạn thời gian mô phỏng (giây)" hint="Để trống: chạy đến khi hết xe.">
        <input className="input" type="number" min={10} value={form.num_seconds ?? ""}
          onChange={(e) => set("num_seconds", e.target.value ? Number(e.target.value) : null)} />
      </Field>
      {!mock && (
        <label className="flex items-center gap-2 self-end pb-2 text-sm">
          <input type="checkbox" checked={form.use_gui} onChange={(e) => set("use_gui", e.target.checked)} />
          Mở SUMO-GUI (cần cho camera sumo_screenshot)
        </label>
      )}
      <div className="flex items-end gap-3 md:col-span-3">
        <button className="btn-primary" disabled={create.isPending || !form.event_config || (needsCamera && !form.camera_id)}>
          {create.isPending ? "Đang khởi tạo…" : "Bắt đầu chạy"}
        </button>
        <ErrorText error={create.error ? errorMessage(create.error) : null} />
      </div>
    </form>
  );
}

export default function RunsPage() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [filter, setFilter] = useState("");
  const runs = useQuery({
    queryKey: ["runs", "list", filter],
    queryFn: () => get<RunList>(`/runs?limit=200${filter ? `&controller=${filter}` : ""}`),
    refetchInterval: 4000,
  });
  const showForm = params.get("new") === "1";

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Lần chạy</h1>
        {can("admin", "operator") && (
          <button className="btn-primary" onClick={() => setParams(showForm ? {} : { new: "1" })}>
            {showForm ? "Đóng" : "Tạo lần chạy"}
          </button>
        )}
      </div>
      {showForm && (
        <Card title="Lần chạy mới">
          <NewRunForm prefill={prefillFromParams(params)} onCreated={(run) => { queryClient.invalidateQueries({ queryKey: ["runs"] }); navigate(`/?run=${run.id}`); }} />
        </Card>
      )}
      <Card title={`Danh sách (${runs.data?.total ?? 0})`} actions={
        <select className="input w-44" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">Mọi bộ điều khiển</option>
          {Object.entries(CONTROLLER_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      }>
        {runs.data?.items.length ? (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Mã</th><th>Trạng thái</th><th>Kịch bản</th><th>Điều khiển</th><th>Quan sát</th>
                  <th>Bước</th><th>T. mô phỏng</th><th>Tạo lúc</th><th />
                </tr>
              </thead>
              <tbody>
                {runs.data.items.map((run) => (
                  <tr key={run.id} className="hover:bg-slate-50">
                    <td className="font-mono text-xs">{run.id}{run.sim_mode === "mock" && <span className="ml-1 text-black">mock</span>}</td>
                    <td><StatusBadge status={run.status} /></td>
                    <td>{run.scenario}<div className="text-xs text-black">{run.event_config.split("/").pop()}</div></td>
                    <td>{CONTROLLER_LABEL[run.controller]}</td>
                    <td>{OBS_LABEL[run.observation_source]}</td>
                    <td className="tabular-nums">{run.steps}</td>
                    <td className="tabular-nums">{formatSimTime(run.final_sim_time)}</td>
                    <td className="whitespace-nowrap text-xs">{formatDate(run.created_at)}</td>
                    <td className="whitespace-nowrap text-right">
                      <Link className="text-black underline" to={`/?run=${run.id}`}>Theo dõi</Link>
                      <span className="mx-1 text-black">|</span>
                      <Link className="text-black underline" to={`/runs/${run.id}`}>Chi tiết</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>Chưa có lần chạy.</Empty>
        )}
      </Card>
    </div>
  );
}
