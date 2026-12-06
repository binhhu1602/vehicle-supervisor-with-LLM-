import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, errorMessage, get, patch, post } from "../api/client";
import type { LLMProfileCreate, LLMProfileOut, LLMTestResult } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Card, Empty, ErrorText, Field } from "../components/ui";

const PRESETS: Record<string, Partial<LLMProfileCreate>> = {
  OpenAI: { model: "gpt-4o-mini", base_url: "https://api.openai.com/v1", extra_body: {} },
  DeepSeek: { model: "deepseek-chat", base_url: "https://api.deepseek.com/v1", extra_body: { thinking: { type: "disabled" } } },
  "Ollama (local)": { model: "qwen2.5:7b", base_url: "http://localhost:11434/v1", extra_body: {} },
};

function ProfileForm({ initial, onDone }: { initial?: LLMProfileOut; onDone: () => void }) {
  const [form, setForm] = useState<LLMProfileCreate>({
    name: initial?.name ?? "", model: initial?.model ?? "gpt-4o-mini", base_url: initial?.base_url ?? "https://api.openai.com/v1",
    api_key: "", temperature: initial?.temperature ?? 0, max_iterations: initial?.max_iterations ?? 8,
    max_tool_rounds: initial?.max_tool_rounds ?? 2, extra_body: initial?.extra_body ?? {},
  });
  const [extra, setExtra] = useState(JSON.stringify(form.extra_body ?? {}));
  const [error, setError] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (body: LLMProfileCreate) =>
      initial ? patch(`/llm-profiles/${initial.id}`, { ...body, api_key: body.api_key || undefined }) : post("/llm-profiles", body),
    onSuccess: onDone,
    onError: (e) => setError(errorMessage(e)),
  });
  const set = <K extends keyof LLMProfileCreate>(k: K, v: LLMProfileCreate[K]) => setForm((f) => ({ ...f, [k]: v }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    try {
      save.mutate({ ...form, extra_body: JSON.parse(extra || "{}") });
    } catch {
      setError("extra_body phải là JSON hợp lệ");
    }
  };
  return (
    <form onSubmit={submit} className="grid gap-3 md:grid-cols-3">
      {!initial && (
        <div className="flex flex-wrap gap-2 md:col-span-3">
          {Object.entries(PRESETS).map(([name, preset]) => (
            <button type="button" key={name} className="btn-secondary"
              onClick={() => { setForm((f) => ({ ...f, ...preset, name: f.name || name })); setExtra(JSON.stringify(preset.extra_body ?? {})); }}>
              {name}
            </button>
          ))}
        </div>
      )}
      <Field label="Tên"><input className="input" value={form.name} onChange={(e) => set("name", e.target.value)} required /></Field>
      <Field label="Model"><input className="input" value={form.model} onChange={(e) => set("model", e.target.value)} required /></Field>
      <Field label="Base URL (OpenAI-compatible)"><input className="input" value={form.base_url} onChange={(e) => set("base_url", e.target.value)} /></Field>
      <Field label={initial ? `API key (đang lưu ${initial.api_key_hint}; để trống = giữ nguyên)` : "API key"}>
        <input className="input" type="password" autoComplete="off" value={form.api_key} onChange={(e) => set("api_key", e.target.value)} required={!initial} />
      </Field>
      <Field label="Temperature"><input className="input" type="number" min={0} max={2} step={0.1} value={form.temperature} onChange={(e) => set("temperature", Number(e.target.value))} /></Field>
      <Field label="Số vòng gọi tool tối đa / quyết định"><input className="input" type="number" min={0} max={10} value={form.max_tool_rounds} onChange={(e) => set("max_tool_rounds", Number(e.target.value))} /></Field>
      <Field label="extra_body (JSON, tùy nhà cung cấp)"><input className="input font-mono" value={extra} onChange={(e) => setExtra(e.target.value)} /></Field>
      <div className="flex items-end gap-3 md:col-span-2">
        <button className="btn-primary" disabled={save.isPending}>{initial ? "Lưu thay đổi" : "Thêm cấu hình"}</button>
        <ErrorText error={error} />
      </div>
    </form>
  );
}

export default function SettingsPage() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const profiles = useQuery({ queryKey: ["llm-profiles"], queryFn: () => get<LLMProfileOut[]>("/llm-profiles") });
  const [editing, setEditing] = useState<LLMProfileOut | "new" | null>(null);
  const [tests, setTests] = useState<Record<string, LLMTestResult | "pending">>({});
  const refresh = () => { setEditing(null); queryClient.invalidateQueries({ queryKey: ["llm-profiles"] }); };
  const test = async (id: string) => {
    setTests((t) => ({ ...t, [id]: "pending" }));
    try {
      const result = await post<LLMTestResult>(`/llm-profiles/${id}/test`);
      setTests((t) => ({ ...t, [id]: result }));
    } catch (e) {
      setTests((t) => ({ ...t, [id]: { ok: false, latency_ms: 0, message: errorMessage(e) } }));
    }
  };
  const admin = can("admin");

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">Cấu hình LLM</h1>
          <p className="text-sm text-black">API key được mã hóa trong cơ sở dữ liệu và không bao giờ hiển thị lại.</p>
        </div>
        {admin && <button className="btn-primary" onClick={() => setEditing(editing === "new" ? null : "new")}>Thêm</button>}
      </div>
      {editing && (
        <Card title={editing === "new" ? "Cấu hình mới" : `Sửa ${editing.name}`}>
          <ProfileForm initial={editing === "new" ? undefined : editing} onDone={refresh} />
        </Card>
      )}
      <Card>
        {profiles.data?.length ? (
          <table className="table">
            <thead><tr><th>Tên</th><th>Model</th><th>Base URL</th><th>Key</th><th>Kiểm tra</th><th /></tr></thead>
            <tbody>
              {profiles.data.map((p) => {
                const result = tests[p.id];
                return (
                  <tr key={p.id}>
                    <td className="font-medium">{p.name}</td>
                    <td className="font-mono text-xs">{p.model}</td>
                    <td className="font-mono text-xs">{p.base_url}</td>
                    <td className="font-mono text-xs">{p.api_key_hint}</td>
                    <td className="max-w-xs text-xs">
                      {result === "pending" ? "Đang gọi…" : result ? (
                        <span className={result.ok ? "text-black" : "text-black"}>{result.ok ? "Thành công:" : "Lỗi:"} {result.message} ({Math.round(result.latency_ms)} ms)</span>
                      ) : null}
                    </td>
                    <td className="whitespace-nowrap text-right">
                      {admin && (
                        <>
                          <button className="text-black underline" onClick={() => test(p.id)}>Kiểm tra</button>
                          <span className="mx-1 text-black">|</span>
                          <button className="text-black underline" onClick={() => setEditing(p)}>Sửa</button>
                          <span className="mx-1 text-black">|</span>
                          <button className="text-black underline"
                            onClick={async () => { if (window.confirm(`Xóa ${p.name}?`)) { await del(`/llm-profiles/${p.id}`); refresh(); } }}>Xóa</button>
                        </>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : (
          <Empty>Chưa có cấu hình LLM. Ở chế độ mock vẫn chạy được bộ điều khiển LLM giả lập.</Empty>
        )}
      </Card>
    </div>
  );
}
