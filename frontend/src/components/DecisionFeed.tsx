import type { Decision } from "../api/types";
import { formatSimTime } from "../utils/format";
import { Empty, SourceBadge } from "./ui";

export function DecisionItem({ decision }: { decision: Decision }) {
  return (
    <li className="py-2">
      <div className="flex flex-wrap items-center gap-2 text-xs text-black">
        <span className="font-mono">#{decision.step}</span>
        <span className="font-mono">{formatSimTime(decision.sim_time)}</span>
        <SourceBadge source={decision.source} />
        <span className="font-semibold">chọn Pha {decision.phase_id}</span>
        {decision.mp_phase_id != null && (
          <span className={decision.matches_mp ? "" : "font-semibold"}>
            {decision.matches_mp ? "= MP" : `khác MP (${decision.mp_phase_id})`}
          </span>
        )}
        {decision.llm_latency_ms > 0 && <span>{(decision.llm_latency_ms / 1000).toFixed(1)}s</span>}
      </div>
      <p className="mt-0.5 text-sm text-black">{decision.explanation}</p>
      {decision.tool_calls.length > 0 && (
        <div className="mt-1 flex flex-wrap gap-1">
          {decision.tool_calls.map((call, i) => (
            <span key={i} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-black">
              {call.name}{call.success ? "" : " (lỗi)"}
            </span>
          ))}
        </div>
      )}
      {decision.override && (
        <p className="mt-1 text-xs text-black">Can thiệp bởi {decision.override.user_id}, còn {decision.override.remaining_steps} bước</p>
      )}
    </li>
  );
}

export default function DecisionFeed({ decisions, limit = 30 }: { decisions: Decision[]; limit?: number }) {
  if (decisions.length === 0) return <Empty>Chưa có quyết định nào.</Empty>;
  return (
    <ul className="max-h-[460px] divide-y divide-slate-100 overflow-y-auto pr-1">
      {decisions.slice(0, limit).map((d) => (
        <DecisionItem key={d.step} decision={d} />
      ))}
    </ul>
  );
}
