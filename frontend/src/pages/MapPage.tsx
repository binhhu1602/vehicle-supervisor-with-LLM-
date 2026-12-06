import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, errorMessage, get, patch, post } from "../api/client";
import type { CameraOut, LocationCreate, LocationOut } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import LocationMap from "../components/LocationMap";
import { LocationDetail, LocationForm, LocationListItem, type Position } from "../components/LocationPanel";
import { ErrorText } from "../components/ui";
import { DEFAULT_CENTER, STATE_COLOR, STATE_LABEL, formatCoord, locationState } from "../utils/map";

type Mode = { kind: "view" } | { kind: "create" } | { kind: "edit"; location: LocationOut };

/**
 * Starts the camera preview of the selected location (operator/admin only) and stops it again
 * when the user moves on, unless something else (a run, or someone else) had it running already.
 */
function useAutoCamera(location: LocationOut | null, enabled: boolean, onChange: () => void) {
  const startedByUs = useRef<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const cameraId = location?.camera_id ?? null;
  const needsStart = Boolean(enabled && cameraId && location && !location.camera_running && !location.active_run_id);

  useEffect(() => {
    setError(null);
    if (!needsStart || !cameraId) return;
    let cancelled = false;
    setStarting(true);
    post(`/cameras/${cameraId}/preview/start`)
      .then(() => {
        if (cancelled) post(`/cameras/${cameraId}/preview/stop`).catch(() => {}); // user already moved on
        else startedByUs.current = cameraId;
        onChange();
      })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)); })
      .finally(() => { if (!cancelled) setStarting(false); });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameraId, attempt]);

  useEffect(() => () => { // leaving this camera: stop it if we started it (409 CAMERA_IN_USE if a run took it over)
    const started = startedByUs.current;
    if (started && started === cameraId) {
      startedByUs.current = null;
      post(`/cameras/${started}/preview/stop`).catch(() => {}).finally(onChange);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameraId]);

  return { starting, error, retry: () => setAttempt((a) => a + 1) };
}

