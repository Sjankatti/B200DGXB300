import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, authedBlobUrl, Dataset, del, fmtBytes, fmtDate, patch, post, TASKS } from "../api";
import { Card, ErrorBox, Field, useAsync } from "../components/ui";

export default function DatasetDetail() {
  const { id } = useParams();
  const { data: d, error, reload } = useAsync(() => api<Dataset>(`/api/datasets/${id}`), [id]);
  const [ver, setVer] = useState<number | null>(null);
  useEffect(() => { if (d && ver == null) setVer(d.versions[d.versions.length - 1]?.version ?? null); }, [d]); // eslint-disable-line
  if (!d) return <ErrorBox error={error} />;
  const v = d.versions.find(x => x.version === ver) ?? d.versions[d.versions.length - 1];
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><Link to="/datasets" className="muted underline">Datasets</Link><h1 className="h1">{d.name}</h1>
          <p className="muted">{TASKS[d.task]} · {d.kind} · visible to {d.visibility === "public" ? "everyone" : "project members"}</p></div>
        <div className="flex gap-2">
          <Link className="btn-primary" to={`/training?dataset=${d.id}&version=${v.version}`}>Train a model</Link>
          <button className="btn" onClick={() => patch(`/api/datasets/${d.id}?visibility=${d.visibility === "public" ? "project" : "public"}`, {}).then(reload)}>Make {d.visibility === "public" ? "project-only" : "public"}</button>
        </div>
      </div>
      <Card title="Versions">
        <div className="flex flex-wrap gap-2">{d.versions.map(x => (
          <button key={x.version} onClick={() => setVer(x.version)} className={`btn ${x.version === v.version ? "border-brand bg-brand-soft" : ""}`}>
            v{x.version}<span className="text-xs text-gray-500">{x.n_rows.toLocaleString()} · {fmtBytes(x.size_bytes)}</span></button>))}</div>
        <p className="muted mt-2">{v.note} · {fmtDate(v.created_at)}{v.parent_version ? ` · from v${v.parent_version}` : ""}</p>
      </Card>
      <Stats d={d} v={v} />
      <div className="grid lg:grid-cols-2 gap-4">
        {d.kind === "tabular" && <Clean d={d} v={v} onDone={n => { reload(); setVer(n); }} />}
        <Split d={d} v={v} onDone={reload} />
      </div>
      <Preview d={d} version={v.version} />
      <Card title="Danger zone"><button className="btn-danger" onClick={async () => { if (window.prompt?.(`Type ${d.name} to delete this dataset and all its versions`) === d.name) { try { await del(`/api/datasets/${d.id}`); location.href = "/datasets"; } catch (e: any) { alert(e.message); } } }}>Delete dataset</button></Card>
    </div>
  );
}

function Stats({ d, v }: { d: Dataset; v: any }) {
  const s = v.stats;
  if (d.kind !== "tabular") return (
    <Card title="Statistics">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-3">
        <div><div className="muted">Files</div><b>{s.rows}</b></div><div><div className="muted">Classes</div><b>{s.n_classes ?? "–"}</b></div>
        <div><div className="muted">Duplicate files</div><b className={s.duplicate_files ? "text-amber-700" : ""}>{s.duplicate_files ?? s.duplicate_rows ?? 0}</b></div>
        <div><div className="muted">Unreadable files</div><b className={s.corrupt_files ? "text-red-700" : ""}>{s.corrupt_files ?? 0}</b></div></div>
      {s.classes && <div className="space-y-1">{Object.entries(s.classes as Record<string, number>).map(([c, n]) => (
        <div key={c} className="grid grid-cols-[10rem_1fr_4rem] gap-2 items-center text-sm"><span className="truncate">{c}</span>
          <span className="h-3 bg-gray-100 rounded"><span className="block h-3 bg-brand rounded" style={{ width: `${100 * n / Math.max(...Object.values(s.classes as Record<string, number>))}%` }} /></span><span className="text-right tabular-nums">{n}</span></div>))}</div>}
    </Card>);
  return (
    <Card title="Statistics">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <div><div className="muted">Rows</div><b>{s.rows.toLocaleString()}</b></div><div><div className="muted">Columns</div><b>{s.columns}</b></div>
        <div><div className="muted">Missing values</div><b className={s.missing_total ? "text-amber-700" : ""}>{s.missing_total}</b></div>
        <div><div className="muted">Duplicate rows</div><b className={s.duplicate_rows ? "text-amber-700" : ""}>{s.duplicate_rows}</b></div></div>
      <div className="overflow-x-auto"><table className="table"><thead><tr><th>Column</th><th>Type</th><th>Missing</th><th>Unique</th><th>Mean</th><th>Min</th><th>Max</th><th>Top values</th></tr></thead><tbody>
        {s.column_stats.map((c: any) => <tr key={c.name}><td className="font-medium">{c.name}{c.name === v.target_column && <span className="pill bg-brand-soft text-brand-dark ml-2">target</span>}</td>
          <td className="font-mono text-xs">{c.dtype}</td><td className={c.missing ? "text-amber-700 font-medium" : ""}>{c.missing}</td><td>{c.unique}</td>
          <td>{c.mean?.toFixed?.(2) ?? ""}</td><td>{c.min ?? ""}</td><td>{c.max ?? ""}</td><td className="text-xs">{c.top ? Object.entries(c.top).map(([k, n]) => `${k} (${n})`).join(", ") : ""}</td></tr>)}
      </tbody></table></div>
    </Card>);
}

