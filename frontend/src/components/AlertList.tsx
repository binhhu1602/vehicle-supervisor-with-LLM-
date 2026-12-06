import type { Alert } from "../api/types";
import { Empty } from "./ui";

const TITLE: Record<Alert["code"], string> = {
  EMERGENCY_APPROACHING: "Xe ưu tiên đang tới",
  ACCIDENT: "Tai nạn chặn làn",
  SENSOR_FAILURE: "Cảm biến hỏng",
  CAMERA_OFFLINE: "Mất tín hiệu camera",
  LLM_FALLBACK: "LLM lỗi, chuyển Max-Pressure",
  OVERRIDE: "Can thiệp thủ công",
};

const LEVEL: Record<Alert["level"], string> = {
  info: "border-sky-200 bg-sky-50",
  warning: "border-amber-200 bg-amber-50",
  error: "border-red-200 bg-red-50",
};

export default function AlertList({ alerts }: { alerts: (Alert & { ts: string })[] }) {
  if (alerts.length === 0) return <Empty>Không có cảnh báo.</Empty>;
  return (
    <ul className="max-h-64 space-y-1.5 overflow-y-auto pr-1">
      {alerts.map((alert, i) => (
        <li key={`${alert.ts}-${i}`} className={`flex gap-2 rounded-lg border px-2.5 py-1.5 text-sm ${LEVEL[alert.level]}`}>
          <span className="flex-1">
            <b className="block text-xs">{TITLE[alert.code] ?? alert.code}</b>
            <span className="text-black">{alert.message}</span>
          </span>
          <span className="whitespace-nowrap text-xs text-black">{new Date(alert.ts).toLocaleTimeString("vi-VN")}</span>
        </li>
      ))}
    </ul>
  );
}
