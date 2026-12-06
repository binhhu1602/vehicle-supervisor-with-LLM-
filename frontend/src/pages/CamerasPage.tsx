import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, errorMessage, get, patch, post } from "../api/client";
import type { CameraCreate, CameraObservationOut, CameraOut, RoiIn, ScenarioOut } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import CameraStream from "../components/CameraStream";
import RoiEditor from "../components/RoiEditor";
import { Card, Empty, ErrorText, Field } from "../components/ui";

const SOURCE_LABEL: Record<CameraCreate["source_type"], string> = {
  mock: "Camera giả lập (demo)",
  video_file: "File video",
  rtsp: "Camera IP (RTSP)",
  sumo_screenshot: "Ảnh chụp SUMO-GUI",
};

function NewCameraForm({ onDone }: { onDone: () => void }) {
  const [form, setForm] = useState<CameraCreate>({
    name: "", source_type: "mock", uri: "", scenario: "4way", detector: "mock", detector_options: {}, target_fps: 5, confidence: 0.35, anchor: "bottom_center",
  });
  const create = useMutation({ mutationFn: (body: CameraCreate) => post<CameraOut>("/cameras", body), onSuccess: onDone });
  const set = <K extends keyof CameraCreate>(k: K, v: CameraCreate[K]) => setForm((f) => ({ ...f, [k]: v }));
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(form); };
  const needsUri = form.source_type === "video_file" || form.source_type === "rtsp";
  return (
    <form onSubmit={submit} className="grid gap-3 md:grid-cols-4">
      <Field label="Tên"><input className="input" value={form.name} onChange={(e) => set("name", e.target.value)} required /></Field>
      <Field label="Nguồn">
        <select className="input" value={form.source_type} onChange={(e) => set("source_type", e.target.value as CameraCreate["source_type"])}>
          {Object.entries(SOURCE_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </Field>
      <Field label="Nút giao (để gắn ROI)">
        <select className="input" value={form.scenario} onChange={(e) => set("scenario", e.target.value as CameraCreate["scenario"])}>
          <option value="4way">4way</option><option value="3way">3way</option>
        </select>
      </Field>
      <Field label="Bộ nhận diện xe" hint={form.detector === "custom" ? "Model của bạn: vision/custom_detector.py" : "mock chỉ nhận diện xe của camera giả lập"}>
        <select className="input" value={form.detector} onChange={(e) => set("detector", e.target.value as CameraCreate["detector"])}>
          <option value="mock">mock</option><option value="custom">custom (model đã train)</option>
        </select>
      </Field>
      {(needsUri || form.source_type === "sumo_screenshot") && (
        <Field label={form.source_type === "video_file" ? "Đường dẫn file video (trên máy chủ)" : form.source_type === "rtsp" ? "URL RTSP" : "SUMO view id"}>
          <input className="input" value={form.uri} onChange={(e) => set("uri", e.target.value)} required={needsUri}
            placeholder={form.source_type === "rtsp" ? "rtsp://user:pass@ip:554/stream" : form.source_type === "sumo_screenshot" ? "View #0" : "data/videos/junction.mp4"} />
        </Field>
      )}
      <Field label="FPS xử lý"><input className="input" type="number" min={0.5} max={30} step={0.5} value={form.target_fps} onChange={(e) => set("target_fps", Number(e.target.value))} /></Field>
      <Field label="Ngưỡng tin cậy"><input className="input" type="number" min={0} max={1} step={0.05} value={form.confidence} onChange={(e) => set("confidence", Number(e.target.value))} /></Field>
      <Field label="Điểm neo của xe" hint="Camera nhìn xiên: đáy-giữa · nhìn từ trên: tâm">
        <select className="input" value={form.anchor} onChange={(e) => set("anchor", e.target.value as CameraCreate["anchor"])}>
          <option value="bottom_center">đáy-giữa</option><option value="center">tâm</option>
        </select>
      </Field>
      <div className="flex items-end gap-3 md:col-span-4">
        <button className="btn-primary" disabled={create.isPending}>Thêm camera</button>
        {form.source_type === "mock" && <span className="text-xs text-black">ROI mặc định được tạo sẵn cho camera giả lập.</span>}
        <ErrorText error={create.error ? errorMessage(create.error) : null} />
      </div>
    </form>
  );
}

function CameraDetail({ camera, movements }: { camera: CameraOut; movements: string[] }) {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["cameras"] });
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"live" | "roi">("live");
  const observation = useQuery({
    queryKey: ["camera-observation", camera.id],
    queryFn: () => get<CameraObservationOut>(`/cameras/${camera.id}/observation`),
    refetchInterval: 1000,
    enabled: camera.preview_running,
  });
  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try { await fn(); refresh(); } catch (e) { setError(errorMessage(e)); }
  };
  const saveRois = useMutation({
    mutationFn: (rois: RoiIn[]) => patch<CameraOut>(`/cameras/${camera.id}`, { rois }),
    onSuccess: refresh,
    onError: (e) => setError(errorMessage(e)),
  });

  return (
    <Card title={`${camera.name} · ${SOURCE_LABEL[camera.source_type]}`} actions={
      <>
        {can("admin", "operator") && (camera.preview_running ? (
          <button className="btn-secondary" onClick={() => run(() => post(`/cameras/${camera.id}/preview/stop`))}>Tắt xem trước</button>
        ) : (
          <button className="btn-primary" onClick={() => run(() => post(`/cameras/${camera.id}/preview/start`))}>Xem trước</button>
        ))}
        {can("admin") && (
          <button className="btn-secondary text-black" onClick={() => window.confirm(`Xóa camera ${camera.name}?`) && run(() => del(`/cameras/${camera.id}`))}>Xóa</button>
        )}
      </>
    }>
      <p className="mb-3 text-xs text-black">
        {camera.id} · {camera.scenario} · detector: <b>{camera.detector}</b> · {camera.target_fps} fps · {camera.rois.length} ROI
        {camera.uri && <> · <span className="font-mono">{camera.uri}</span></>}
      </p>
      <ErrorText error={error} />
      <div className="mb-3 flex gap-1 border-b border-slate-200">
        {(["live", "roi"] as const).filter((t) => t === "live" || can("admin")).map((t) => (
          <button key={t} onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-3 py-1.5 text-sm ${tab === t ? "border-blue-600 font-medium text-black" : "border-transparent text-black"}`}>
            {t === "live" ? "Hình ảnh & đếm xe" : "Vẽ vùng ROI"}
          </button>
        ))}
      </div>
      {tab === "live" ? (
        camera.preview_running ? (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
            <CameraStream cameraId={camera.id} />
            <div>
              <div className="mb-2 text-sm">
                Trạng thái: <b className={observation.data?.status === "offline" ? "text-black" : "text-black"}>{observation.data?.status ?? "…"}</b>
                {observation.data?.fps != null && <> · {observation.data.fps} fps</>} · {observation.data?.total_detections ?? 0} xe
              </div>
              {observation.data?.error && <p className="mb-2 text-xs text-black">{observation.data.error}</p>}
              <table className="table">
                <thead><tr><th>Hướng</th><th>Xe</th><th>Chiếm dụng</th></tr></thead>
                <tbody>
                  {Object.entries(observation.data?.movements ?? {}).map(([m, v]) => (
                    <tr key={m}>
                      <td className="font-mono text-xs">{m}</td>
                      <td>{String(v.vehicle_count)}</td>
                      <td>{Number(v.occupancy_est).toFixed(1)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <Empty>Camera đang tắt. Bấm “Xem trước” để chạy pipeline nhận diện.</Empty>
        )
      ) : (
        <RoiEditor key={camera.id + camera.rois.length} cameraId={camera.id} movements={movements} running={camera.preview_running}
          initial={camera.rois.map((r) => ({ movement_id: r.movement_id, polygon: r.polygon }))}
          onSave={(rois) => saveRois.mutate(rois)} saving={saveRois.isPending} />
      )}
    </Card>
  );
}

export default function CamerasPage() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const cameras = useQuery({ queryKey: ["cameras"], queryFn: () => get<CameraOut[]>("/cameras") });
  const scenarios = useQuery({ queryKey: ["scenarios"], queryFn: () => get<ScenarioOut[]>("/scenarios") });
  const movementsOf = (scenario: string) => scenarios.data?.find((s) => s.name === scenario)?.movements ?? [];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">Camera</h1>
          <p className="text-sm text-black">Nguồn hình, bộ nhận diện xe, đếm xe theo vùng ROI của từng hướng, đưa vào LLM</p>
        </div>
        {can("admin") && <button className="btn-primary" onClick={() => setShowForm((s) => !s)}>{showForm ? "Đóng" : "Thêm camera"}</button>}
      </div>
      {showForm && (
        <Card title="Camera mới">
          <NewCameraForm onDone={() => { setShowForm(false); queryClient.invalidateQueries({ queryKey: ["cameras"] }); }} />
        </Card>
      )}
      {cameras.data?.length ? (
        cameras.data.map((camera) => <CameraDetail key={camera.id} camera={camera} movements={movementsOf(camera.scenario)} />)
      ) : (
        <Card><Empty>Chưa có camera. {can("admin") ? "Thêm “Camera giả lập” để thử ngay." : ""}</Empty></Card>
      )}
    </div>
  );
}
