import { useState, type MouseEvent } from "react";
import { authUrl } from "../api/client";
import type { RoiIn } from "../api/types";
import { movementLabel } from "../utils/format";

const PALETTE = ["#2563eb", "#16a34a", "#d97706", "#9333ea", "#dc2626", "#0891b2", "#db2777", "#65a30d"];

/** Draw lane polygons (normalized 0..1) on top of a camera snapshot. */
export default function RoiEditor({ cameraId, movements, initial, onSave, saving, running }: {
  cameraId: string;
  movements: string[];
  initial: RoiIn[];
  onSave: (rois: RoiIn[]) => void;
  saving: boolean;
  running: boolean;
}) {
  const [rois, setRois] = useState<RoiIn[]>(initial);
  const [draft, setDraft] = useState<number[][]>([]);
  const [movement, setMovement] = useState(movements[0] ?? "");
  const [version, setVersion] = useState(0);
  const [imageOk, setImageOk] = useState(true);
  const colorOf = (m: string) => PALETTE[Math.max(0, movements.indexOf(m)) % PALETTE.length];

  const addPoint = (event: MouseEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (event.clientX - box.left) / box.width));
    const y = Math.min(1, Math.max(0, (event.clientY - box.top) / box.height));
    setDraft((d) => [...d, [Number(x.toFixed(4)), Number(y.toFixed(4))]]);
  };
  const finish = () => {
    if (draft.length >= 3 && movement) {
      setRois((r) => [...r, { movement_id: movement, polygon: draft }]);
      setDraft([]);
    }
  };
  const points = (polygon: number[][]) => polygon.map(([x, y]) => `${x * 100},${y * 100}`).join(" ");

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
      <div>
        <div className="relative overflow-hidden rounded-lg bg-slate-200">
          {running && imageOk ? (
            <img key={version} alt="Ảnh camera" className="block w-full select-none" draggable={false}
              src={authUrl(`/cameras/${cameraId}/snapshot.jpg`, { annotated: "false", v: String(version) })}
              onError={() => setImageOk(false)} />
          ) : (
            <div className="flex aspect-video items-center justify-center p-6 text-center text-sm text-black">
              {running ? "Chưa có khung hình. Nhấn “Chụp lại”." : "Bật xem trước (preview) để lấy ảnh nền rồi vẽ vùng ROI."}
            </div>
          )}
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full cursor-crosshair" onClick={addPoint}>
            {rois.map((roi, i) => (
              <polygon key={i} points={points(roi.polygon)} fill={colorOf(roi.movement_id)} fillOpacity={0.25}
                stroke={colorOf(roi.movement_id)} strokeWidth={0.4} vectorEffect="non-scaling-stroke" />
            ))}
            {draft.length > 0 && (
              <polyline points={points(draft)} fill="none" stroke="#facc15" strokeWidth={2} vectorEffect="non-scaling-stroke" />
            )}
            {draft.map(([x, y], i) => <circle key={i} cx={x * 100} cy={y * 100} r={0.8} fill="#facc15" />)}
          </svg>
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          <button className="btn-secondary" onClick={() => { setImageOk(true); setVersion((v) => v + 1); }}>Chụp lại</button>
          <span className="self-center text-xs text-black">Bấm lên ảnh để thêm đỉnh; cần ≥ 3 đỉnh cho một vùng.</span>
        </div>
      </div>
      <div className="space-y-3">
        <label className="block">
          <span className="label">Hướng di chuyển của vùng đang vẽ</span>
          <select className="input" value={movement} onChange={(e) => setMovement(e.target.value)}>
            {movements.map((m) => <option key={m} value={m}>{movementLabel(m)} ({m})</option>)}
          </select>
        </label>
        <div className="flex gap-2">
          <button className="btn-primary" disabled={draft.length < 3} onClick={finish}>Xong vùng ({draft.length} đỉnh)</button>
          <button className="btn-secondary" disabled={!draft.length} onClick={() => setDraft((d) => d.slice(0, -1))}>Xóa đỉnh</button>
        </div>
        <ul className="max-h-64 space-y-1 overflow-y-auto text-sm">
          {rois.map((roi, i) => (
            <li key={i} className="flex items-center justify-between rounded bg-slate-50 px-2 py-1">
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-sm" style={{ background: colorOf(roi.movement_id) }} />
                {roi.movement_id} <span className="text-xs text-black">({roi.polygon.length} đỉnh)</span>
              </span>
              <button className="text-xs text-black underline" onClick={() => setRois((r) => r.filter((_, j) => j !== i))}>xóa</button>
            </li>
          ))}
          {!rois.length && <li className="text-xs text-black">Chưa có vùng nào.</li>}
        </ul>
        <div className="flex gap-2">
          <button className="btn-primary" disabled={saving} onClick={() => onSave(rois)}>{saving ? "Đang lưu…" : "Lưu ROI"}</button>
          <button className="btn-secondary" onClick={() => { setRois(initial); setDraft([]); }}>Hoàn tác</button>
        </div>
      </div>
    </div>
  );
}
