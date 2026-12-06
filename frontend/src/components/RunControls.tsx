import { useState } from "react";
import { del, errorMessage, post } from "../api/client";
import type { RunStatic, RunStatus } from "../api/types";
import { movementLabel } from "../utils/format";
import { ErrorText } from "./ui";

export default function RunControls({ runId, status, staticInfo }: {
  runId: string;
  status: RunStatus | null;
  staticInfo: RunStatic | null;
}) {
  const [phase, setPhase] = useState(0);
  const [hold, setHold] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const active = status === "running" || status === "paused";

  const act = async (fn: () => Promise<unknown>, done?: string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn();
      if (done) setNotice(done);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {status === "paused" ? (
          <button className="btn-primary" disabled={busy} onClick={() => act(() => post(`/runs/${runId}/resume`))}>
            Tiếp tục
          </button>
        ) : (
          <button className="btn-secondary" disabled={busy || status !== "running"} onClick={() => act(() => post(`/runs/${runId}/pause`))}>
            Tạm dừng
          </button>
        )}
        <button className="btn-danger" disabled={busy || !active}
          onClick={() => window.confirm("Dừng lần chạy này?") && act(() => post(`/runs/${runId}/stop`))}>
          Dừng
        </button>
      </div>

      {staticInfo && (
        <div className="rounded-lg border border-rose-200 bg-rose-50/50 p-3">
          <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-black">Can thiệp thủ công</div>
          <div className="grid grid-cols-[1fr_90px] gap-2">
            <select className="input" value={phase} onChange={(e) => setPhase(Number(e.target.value))} disabled={!active}>
              {Object.entries(staticInfo.phase_movements).map(([id, movements]) => (
                <option key={id} value={id}>
                  Pha {id}: {movements.map(movementLabel).join(", ")}
                </option>
              ))}
            </select>
            <input className="input" type="number" min={1} max={100} value={hold} disabled={!active}
              onChange={(e) => setHold(Math.max(1, Math.min(100, Number(e.target.value) || 1)))} title="Số bước giữ" />
          </div>
          <div className="mt-2 flex gap-2">
            <button className="btn-danger" disabled={busy || !active}
              onClick={() => act(() => post(`/runs/${runId}/override`, { phase_id: phase, hold_steps: hold }), `Đã ép pha ${phase} trong ${hold} bước`)}>
              Ép pha
            </button>
            <button className="btn-secondary" disabled={busy || !active}
              onClick={() => act(() => del(`/runs/${runId}/override`), "Đã hủy can thiệp")}>
              Hủy can thiệp
            </button>
          </div>
          <p className="mt-2 text-xs text-black">Mỗi bước khoảng 5 giây mô phỏng. Mọi thao tác đều được ghi nhật ký.</p>
        </div>
      )}
      {notice && <p className="text-sm text-black">{notice}</p>}
      <ErrorText error={error} />
    </div>
  );
}
