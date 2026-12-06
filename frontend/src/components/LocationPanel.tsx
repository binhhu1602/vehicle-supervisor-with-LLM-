import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { authUrl } from "../api/client";
import type { CameraOut, LocationCreate, LocationOut } from "../api/types";
import { STATE_COLOR, STATE_LABEL, formatCoord, locationState, newRunLink } from "../utils/map";
import CameraStream from "./CameraStream";
import { ErrorText, Field } from "./ui";

export function StateDot({ location }: { location: LocationOut }) {
  const state = locationState(location);
  return (
    <span className="inline-flex items-center gap-1.5 text-xs">
      <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: STATE_COLOR[state] }} />
      {STATE_LABEL[state]}
    </span>
  );
}

function CameraPlaceholder({ children }: { children: ReactNode }) {
  return (
    <div className="flex aspect-video w-full flex-col items-center justify-center gap-2 rounded-lg bg-slate-800 px-4 text-center text-sm text-white">
      <CameraIcon className="h-8 w-8 opacity-60" />
      {children}
    </div>
  );
}

export function CameraIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
      <path d="M23 7l-7 5 7 5V7z" /><rect x="1" y="5" width="15" height="14" rx="2" />
    </svg>
  );
}

/** Small, slowly refreshed snapshot used in the location list. */
export function CameraThumb({ location, tick }: { location: LocationOut; tick: number }) {
  const [failed, setFailed] = useState(false);
  const [prevTick, setPrevTick] = useState(tick);
  if (tick !== prevTick) { setPrevTick(tick); setFailed(false); }
  const box = "flex h-16 w-24 shrink-0 items-center justify-center overflow-hidden rounded-md bg-slate-200 text-slate-500";
  if (!location.camera_id) {
    return <div className={box} title="Chưa gắn camera"><span className="text-[10px]">Không camera</span></div>;
  }
  if (!location.camera_running || failed) {
    return <div className={box} title="Camera đang tắt"><CameraIcon className="h-6 w-6" /></div>;
  }
  return (
    <img alt={`Camera ${location.name}`} className="h-16 w-24 shrink-0 rounded-md bg-slate-200 object-cover"
      src={authUrl(`/cameras/${location.camera_id}/snapshot.jpg`, { v: String(tick) })} onError={() => setFailed(true)} />
  );
}

/** One row of the Google-Maps-like result list. */
export function LocationListItem({ location, tick, onClick }: { location: LocationOut; tick: number; onClick: () => void }) {
  return (
    <button onClick={onClick} className="flex w-full items-center gap-3 px-3 py-2.5 text-left hover:bg-slate-50">
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-semibold">{location.name}</div>
        <div className="truncate text-xs text-slate-600">{location.address || (location.scenario === "4way" ? "Ngã tư" : "Ngã ba")}</div>
        <div className="mt-1 flex items-center gap-2 text-xs">
          <StateDot location={location} />
          {location.camera_name && <span className="inline-flex items-center gap-1 truncate text-slate-600"><CameraIcon className="h-3 w-3" />{location.camera_name}</span>}
        </div>
      </div>
      <CameraThumb location={location} tick={tick} />
    </button>
  );
}