function Clean({ d, v, onDone }: { d: Dataset; v: any; onDone: (n: number) => void }) {
  const [f, setF] = useState({ drop_duplicates: true, drop_missing_rows: false, fill_missing: "median", drop_columns: [] as string[] });
  const [err, setErr] = useState<string | null>(null);
  const cols: string[] = v.stats.column_stats.map((c: any) => c.name);
  return (
    <Card title="Clean (creates a new version)">
      <div className="space-y-2 text-sm">
        <label className="flex gap-2"><input type="checkbox" checked={f.drop_duplicates} onChange={e => setF({ ...f, drop_duplicates: e.target.checked })} /> Remove duplicate rows</label>
        <label className="flex gap-2"><input type="checkbox" checked={f.drop_missing_rows} onChange={e => setF({ ...f, drop_missing_rows: e.target.checked })} /> Remove rows with missing values</label>
        <Field label="Fill missing values with" htmlFor="fm"><select id="fm" className="input" value={f.fill_missing} onChange={e => setF({ ...f, fill_missing: e.target.value })}>
          <option value="">Do not fill</option><option value="mean">Mean</option><option value="median">Median</option><option value="mode">Most frequent</option><option value="zero">Zero</option></select></Field>
        <Field label="Drop columns" htmlFor="dc"><select id="dc" multiple className="input h-28" value={f.drop_columns} onChange={e => setF({ ...f, drop_columns: [...e.target.selectedOptions].map(o => o.value) })}>
          {cols.map(c => <option key={c}>{c}</option>)}</select></Field>
        <ErrorBox error={err} />
        <button className="btn-primary" onClick={async () => { try { const r = await post(`/api/datasets/${d.id}/versions/${v.version}/clean`, { ...f, fill_missing: f.fill_missing || null }); onDone(r.version); } catch (x: any) { setErr(x.message); } }}>Create cleaned version</button>
      </div>
    </Card>);
}

function Split({ d, v, onDone }: { d: Dataset; v: any; onDone: () => void }) {
  const [f, setF] = useState({ train: 0.7, val: 0.15, test: 0.15, stratify: true, seed: 42, target_column: v.target_column || "" });
  const [err, setErr] = useState<string | null>(null);
  const sp = v.split || {};
  const cols: string[] = v.stats.column_stats?.map((c: any) => c.name) ?? [];
  return (
    <Card title="Train / validation / test split">
      {sp.train && <p className="text-sm mb-3">Current split: <b>{sp.train.length}</b> train · <b>{sp.val.length}</b> validation · <b>{sp.test.length}</b> test{sp.stratified ? " · stratified" : ""}</p>}
      <div className="grid grid-cols-3 gap-2">{(["train", "val", "test"] as const).map(k => (
        <Field key={k} label={k === "val" ? "Validation" : k[0].toUpperCase() + k.slice(1)} htmlFor={`s${k}`}><input id={`s${k}`} className="input" type="number" step="0.05" min="0" max="1" value={f[k]} onChange={e => setF({ ...f, [k]: +e.target.value })} /></Field>))}</div>
      {d.kind === "tabular" && <Field label="Target column (for stratification and training)" htmlFor="st"><select id="st" className="input" value={f.target_column} onChange={e => setF({ ...f, target_column: e.target.value })}><option value="">None</option>{cols.map(c => <option key={c}>{c}</option>)}</select></Field>}
      <label className="flex gap-2 text-sm my-2"><input type="checkbox" checked={f.stratify} onChange={e => setF({ ...f, stratify: e.target.checked })} /> Keep class proportions in every part (stratified)</label>
      <ErrorBox error={err} />
      <button className="btn-primary" onClick={async () => { try { await post(`/api/datasets/${d.id}/versions/${v.version}/split`, { ...f, target_column: f.target_column || null }); setErr(null); onDone(); } catch (x: any) { setErr(x.message); } }}>Save split</button>
    </Card>);
}

function Preview({ d, version }: { d: Dataset; version: number }) {
  const { data, error } = useAsync(() => api(`/api/datasets/${d.id}/versions/${version}/preview?rows=50`), [d.id, version]);
  return (
    <Card title="Preview">
      <ErrorBox error={error} />
      {data?.columns && <div className="overflow-x-auto max-h-[420px]"><table className="table"><thead><tr>{data.columns.map((c: string) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{data.rows.map((r: any[], i: number) => <tr key={i}>{r.map((x, j) => <td key={j} className={x == null ? "bg-amber-50" : ""}>{x == null ? "—" : String(x)}</td>)}</tr>)}</tbody></table></div>}
      {data?.samples && Object.entries(data.samples as Record<string, string[]>).map(([c, files]) => (
        <div key={c} className="mb-3"><div className="text-sm font-medium mb-1">{c}</div><div className="flex flex-wrap gap-2">{files.map(f => <Thumb key={f} url={`/api/datasets/${d.id}/versions/${version}/file?path=${encodeURIComponent(f)}`} kind={d.kind} name={f} />)}</div></div>))}
      {data?.lines && <pre className="text-xs bg-gray-50 p-3 rounded overflow-x-auto">{data.lines.join("\n")}</pre>}
    </Card>);
}

function Thumb({ url, kind, name }: { url: string; kind: string; name: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => { let u = ""; authedBlobUrl(url).then(x => { u = x; setSrc(x); }).catch(() => {}); return () => { if (u) URL.revokeObjectURL(u); }; }, [url]);
  if (kind === "audio") return src ? <audio controls src={src} className="h-10" /> : null;
  if (kind !== "images") return <span className="pill bg-gray-100">{name.split("/").pop()}</span>;
  return src ? <img src={src} alt={name} className="w-20 h-20 object-cover rounded border" /> : <div className="w-20 h-20 bg-gray-100 rounded" />;
}
