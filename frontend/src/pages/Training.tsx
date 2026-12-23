import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, Dataset, fmtDate, Job, post, Project, TASKS } from "../api";
import { Card, Empty, ErrorBox, Field, StatusPill, useAsync, usePoll } from "../components/ui";

const DEFAULTS = { epochs: 10, batch_size: 32, learning_rate: 0.001, optimizer: "adam", loss: "auto", image_size: 128, pretrained: true, early_stopping_patience: 5, checkpoint_every: 1 };

export default function Training() {
  const [q] = useSearchParams();
  const nav = useNavigate();
  const datasets = useAsync(() => api<Dataset[]>("/api/datasets"), []);
  const projects = useAsync(() => api<Project[]>("/api/projects"), []);
  const gpu = useAsync(() => api("/api/gpu/status"), []);
  const [jobs, setJobs] = useState<Job[]>([]);
  usePoll(() => { api<Job[]>("/api/training").then(setJobs).catch(() => {}); }, 4000, []);
  const [dsId, setDsId] = useState(q.get("dataset") || "");
  const [verNo, setVerNo] = useState(q.get("version") || "");
  const ds = datasets.data?.find(d => String(d.id) === dsId);
  const ver = ds?.versions.find(v => String(v.version) === verNo) ?? ds?.versions[ds.versions.length - 1];
  const arch = useAsync(() => ds ? api(`/api/training/architectures?task=${ds.task}`) : Promise.resolve(null), [ds?.task]);
  const [f, setF] = useState<any>({ ...DEFAULTS, name: "", architecture: "", target_column: "", gpu: "cpu" });
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { if (arch.data?.options?.length) setF((x: any) => ({ ...x, architecture: arch.data.options[0].id })); }, [arch.data]);
  useEffect(() => { if (ver) setF((x: any) => ({ ...x, target_column: ver.target_column || "" })); }, [ver?.id]); // eslint-disable-line
  useEffect(() => { if (gpu.data?.gpus?.length) setF((x: any) => ({ ...x, gpu: String(gpu.data.gpus[0].index) })); }, [gpu.data]);
  const cols: string[] = useMemo(() => ver?.stats?.column_stats?.map((c: any) => c.name) ?? [], [ver]);
  const needsTarget = ds && ["tabular_classification", "tabular_regression", "text_classification"].includes(ds.task);
  const isTorch = arch.data?.options?.find((o: any) => o.id === f.architecture)?.framework === "torch";
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.type === "number" ? +e.target.value : e.target.value });
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(null);
    if (!ds || !ver) return setErr("Choose a dataset.");
    const { gpu: g, ...rest } = f;
    try {
      const j = await post<Job>("/api/training/start", { ...rest, project_id: ds.project_id, dataset_version_id: ver.id, name: f.name || `${ds.name}-${f.architecture}`,
        target_column: f.target_column || null, gpu_index: g === "cpu" ? null : +g });
      nav(`/training/${j.id}`);
    } catch (x: any) { setErr(x.message); }
  }
  const pname = (id: number) => projects.data?.find(p => p.id === id)?.name ?? id;
  return (
    <div className="space-y-6">
      <div><h1 className="h1">Model Training Studio</h1><p className="muted">Pick a dataset and an architecture, set the hyperparameters and train on an NVIDIA GPU or the CPU.</p></div>
      <div className="grid xl:grid-cols-5 gap-4">
        <Card title="New training job" className="xl:col-span-2">
          <form onSubmit={submit} className="space-y-3">
            <div className="grid grid-cols-3 gap-2">
              <div className="col-span-2"><Field label="Dataset" htmlFor="td"><select id="td" className="input" value={dsId} onChange={e => { setDsId(e.target.value); setVerNo(""); }} required>
                <option value="">Choose…</option>{datasets.data?.map(d => <option key={d.id} value={d.id}>{d.name} · {TASKS[d.task]} ({pname(d.project_id)})</option>)}</select></Field></div>
              <Field label="Version" htmlFor="tv"><select id="tv" className="input" value={ver?.version ?? ""} onChange={e => setVerNo(e.target.value)}>
                {ds?.versions.map(v => <option key={v.version} value={v.version}>v{v.version}</option>)}</select></Field></div>
            {ds && <p className="text-xs text-gray-500">Task: {TASKS[ds.task]} · {ver?.split?.train ? `saved split ${ver.split.train.length}/${ver.split.val.length}/${ver.split.test.length}` : "no saved split: 70/15/15 is used"}</p>}
            {arch.data?.later && <ErrorBox error={`Training for this task arrives in ${arch.data.later}.`} />}
            <Field label="Architecture" htmlFor="ta"><select id="ta" className="input" value={f.architecture} onChange={set("architecture")}>
              {arch.data?.options?.map((o: any) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></Field>
            {needsTarget && <Field label={ds.task === "text_classification" ? "Label column" : "Target column"} htmlFor="tt"><select id="tt" className="input" value={f.target_column} onChange={set("target_column")} required>
              <option value="">Choose…</option>{cols.map(c => <option key={c}>{c}</option>)}</select></Field>}
            <Field label="Run name" htmlFor="tn"><input id="tn" className="input" value={f.name} onChange={set("name")} placeholder="Also the model's name in the registry" /></Field>
            <Field label="Compute" htmlFor="tg"><select id="tg" className="input" value={f.gpu} onChange={set("gpu")}>
              {gpu.data?.gpus?.map((g: any) => <option key={g.index} value={g.index}>GPU {g.index} · {g.name} · {g.utilization ?? 0}% busy</option>)}
              <option value="cpu">CPU{gpu.data?.gpus?.length ? "" : " (no GPU visible: simulated hardware mode)"}</option></select></Field>
            {isTorch && <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
              <Field label="Epochs" htmlFor="h1"><input id="h1" className="input" type="number" min={1} value={f.epochs} onChange={set("epochs")} /></Field>
              <Field label="Batch size" htmlFor="h2"><input id="h2" className="input" type="number" min={1} value={f.batch_size} onChange={set("batch_size")} /></Field>
              <Field label="Learning rate" htmlFor="h3"><input id="h3" className="input" type="number" step="any" min={0} value={f.learning_rate} onChange={set("learning_rate")} /></Field>
              <Field label="Optimizer" htmlFor="h4"><select id="h4" className="input" value={f.optimizer} onChange={set("optimizer")}>{["adam", "adamw", "sgd", "rmsprop"].map(o => <option key={o}>{o}</option>)}</select></Field>
              <Field label="Loss" htmlFor="h5"><select id="h5" className="input" value={f.loss} onChange={set("loss")}>{["auto", "cross_entropy", "mse", "mae", "huber"].map(o => <option key={o}>{o}</option>)}</select></Field>
              {ds?.task === "image_classification" && <Field label="Image size" htmlFor="h6"><input id="h6" className="input" type="number" min={16} max={512} value={f.image_size} onChange={set("image_size")} /></Field>}
              <Field label="Early stopping (epochs, 0 = off)" htmlFor="h7"><input id="h7" className="input" type="number" min={0} value={f.early_stopping_patience} onChange={set("early_stopping_patience")} /></Field>
              <Field label="Checkpoint every N epochs" htmlFor="h8"><input id="h8" className="input" type="number" min={1} value={f.checkpoint_every} onChange={set("checkpoint_every")} /></Field>
              {ds?.task === "image_classification" && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.pretrained} onChange={set("pretrained")} /> Start from ImageNet weights</label>}
            </div>}
            {!isTorch && f.architecture && <p className="muted">This is a scikit-learn model: it trains on the CPU in one pass, so epochs and learning rate do not apply.</p>}
            <ErrorBox error={err} /><button className="btn-primary w-full" disabled={!!arch.data?.later}>Start training</button>
          </form>
        </Card>
        <Card title="Training jobs" className="xl:col-span-3">
          {jobs.length ? <div className="overflow-x-auto"><table className="table"><thead><tr><th>Job</th><th>Architecture</th><th>Status</th><th>Progress</th><th>Result</th><th>Device</th><th>Created</th></tr></thead><tbody>
            {jobs.map(j => <tr key={j.id}><td><Link className="font-medium underline text-brand-dark" to={`/training/${j.id}`}>#{j.id} {j.name}</Link></td><td>{j.architecture}</td><td><StatusPill s={j.status} /></td>
              <td className="w-28"><div className="h-2 bg-gray-100 rounded"><div className="h-2 bg-brand rounded" style={{ width: `${j.progress * 100}%` }} /></div></td>
              <td>{j.final_metrics?.accuracy != null ? `acc ${(j.final_metrics.accuracy * 100).toFixed(1)}%` : j.final_metrics?.r2 != null ? `R² ${j.final_metrics.r2.toFixed(3)}` : ""}</td>
              <td className="text-xs">{j.device || (j.gpu_index != null ? `GPU ${j.gpu_index}` : "CPU")}</td><td className="text-xs">{fmtDate(j.created_at)}</td></tr>)}
          </tbody></table></div> : <Empty>No training jobs yet.</Empty>}
        </Card>
      </div>
    </div>
  );
}
