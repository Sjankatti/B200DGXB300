import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { api, Dataset, fmtBytes, fmtDate, Project, TASKS } from "../api";
import { Card, Empty, ErrorBox, Field, useAsync } from "../components/ui";

export default function Datasets() {
  const projects = useAsync(() => api<Project[]>("/api/projects"), []);
  const [pid, setPid] = useState<string>("");
  const list = useAsync(() => api<Dataset[]>(`/api/datasets${pid ? `?project_id=${pid}` : ""}`), [pid]);
  const [f, setF] = useState({ name: "", task: "tabular_classification", target: "", project: "" });
  const [file, setFile] = useState<File | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pct, setPct] = useState<number | null>(null);
  function upload(e: FormEvent) {
    e.preventDefault(); setErr(null);
    if (!file) return setErr("Choose a file.");
    const fd = new FormData();
    fd.append("project_id", f.project); fd.append("name", f.name || file.name.replace(/\.[^.]+$/, "")); fd.append("task", f.task);
    if (f.target) fd.append("target_column", f.target);
    fd.append("file", file);
    const x = new XMLHttpRequest();  // XHR gives upload progress for large ZIPs
    x.open("POST", "/api/datasets/upload");
    x.setRequestHeader("Authorization", `Bearer ${localStorage.getItem("aif.token") || ""}`);
    x.upload.onprogress = ev => ev.lengthComputable && setPct(Math.round(100 * ev.loaded / ev.total));
    x.onload = () => { setPct(null); if (x.status === 201) { setF({ ...f, name: "", target: "" }); setFile(null); list.reload(); } else { try { setErr(JSON.parse(x.responseText).detail); } catch { setErr(`Upload failed (${x.status})`); } } };
    x.onerror = () => { setPct(null); setErr("Network error during upload."); };
    x.send(fd);
  }
  const projName = (id: number) => projects.data?.find(p => p.id === id)?.name ?? id;
  return (
    <div className="space-y-6">
      <div><h1 className="h1">Dataset Management</h1><p className="muted">Upload CSV, Excel, JSON or JSONL tables, or a ZIP of images, audio or text files with one folder per class.</p></div>
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="Upload a dataset">
          {projects.data?.length === 0 ? <p className="muted">Create a project first on the <Link className="underline" to="/projects">Projects</Link> page.</p> :
          <form onSubmit={upload} className="space-y-3">
            <Field label="Project" htmlFor="up"><select id="up" className="input" required value={f.project} onChange={e => setF({ ...f, project: e.target.value })}>
              <option value="">Choose…</option>{projects.data?.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
            <Field label="Task" htmlFor="ut"><select id="ut" className="input" value={f.task} onChange={e => setF({ ...f, task: e.target.value })}>
              {Object.entries(TASKS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
            <Field label="Name" htmlFor="un"><input id="un" className="input" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} placeholder="Defaults to the file name" /></Field>
            {["tabular_classification", "tabular_regression", "text_classification"].includes(f.task) &&
              <Field label="Target column (what to predict)" htmlFor="ug"><input id="ug" className="input" value={f.target} onChange={e => setF({ ...f, target: e.target.value })} placeholder="You can also set it later" /></Field>}
            <Field label="File" htmlFor="uf"><input id="uf" className="input py-2" type="file" accept=".csv,.tsv,.xlsx,.xls,.json,.jsonl,.txt,.zip" onChange={e => setFile(e.target.files?.[0] ?? null)} /></Field>
            {pct != null && <div className="h-2 bg-gray-100 rounded"><div className="h-2 bg-brand rounded" style={{ width: `${pct}%` }} /></div>}
            <ErrorBox error={err} /><button className="btn-primary" disabled={pct != null}>{pct != null ? `Uploading ${pct}%` : "Upload"}</button>
          </form>}
        </Card>
        <Card title="Datasets" className="lg:col-span-2" right={<select className="input w-56" value={pid} onChange={e => setPid(e.target.value)} aria-label="Filter by project"><option value="">All my projects</option>{projects.data?.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>}>
          <ErrorBox error={list.error} />
          {list.data?.length ? <div className="overflow-x-auto"><table className="table"><thead><tr><th>Name</th><th>Task</th><th>Project</th><th>Latest version</th><th>Size</th><th>Created</th></tr></thead><tbody>
            {list.data.map(d => { const v = d.versions[d.versions.length - 1]; return (
              <tr key={d.id}><td><Link className="font-medium text-brand-dark underline" to={`/datasets/${d.id}`}>{d.name}</Link><div className="muted">{d.kind}</div></td>
                <td>{TASKS[d.task]}</td><td>{projName(d.project_id)}</td><td>v{v?.version} · {v?.n_rows.toLocaleString()} {d.kind === "tabular" ? "rows" : "files"}</td>
                <td>{v ? fmtBytes(v.size_bytes) : "–"}</td><td>{fmtDate(d.created_at)}</td></tr>); })}
          </tbody></table></div> : <Empty>No datasets yet. Sample datasets are in the repository's samples/datasets folder.</Empty>}
        </Card>
      </div>
    </div>
  );
}
