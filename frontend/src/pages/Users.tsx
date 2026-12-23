import { FormEvent, useState } from "react";
import { api, fmtDate, patch, post, ROLES, User } from "../api";
import { Card, ErrorBox, Field, useAsync } from "../components/ui";
import { useAuth } from "../main";

export default function Users({ tab = "users" }: { tab?: "users" | "audit" }) {
  const [t, setT] = useState(tab);
  return (
    <div className="space-y-6">
      <div><h1 className="h1">{t === "users" ? "User Management" : "Administration"}</h1><p className="muted">Roles, GPU and storage quotas, and the audit log.</p></div>
      <div className="flex gap-2"><button className={`btn ${t === "users" ? "border-brand bg-brand-soft" : ""}`} onClick={() => setT("users")}>Users and quotas</button>
        <button className={`btn ${t === "audit" ? "border-brand bg-brand-soft" : ""}`} onClick={() => setT("audit")}>Audit log</button></div>
      {t === "users" ? <UserTable /> : <Audit />}
    </div>
  );
}

function UserTable() {
  const { user: me } = useAuth();
  const { data, error, reload } = useAsync(() => api<User[]>("/api/users"), []);
  const [f, setF] = useState({ email: "", full_name: "", department: "", password: "", role: "student" });
  const [err, setErr] = useState<string | null>(null);
  async function create(e: FormEvent) { e.preventDefault(); try { await post("/api/users", f); setF({ email: "", full_name: "", department: "", password: "", role: "student" }); reload(); setErr(null); } catch (x: any) { setErr(x.message); } }
  const upd = (u: User, body: any) => patch(`/api/users/${u.id}`, body).then(reload).catch(e => setErr(e.message));
  return (
    <div className="grid xl:grid-cols-4 gap-4">
      <Card title="Create an account">
        <form onSubmit={create} className="space-y-2">
          {(["full_name", "email", "department", "password"] as const).map(k => <Field key={k} label={k.replace("_", " ")} htmlFor={`c${k}`}><input id={`c${k}`} className="input" type={k === "password" ? "password" : "text"} required={k !== "department"} value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></Field>)}
          <Field label="Role" htmlFor="cr"><select id="cr" className="input" value={f.role} onChange={e => setF({ ...f, role: e.target.value })}>{Object.entries(ROLES).filter(([k]) => k !== "super_admin" || me?.role === "super_admin").map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <ErrorBox error={err} /><button className="btn-primary">Create</button>
        </form>
      </Card>
      <Card title="Users" className="xl:col-span-3"><ErrorBox error={error} />
        <div className="overflow-x-auto"><table className="table"><thead><tr><th>User</th><th>Role</th><th>GPU hours (used / quota)</th><th>Concurrent jobs</th><th>Storage MB (used / quota)</th><th>Active</th><th>Last login</th></tr></thead><tbody>
          {data?.map(u => <tr key={u.id}><td><b>{u.full_name}</b><div className="muted">{u.email} · {u.department}</div></td>
            <td><select className="input" value={u.role} disabled={u.role === "super_admin" && me?.role !== "super_admin"} onChange={e => upd(u, { role: e.target.value })}>{Object.entries(ROLES).map(([k, v]) => <option key={k} value={k} disabled={k === "super_admin" && me?.role !== "super_admin"}>{v}</option>)}</select></td>
            <td className="whitespace-nowrap">{u.gpu_hours_used.toFixed(2)} / <input className="input w-20 inline" type="number" defaultValue={u.gpu_quota_hours} onBlur={e => +e.target.value !== u.gpu_quota_hours && upd(u, { gpu_quota_hours: +e.target.value })} aria-label="GPU quota hours" /></td>
            <td><input className="input w-16" type="number" defaultValue={u.max_concurrent_jobs} onBlur={e => +e.target.value !== u.max_concurrent_jobs && upd(u, { max_concurrent_jobs: +e.target.value })} aria-label="Concurrent jobs" /></td>
            <td className="whitespace-nowrap">{u.storage_used_mb.toFixed(1)} / <input className="input w-24 inline" type="number" defaultValue={u.storage_quota_mb} onBlur={e => +e.target.value !== u.storage_quota_mb && upd(u, { storage_quota_mb: +e.target.value })} aria-label="Storage quota MB" /></td>
            <td><input type="checkbox" checked={u.is_active} disabled={u.id === me?.id} onChange={e => upd(u, { is_active: e.target.checked })} aria-label="Active" /></td><td className="text-xs">{fmtDate(u.last_login_at)}</td></tr>)}
        </tbody></table></div>
      </Card>
    </div>
  );
}

function Audit() {
  const { data, error } = useAsync(() => api<any[]>("/api/audit?limit=500"), []);
  return <Card title="Audit log (latest 500)"><ErrorBox error={error} /><div className="overflow-x-auto"><table className="table"><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Target</th><th>Detail</th><th>IP</th></tr></thead><tbody>
    {data?.map(r => <tr key={r.id}><td className="text-xs whitespace-nowrap">{fmtDate(r.time)}</td><td>{r.user}</td><td className="font-mono text-xs">{r.action}</td><td className="text-xs">{r.target}</td><td className="text-xs font-mono">{JSON.stringify(r.detail)}</td><td className="text-xs">{r.ip}</td></tr>)}</tbody></table></div></Card>;
}