export default function MapPage() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const locations = useQuery({ queryKey: ["locations"], queryFn: () => get<LocationOut[]>("/locations"), refetchInterval: 3000 });
  const cameras = useQuery({ queryKey: ["cameras"], queryFn: () => get<CameraOut[]>("/cameras"), enabled: can("admin") });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>({ kind: "view" });
  const [position, setPosition] = useState<Position>({ latitude: DEFAULT_CENTER[0], longitude: DEFAULT_CENTER[1] });
  const [clicked, setClicked] = useState<Position | null>(null);
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => { // refresh list thumbnails
    const timer = window.setInterval(() => setTick((t) => t + 1), 4000);
    return () => window.clearInterval(timer);
  }, []);

  const all = useMemo(() => locations.data ?? [], [locations.data]);
  const selected = all.find((l) => l.id === selectedId) ?? null;
  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return q ? all.filter((l) => `${l.name} ${l.address} ${l.camera_name ?? ""}`.toLowerCase().includes(q)) : all;
  }, [all, search]);
  const refresh = useCallback(() => { queryClient.invalidateQueries({ queryKey: ["locations"] }); }, [queryClient]);
  const editing = mode.kind !== "view";
  const camera = useAutoCamera(editing ? null : selected, can("admin", "operator"), refresh);

  const save = useMutation({
    mutationFn: (body: LocationCreate) =>
      mode.kind === "edit" ? patch<LocationOut>(`/locations/${mode.location.id}`, body) : post<LocationOut>("/locations", body),
    onSuccess: (loc) => { setMode({ kind: "view" }); setSelectedId(loc.id); refresh(); },
  });

  const startCreate = (at?: Position) => {
    save.reset();
    setClicked(null);
    setSelectedId(null);
    if (at) setPosition(at);
    setMode({ kind: "create" });
  };
  const startEdit = (location: LocationOut) => {
    save.reset();
    setPosition({ latitude: location.latitude, longitude: location.longitude });
    setMode({ kind: "edit", location });
  };
  const select = (id: string | null) => { setError(null); setClicked(null); setSelectedId(id); };
  const onMapClick = (latitude: number, longitude: number) => {
    if (editing) setPosition({ latitude, longitude });
    else if (can("admin")) setClicked({ latitude, longitude });
  };
  const remove = async (location: LocationOut) => {
    if (!window.confirm(`Xóa địa điểm ${location.name}?`)) return;
    try { await del(`/locations/${location.id}`); select(null); refresh(); } catch (e) { setError(errorMessage(e)); }
  };
  const counts = all.reduce<Record<string, number>>((acc, l) => ({ ...acc, [locationState(l)]: (acc[locationState(l)] ?? 0) + 1 }), {});

  const panel = editing ? (
    <div className="p-4">
      <h2 className="mb-3 text-lg font-semibold">{mode.kind === "edit" ? "Sửa địa điểm" : "Thêm địa điểm"}</h2>
      <LocationForm
        key={mode.kind === "edit" ? mode.location.id : "new"}
        initial={mode.kind === "edit"
          ? { name: mode.location.name, address: mode.location.address, description: mode.location.description,
              scenario: mode.location.scenario, camera_id: mode.location.camera_id }
          : { name: "", address: "", description: "", scenario: "4way", camera_id: null }}
        position={position} onPositionChange={setPosition}
        cameras={cameras.data ?? []}
        saving={save.isPending}
        error={save.error ? errorMessage(save.error) : null}
        submitLabel={mode.kind === "edit" ? "Lưu" : "Thêm"}
        onSubmit={(body) => save.mutate(body)}
        onCancel={() => setMode({ kind: "view" })}
      />
    </div>
  ) : selected ? (
    <div>
      <div className="flex items-center gap-2 border-b border-slate-200 px-2 py-2">
        <button className="rounded-full px-3 py-1 text-sm hover:bg-slate-100" onClick={() => select(null)}>← Danh sách</button>
      </div>
      <div className="p-4">
        <ErrorText error={error} />
        <LocationDetail location={selected} canOperate={can("admin", "operator")} canAdmin={can("admin")}
          cameraStarting={camera.starting} cameraError={camera.error} onRetryCamera={camera.retry}
          onEdit={() => startEdit(selected)} onDelete={() => remove(selected)} />
      </div>
    </div>
  ) : (
    <div>
      <div className="flex flex-wrap gap-x-3 gap-y-1 border-b border-slate-200 px-3 py-2 text-xs">
        {(["running", "camera", "idle"] as const).map((s) => (
          <span key={s} className="inline-flex items-center gap-1">
            <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: STATE_COLOR[s] }} />
            {STATE_LABEL[s]} ({counts[s] ?? 0})
          </span>
        ))}
      </div>
      {locations.isLoading ? (
        <p className="p-4 text-sm">Đang tải…</p>
      ) : filtered.length ? (
        <ul className="divide-y divide-slate-100">
          {filtered.map((loc) => (
            <li key={loc.id}><LocationListItem location={loc} tick={tick} onClick={() => select(loc.id)} /></li>
          ))}
        </ul>
      ) : (
        <p className="p-4 text-sm">
          {all.length ? "Không có địa điểm khớp." : can("admin")
            ? "Chưa có địa điểm. Bấm lên bản đồ ở vị trí nút giao rồi chọn “Thêm địa điểm tại đây”."
            : "Chưa có địa điểm nào."}
        </p>
      )}
    </div>
  );

  return (
    <div className="relative flex h-[calc(100vh-49px)] flex-col md:block md:h-screen">
      <div className="h-[55%] shrink-0 md:absolute md:inset-0 md:h-full">
        <LocationMap locations={all} selectedId={editing ? null : selectedId} onSelect={(id) => !editing && select(id)}
          onMapClick={onMapClick} crosshair={editing}
          draft={editing ? position : null}
          popup={clicked && !editing ? {
            ...clicked,
            onClose: () => setClicked(null),
            content: (
              <div className="space-y-2 text-center">
                <div className="text-xs">{formatCoord(clicked.latitude)}, {formatCoord(clicked.longitude)}</div>
                <button className="btn-primary" onClick={() => startCreate(clicked)}>Thêm địa điểm tại đây</button>
              </div>
            ),
          } : null} />
      </div>

      {/* Floating panel (Google-Maps style) on desktop, bottom section on phones */}
      <div className="flex min-h-0 flex-1 flex-col bg-white md:absolute md:left-3 md:top-3 md:z-[1000] md:max-h-[calc(100%-24px)] md:w-[400px] md:flex-none md:rounded-xl md:shadow-xl">
        <div className="flex items-center gap-2 border-b border-slate-200 p-2">
          <input className="input rounded-full" placeholder="Tìm địa điểm, địa chỉ, camera…" value={search}
            onChange={(e) => { setSearch(e.target.value); if (selectedId) select(null); }}
            disabled={editing} />
          {can("admin") && !editing && (
            <button className="btn-primary shrink-0 rounded-full" title="Thêm địa điểm" onClick={() => startCreate()}>+ Thêm</button>
          )}
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">{panel}</div>
      </div>
    </div>
  );
}
