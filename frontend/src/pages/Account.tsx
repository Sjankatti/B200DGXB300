import { useState } from "react";
import { api, del, fmtDate, post, ROLES } from "../api";
import { Card, ErrorBox, useAsync } from "../components/ui";
import { useAuth } from "../main";

export default function Account() {
  const { user } = useAuth();
  const keys = useAsync(() => api<any[]>("/api/apikeys"), []);
  const [name, setName] = useState(""); const [shown, setShown] = useState<string | null>(null); const [err, setErr] = useState<string | null>(null);
  return (
    <div className="space-y-6 max-w-3xl">
      <h1 className="h1">My account</h1>
      <Card title="Profile and quotas"><dl className="grid grid-cols-2 gap-2 text-sm">
        <dt className="muted">Name</dt><dd>{user?.full_name}</dd><dt className="muted">Email</dt><dd>{user?.email}</dd><dt className="muted">Role</dt><dd>{ROLES[user?.role || ""]}</dd>
        <dt className="muted">GPU hours</dt><dd>{user?.gpu_hours_used.toFixed(2)} used of {user?.gpu_quota_hours}</dd><dt className="muted">Concurrent jobs</dt><dd>{user?.max_concurrent_jobs}</dd>
        <dt className="muted">Storage</dt><dd>{user?.storage_used_mb.toFixed(1)} MB used of {user?.storage_quota_mb} MB</dd></dl></Card>
      <Card title="API keys">
        <p className="muted mb-3">Use a key in the <code>X-API-Key</code> header to call the API from scripts. Developers, faculty and research scholars can create keys.</p>
        <form className="flex gap-2 mb-3" onSubmit={async e => { e.preventDefault(); try { const r = await post(`/api/apikeys?name=${encodeURIComponent(name)}`); setShown(r.key); setName(""); keys.reload(); setErr(null); } catch (x: any) { setErr(x.message); } }}>
          <input className="input" placeholder="Key name, e.g. lab-notebook" required value={name} onChange={e => setName(e.target.value)} /><button className="btn-primary">Create key</button></form>
        <ErrorBox error={err} />
        {shown && <div className="rounded-lg bg-brand-soft border border-brand p-3 text-sm mb-3">Copy this key now; it is not shown again:<div className="font-mono break-all mt-1">{shown}</div>
          <button className="btn mt-2" onClick={() => navigator.clipboard?.writeText(shown).catch(() => {})}>Copy</button></div>}
        <table className="table"><thead><tr><th>Name</th><th>Prefix</th><th>Created</th><th></th></tr></thead><tbody>
          {keys.data?.map(k => <tr key={k.id}><td>{k.name}</td><td className="font-mono text-xs">{k.prefix}…</td><td>{fmtDate(k.created_at)}</td><td>{k.revoked ? <span className="muted">revoked</span> : <button className="btn-danger" onClick={() => del(`/api/apikeys/${k.id}`).then(keys.reload)}>Revoke</button>}</td></tr>)}</tbody></table>
      </Card>
    </div>
  );
}