/** Details of one location: live camera first, then info and shortcuts to monitor or start a run. */
export function LocationDetail({ location, canOperate, canAdmin, cameraStarting, cameraError, onRetryCamera, onEdit, onDelete }: {
  location: LocationOut;
  canOperate: boolean;
  canAdmin: boolean;
  cameraStarting?: boolean;
  cameraError?: string | null;
  onRetryCamera?: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const running = Boolean(location.active_run_id);
  return (
    <div className="space-y-3">
      {location.camera_id ? (
        location.camera_running ? (
          <div className="relative">
            <CameraStream key={location.camera_id} cameraId={location.camera_id} />
            <span className="absolute right-2 top-2 inline-flex items-center gap-1 rounded bg-red-600 px-1.5 py-0.5 text-[11px] font-semibold text-white">
              ● TRỰC TIẾP
            </span>
          </div>
        ) : cameraError ? (
          <CameraPlaceholder>
            <span>Không bật được camera: {cameraError}</span>
            {onRetryCamera && <button className="btn-secondary" onClick={onRetryCamera}>Thử lại</button>}
          </CameraPlaceholder>
        ) : cameraStarting ? (
          <CameraPlaceholder>Đang bật camera {location.camera_name}…</CameraPlaceholder>
        ) : (
          <CameraPlaceholder>
            Camera <b>{location.camera_name}</b> đang tắt.
            {!canOperate && <span className="text-xs opacity-80">Cần tài khoản Vận hành hoặc Quản trị để bật.</span>}
          </CameraPlaceholder>
        )
      ) : (
        <CameraPlaceholder>Chưa gắn camera cho địa điểm này.{canAdmin && <span className="text-xs opacity-80">Bấm “Sửa” để gắn camera.</span>}</CameraPlaceholder>
      )}

      <div>
        <div className="flex items-start justify-between gap-2">
          <h3 className="text-lg font-semibold leading-tight">{location.name}</h3>
          <StateDot location={location} />
        </div>
        {location.address && <p className="text-sm text-slate-700">{location.address}</p>}
        <p className="mt-1 text-xs text-slate-600">
          {location.scenario === "4way" ? "Ngã tư (4way)" : "Ngã ba (3way)"} · {formatCoord(location.latitude)}, {formatCoord(location.longitude)}
          {location.camera_name && <> · camera: {location.camera_name}</>}
        </p>
        {location.description && <p className="mt-2 whitespace-pre-line text-sm">{location.description}</p>}
      </div>

      <div className="flex flex-wrap gap-2">
        {running && (
          <Link className="btn-primary" to={`/?run=${location.active_run_id}`}>Giám sát trực tiếp</Link>
        )}
        {canOperate && !running && <Link className="btn-primary" to={newRunLink(location)}>Tạo lần chạy tại đây</Link>}
        {canAdmin && <button className="btn-secondary" onClick={onEdit}>Sửa</button>}
        {canAdmin && <button className="btn-secondary" disabled={running} onClick={onDelete}>Xóa</button>}
      </div>
      {running && (
        <p className="text-xs">
          Lần chạy <span className="font-mono">{location.active_run_id}</span> đang dùng camera của địa điểm này.
        </p>
      )}
    </div>
  );
}

export type LocationDraft = LocationCreate;

export interface Position { latitude: number; longitude: number }

/** Create/edit form. The position is owned by the page so a map click can set it. */
export function LocationForm({ initial, position, onPositionChange, cameras, saving, error, submitLabel, onSubmit, onCancel }: {
  initial: Omit<LocationDraft, "latitude" | "longitude">;
  position: Position;
  onPositionChange: (position: Position) => void;
  cameras: CameraOut[];
  saving?: boolean;
  error?: string | null;
  submitLabel: string;
  onSubmit: (draft: LocationDraft) => void;
  onCancel: () => void;
}) {
  const [form, setForm] = useState(initial);
  const set = <K extends keyof typeof form>(key: K, value: (typeof form)[K]) => setForm((f) => ({ ...f, [key]: value }));
  const scenarioCameras = cameras.filter((c) => c.scenario === form.scenario);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit({ ...form, ...position, camera_id: form.camera_id || null });
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs">Bấm lên bản đồ để đổi vị trí (điểm vàng), hoặc nhập tọa độ.</p>
      <Field label="Tên địa điểm">
        <input className="input" value={form.name} onChange={(e) => set("name", e.target.value)} required maxLength={100} />
      </Field>
      <Field label="Địa chỉ">
        <input className="input" value={form.address ?? ""} onChange={(e) => set("address", e.target.value)} maxLength={255} />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Vĩ độ">
          <input className="input" type="number" step="any" min={-90} max={90} value={position.latitude}
            onChange={(e) => onPositionChange({ ...position, latitude: Number(e.target.value) })} required />
        </Field>
        <Field label="Kinh độ">
          <input className="input" type="number" step="any" min={-180} max={180} value={position.longitude}
            onChange={(e) => onPositionChange({ ...position, longitude: Number(e.target.value) })} required />
        </Field>
      </div>
      <Field label="Mô hình nút giao" hint="Mạng SUMO dùng để mô phỏng địa điểm này.">
        <select className="input" value={form.scenario}
          onChange={(e) => setForm((f) => ({ ...f, scenario: e.target.value as LocationDraft["scenario"], camera_id: null }))}>
          <option value="4way">Ngã tư (4way)</option>
          <option value="3way">Ngã ba (3way)</option>
        </select>
      </Field>
      <Field label="Camera" hint={scenarioCameras.length ? undefined : "Chưa có camera nào cho mô hình này (thêm ở trang Camera)."}>
        <select className="input" value={form.camera_id ?? ""} onChange={(e) => set("camera_id", e.target.value || null)}>
          <option value="">— không gắn —</option>
          {scenarioCameras.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.source_type})</option>)}
        </select>
      </Field>
      <Field label="Ghi chú">
        <textarea className="input" rows={2} value={form.description ?? ""} onChange={(e) => set("description", e.target.value)} maxLength={2000} />
      </Field>
      <ErrorText error={error} />
      <div className="flex gap-2">
        <button className="btn-primary" disabled={saving}>{submitLabel}</button>
        <button type="button" className="btn-secondary" onClick={onCancel}>Hủy</button>
      </div>
    </form>
  );
}
