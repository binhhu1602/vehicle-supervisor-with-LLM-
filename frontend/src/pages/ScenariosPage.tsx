import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { errorMessage, get, post } from "../api/client";
import type { EventConfigCreate, EventConfigDetail, ScenarioOut } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Card, ErrorText, Field } from "../components/ui";
import { movementLabel } from "../utils/format";

type Vehicle = EventConfigCreate["special_vehicles"] extends (infer T)[] | undefined ? T : never;
type Accident = EventConfigCreate["accidents"] extends (infer T)[] | undefined ? T : never;
type Failure = EventConfigCreate["sensor_failures"] extends (infer T)[] | undefined ? T : never;

function EventForm({ scenario, onCreated }: { scenario: ScenarioOut; onCreated: () => void }) {
  const [name, setName] = useState("my_events");
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [accidents, setAccidents] = useState<Accident[]>([]);
  const [failures, setFailures] = useState<Failure[]>([]);
  const incoming = [...new Set(scenario.movements.map((m) => m.split("--")[0]))];
  const sensors = scenario.movements.filter((m) => !m.endsWith("--r"));
  const create = useMutation({
    mutationFn: () => post<EventConfigDetail>(`/scenarios/${scenario.name}/events`, {
      name, special_vehicles: vehicles, accidents, sensor_failures: failures,
    }),
    onSuccess: onCreated,
  });
  const update = <T,>(list: T[], setList: (v: T[]) => void, i: number, patch: Partial<T>) =>
    setList(list.map((item, j) => (j === i ? { ...item, ...patch } : item)));

  return (
    <div className="space-y-4">
      <Field label="Tên file (không dấu, không khoảng trắng)">
        <input className="input max-w-xs" value={name} onChange={(e) => setName(e.target.value)} />
      </Field>

      <div>
        <div className="mb-1 flex items-center justify-between">
          <h3 className="text-sm font-semibold">Xe ưu tiên</h3>
          <button className="btn-secondary" onClick={() => setVehicles([...vehicles, {
            id: `ambulance_${vehicles.length + 1}`, vehicle_type: "ambulance", depart_time: 20, route: [incoming[0], scenario.edges.find((e) => !incoming.includes(e)) ?? ""], priority: 1,
          }])}>Thêm</button>
        </div>
        {vehicles.map((v, i) => (
          <div key={i} className="mb-2 grid grid-cols-2 gap-2 md:grid-cols-6">
            <input className="input" value={v.id} onChange={(e) => update(vehicles, setVehicles, i, { id: e.target.value })} />
            <select className="input" value={v.vehicle_type} onChange={(e) => update(vehicles, setVehicles, i, { vehicle_type: e.target.value as Vehicle["vehicle_type"] })}>
              {["ambulance", "fire", "police", "rescue"].map((t) => <option key={t}>{t}</option>)}
            </select>
            <input className="input" type="number" title="Thời điểm xuất phát (s)" value={v.depart_time} onChange={(e) => update(vehicles, setVehicles, i, { depart_time: Number(e.target.value) })} />
            <select className="input" title="Đường vào" value={v.route[0]} onChange={(e) => update(vehicles, setVehicles, i, { route: [e.target.value, v.route[1]] })}>
              {incoming.map((e) => <option key={e}>{e}</option>)}
            </select>
            <select className="input" title="Đường ra" value={v.route[1]} onChange={(e) => update(vehicles, setVehicles, i, { route: [v.route[0], e.target.value] })}>
              {scenario.edges.filter((e) => !incoming.includes(e)).map((e) => <option key={e}>{e}</option>)}
            </select>
            <button className="text-sm text-black" onClick={() => setVehicles(vehicles.filter((_, j) => j !== i))}>xóa</button>
          </div>
        ))}
      </div>

      <div>
        <div className="mb-1 flex items-center justify-between">
          <h3 className="text-sm font-semibold">Tai nạn (chặn một làn)</h3>
          <button className="btn-secondary" onClick={() => setAccidents([...accidents, {
            id: `accident_${accidents.length + 1}`, depart_time: 150, edge_id: incoming[0], lane_index: 1, position: 100, type: "parked_car", duration: 50,
          }])}>Thêm</button>
        </div>
        {accidents.map((a, i) => (
          <div key={i} className="mb-2 grid grid-cols-2 gap-2 md:grid-cols-7">
            <input className="input" value={a.id} onChange={(e) => update(accidents, setAccidents, i, { id: e.target.value })} />
            <input className="input" type="number" title="Bắt đầu (s)" value={a.depart_time} onChange={(e) => update(accidents, setAccidents, i, { depart_time: Number(e.target.value) })} />
            <select className="input" value={a.edge_id} onChange={(e) => update(accidents, setAccidents, i, { edge_id: e.target.value })}>
              {incoming.map((e) => <option key={e}>{e}</option>)}
            </select>
            <input className="input" type="number" min={0} title="Làn (0 = ngoài cùng)" value={a.lane_index} onChange={(e) => update(accidents, setAccidents, i, { lane_index: Number(e.target.value) })} />
            <input className="input" type="number" min={0} title="Vị trí trên đường (m)" value={a.position} onChange={(e) => update(accidents, setAccidents, i, { position: Number(e.target.value) })} />
            <input className="input" type="number" min={1} title="Thời lượng (s)" value={a.duration} onChange={(e) => update(accidents, setAccidents, i, { duration: Number(e.target.value) })} />
            <button className="text-sm text-black" onClick={() => setAccidents(accidents.filter((_, j) => j !== i))}>xóa</button>
          </div>
        ))}
      </div>

      <div>
        <div className="mb-1 flex items-center justify-between">
          <h3 className="text-sm font-semibold">Hỏng cảm biến</h3>
          <button className="btn-secondary" onClick={() => setFailures([...failures, {
            id: `sensor_fail_${failures.length + 1}`, depart_time: 300, detector_id: sensors[0], duration: 50,
          }])}>Thêm</button>
        </div>
        {failures.map((f, i) => (
          <div key={i} className="mb-2 grid grid-cols-2 gap-2 md:grid-cols-5">
            <input className="input" value={f.id} onChange={(e) => update(failures, setFailures, i, { id: e.target.value })} />
            <input className="input" type="number" title="Bắt đầu (s)" value={f.depart_time} onChange={(e) => update(failures, setFailures, i, { depart_time: Number(e.target.value) })} />
            <select className="input" value={f.detector_id} onChange={(e) => update(failures, setFailures, i, { detector_id: e.target.value })}>
              {sensors.map((m) => <option key={m} value={m}>{movementLabel(m)}</option>)}
            </select>
            <input className="input" type="number" min={1} title="Thời lượng (s)" value={f.duration} onChange={(e) => update(failures, setFailures, i, { duration: Number(e.target.value) })} />
            <button className="text-sm text-black" onClick={() => setFailures(failures.filter((_, j) => j !== i))}>xóa</button>
          </div>
        ))}
      </div>
      <p className="text-xs text-black">Mọi thời gian tính bằng giây kể từ lúc bắt đầu mô phỏng. Di chuột lên ô để xem ý nghĩa.</p>
      <div className="flex items-center gap-3">
        <button className="btn-primary" disabled={create.isPending} onClick={() => create.mutate()}>Lưu kịch bản sự kiện</button>
        <ErrorText error={create.error ? errorMessage(create.error) : null} />
      </div>
    </div>
  );
}

