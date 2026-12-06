import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import type { Health, Role } from "../api/types";
import { useAuth } from "../auth/AuthContext";

const NAV: { to: string; label: string; roles?: Role[] }[] = [
  { to: "/", label: "Giám sát trực tiếp" },
  { to: "/map", label: "Bản đồ" },
  { to: "/runs", label: "Lần chạy" },
  { to: "/compare", label: "So sánh" },
  { to: "/cameras", label: "Camera" },
  { to: "/scenarios", label: "Kịch bản" },
  { to: "/settings", label: "Cấu hình LLM", roles: ["admin", "operator"] },
  { to: "/users", label: "Người dùng", roles: ["admin"] },
];

const ROLE_LABEL: Record<Role, string> = { admin: "Quản trị", operator: "Vận hành", viewer: "Người xem" };

export default function Layout() {
  const { user, logout, can } = useAuth();
  const navigate = useNavigate();
  const fullBleed = useLocation().pathname === "/map"; // the map fills the whole content area
  const health = useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/health"), refetchInterval: 5000 });
  const items = NAV.filter((item) => !item.roles || can(...item.roles));
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-56 shrink-0 flex-col border-r border-slate-300 bg-white text-black md:flex">
        <div className="border-b border-slate-200 px-4 py-5">
          <div className="text-lg font-bold">SmartLight</div>
          <div className="text-xs">Điều khiển giao thông bằng LLM và camera</div>
        </div>
        <nav className="flex-1 space-y-0.5 px-2 py-3">
          {items.map((item) => (
            <NavLink key={item.to} to={item.to} end={item.to === "/"}
              className={({ isActive }) =>
                `block rounded-lg px-3 py-2 text-sm ${isActive ? "bg-slate-200 font-semibold" : "hover:bg-slate-100"}`}>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-200 px-4 py-3 text-xs">
          {health.data && (
            <div className="mb-2">
              Chế độ: <b>{health.data.sim_mode === "mock" ? "mô phỏng giả (mock)" : "SUMO thật"}</b>
            </div>
          )}
          <div className="font-semibold">{user?.username}</div>
          <div>{user ? ROLE_LABEL[user.role] : ""}</div>
          <button className="mt-2 underline" onClick={logout}>Đăng xuất</button>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-300 bg-white px-4 py-2 md:hidden">
          <span className="font-bold">SmartLight</span>
          <select className="input w-auto" value=""
            onChange={(e) => (e.target.value === "logout" ? logout() : e.target.value && navigate(e.target.value))}>
            <option value="">Menu</option>
            {items.map((item) => (
              <option key={item.to} value={item.to}>{item.label}</option>
            ))}
            <option value="logout">Đăng xuất ({user?.username})</option>
          </select>
        </header>
        <main className={fullBleed ? "w-full flex-1" : "mx-auto w-full max-w-[1500px] flex-1 p-4 md:p-6"}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
