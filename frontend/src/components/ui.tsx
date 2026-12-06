import type { ReactNode } from "react";
import type { DecisionSource, RunStatus } from "../api/types";
import { SOURCE_COLOR, SOURCE_LABEL, STATUS_COLOR, STATUS_LABEL } from "../utils/format";

export function Card({ title, actions, children, className = "" }: {
  title?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`card p-4 ${className}`}>
      {(title || actions) && (
        <div className="mb-3 flex items-center justify-between gap-2">
          {title && <h2 className="card-title">{title}</h2>}
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function StatusBadge({ status }: { status: RunStatus | null }) {
  if (!status) return null;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_COLOR[status]}`}>
      {STATUS_LABEL[status]}
    </span>
  );
}

export function SourceBadge({ source }: { source: DecisionSource }) {
  return (
    <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${SOURCE_COLOR[source]}`}>
      {SOURCE_LABEL[source]}
    </span>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-black">{hint}</span>}
    </label>
  );
}

export function ErrorText({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-black">{error}</p>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-black">{children}</p>;
}

export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2">
      <div className="text-xs text-black">{label}</div>
      <div className="text-lg font-semibold text-black">{value}</div>
      {sub && <div className="text-xs text-black">{sub}</div>}
    </div>
  );
}
