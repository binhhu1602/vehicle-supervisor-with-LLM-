import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, errorMessage, get, patch, post } from "../api/client";
import type { Role, UserCreate, UserOut } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Card, ErrorText, Field } from "../components/ui";
import { formatDate } from "../utils/format";

const ROLES: { value: Role; label: string }[] = [
  { value: "admin", label: "Quản trị" },
  { value: "operator", label: "Vận hành" },
  { value: "viewer", label: "Người xem" },
];

export default function UsersPage() {
  const { user: me } = useAuth();
  const queryClient = useQueryClient();
  const users = useQuery({ queryKey: ["users"], queryFn: () => get<UserOut[]>("/users") });
  const [form, setForm] = useState<UserCreate>({ username: "", password: "", role: "operator" });
  const [error, setError] = useState<string | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["users"] });
  const create = useMutation({
    mutationFn: (body: UserCreate) => post<UserOut>("/users", body),
    onSuccess: () => { setForm({ username: "", password: "", role: "operator" }); refresh(); },
  });
  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try { await fn(); refresh(); } catch (e) { setError(errorMessage(e)); }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(form); };

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Người dùng</h1>
      <Card title="Thêm người dùng">
        <form onSubmit={submit} className="grid gap-3 md:grid-cols-4">
          <Field label="Tên đăng nhập"><input className="input" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></Field>
          <Field label="Mật khẩu (≥ 6 ký tự)"><input className="input" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
          <Field label="Vai trò">
            <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
              {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
            </select>
          </Field>
          <div className="flex items-end"><button className="btn-primary" disabled={create.isPending}>Thêm</button></div>
        </form>
        <div className="mt-2"><ErrorText error={create.error ? errorMessage(create.error) : null} /></div>
      </Card>
      <Card>
        <ErrorText error={error} />
        <table className="table">
          <thead><tr><th>Tên</th><th>Vai trò</th><th>Trạng thái</th><th>Tạo lúc</th><th /></tr></thead>
          <tbody>
            {users.data?.map((u) => (
              <tr key={u.id}>
                <td className="font-medium">{u.username}{u.id === me?.id && <span className="ml-1 text-xs text-black">(bạn)</span>}</td>
                <td>
                  <select className="input w-36" value={u.role} disabled={u.id === me?.id}
                    onChange={(e) => act(() => patch(`/users/${u.id}`, { role: e.target.value }))}>
                    {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                  </select>
                </td>
                <td>{u.is_active ? <span className="text-black">Hoạt động</span> : <span className="text-black">Đã khóa</span>}</td>
                <td className="text-xs">{formatDate(u.created_at)}</td>
                <td className="whitespace-nowrap text-right">
                  {u.id !== me?.id && (
                    <>
                      <button className="text-black underline" onClick={() => {
                        const password = window.prompt(`Mật khẩu mới cho ${u.username} (≥ 6 ký tự):`);
                        if (password) act(() => patch(`/users/${u.id}`, { password }));
                      }}>Đặt lại mật khẩu</button>
                      <span className="mx-1 text-black">|</span>
                      {u.is_active ? (
                        <button className="text-black underline" onClick={() => act(() => del(`/users/${u.id}`))}>Khóa</button>
                      ) : (
                        <button className="text-black underline" onClick={() => act(() => patch(`/users/${u.id}`, { is_active: true }))}>Mở khóa</button>
                      )}
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