export default function ScenariosPage() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const scenarios = useQuery({ queryKey: ["scenarios"], queryFn: () => get<ScenarioOut[]>("/scenarios") });
  const [view, setView] = useState<{ scenario: string; name: string } | null>(null);
  const [creating, setCreating] = useState<string | null>(null);
  const detail = useQuery({
    queryKey: ["event-config", view],
    queryFn: () => get<EventConfigDetail>(`/scenarios/${view!.scenario}/events/${view!.name}`),
    enabled: Boolean(view),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Kịch bản & sự kiện</h1>
      <div className="grid gap-4 lg:grid-cols-2">
        {scenarios.data?.map((s) => (
          <Card key={s.name} title={s.name === "4way" ? "Ngã tư (4way)" : "Ngã ba (3way)"} actions={
            can("admin", "operator") && <button className="btn-secondary" onClick={() => setCreating(creating === s.name ? null : s.name)}>Sự kiện mới</button>
          }>
            <div className="mb-3 text-xs text-black">
              {s.movements.length} hướng di chuyển · {Object.keys(s.phase_movements).length} pha
              <ul className="mt-1 space-y-0.5">
                {Object.entries(s.phase_movements).map(([p, ms]) => <li key={p}><b>Pha {p}:</b> {ms.map(movementLabel).join(", ")}</li>)}
              </ul>
            </div>
            <table className="table">
              <thead><tr><th>File sự kiện</th><th>Xe ưu tiên</th><th>Tai nạn</th><th>Hỏng cảm biến</th></tr></thead>
              <tbody>
                {s.event_configs.map((c) => (
                  <tr key={c.name} className="cursor-pointer hover:bg-slate-50" onClick={() => setView({ scenario: s.name, name: c.name })}>
                    <td className="text-black">{c.name}</td><td>{c.special_vehicles}</td><td>{c.accidents}</td><td>{c.sensor_failures}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        ))}
      </div>
      {creating && scenarios.data && (
        <Card title={`Tạo sự kiện cho ${creating}`}>
          <EventForm scenario={scenarios.data.find((s) => s.name === creating)!} onCreated={() => {
            setCreating(null);
            queryClient.invalidateQueries({ queryKey: ["scenarios"] });
          }} />
        </Card>
      )}
      {view && (
        <Card title={`${view.scenario} / ${view.name}.yaml`} actions={<button className="btn-secondary" onClick={() => setView(null)}>Đóng</button>}>
          <pre className="overflow-x-auto rounded-lg border border-slate-300 bg-slate-50 p-3 text-xs text-black">{detail.data?.yaml ?? "…"}</pre>
        </Card>
      )}
    </div>
  );
}
