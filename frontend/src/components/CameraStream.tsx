import { useState } from "react";
import { authUrl } from "../api/client";

/** MJPEG stream of a camera's annotated frames (falls back to a message if no frames). */
export default function CameraStream({ cameraId, annotated = true }: { cameraId: string; annotated?: boolean }) {
  const [failed, setFailed] = useState(false);
  const [key, setKey] = useState(0);
  if (failed) {
    return (
      <div className="flex aspect-square w-full flex-col items-center justify-center gap-2 rounded-lg bg-slate-200 text-sm text-black">
        Không nhận được hình từ camera.
        <button className="btn-secondary" onClick={() => { setFailed(false); setKey((k) => k + 1); }}>
          Thử lại
        </button>
      </div>
    );
  }
  return (
    <img key={key} alt="Camera" className="w-full rounded-lg bg-slate-200"
      src={authUrl(`/cameras/${cameraId}/stream`, { annotated: String(annotated), v: String(key) })}
      onError={() => setFailed(true)} />
  );
}
