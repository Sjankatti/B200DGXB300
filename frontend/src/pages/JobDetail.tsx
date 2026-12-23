import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmtDate, Job, pct, post } from "../api";
import { Card, ErrorBox, Stat, StatusPill, usePoll } from "../components/ui";

export default function JobDetail() {
  const { id } = useParams();
  const [j, setJ] = useState<Job | null>(null);
  const [log, setLog] = useState("");
  const [err, setErr] = useState<string | null>(null);
  usePoll(() => {
    if (j && !["queued", "running"].includes(j.status)) return;
    api<Job>(`/api/training/${id}`).then(setJ).catch(e => setErr(e.message));
    api<string>(`/api/training/${id}/log`).then(setLog).catch(() => {});
  }, 3000, [id, j?.status]);
  if (!j) return <ErrorBox error={err} />;
  const m = j.final_metrics || {};
  const ms = j.metrics || [];
  const time = ms.reduce((a, x) => a + x.seconds, 0);
  const cm: number[][] | undefined = m.confusion_matrix;
  const mx = cm ? Math.max(1, ...cm.flat()) : 1;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><Link to="/training" className="muted underline">Training</Link><h1 className="h1">#{j.id} {j.name} <StatusPill s={j.status} /></h1>
          <p className="muted">{j.architecture} · {j.device || "waiting for a slot"} · started {fmtDate(j.started_at)} · finished {fmtDate(j.finished_at)}</p></div>
        {["queued", "running"].includes(j.status) && <button className="btn-danger" onClick={() => post(`/api/training/${j.id}/cancel`).then(setJ)}>Cancel</button>}
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3">
        {m.r2 != null ? <><Stat label="R²" value={m.r2.toFixed(3)} accent /><Stat label="MAE" value={m.mae.toFixed(3)} /><Stat label="RMSE" value={m.rmse.toFixed(3)} /></> :
          <><Stat label="Accuracy" value={pct(m.accuracy)} accent /><Stat label="Precision (macro)" value={pct(m.precision)} /><Stat label="Recall (macro)" value={pct(m.recall)} /><Stat label="F1 (macro)" value={pct(m.f1)} /></>}
        <Stat label="Epochs run" value={ms.length} /><Stat label="Training time" value={`${time.toFixed(1)} s`} />
        <Stat label="Peak GPU memory" value={ms.some(x => x.gpu_mem_mb) ? `${Math.max(...ms.map(x => x.gpu_mem_mb || 0)).toFixed(0)} MB` : "–"} />
      </div>
      <p className="muted">Final metrics are measured on the test split (or validation split if there is no test split).</p>
      {ms.length > 1 && <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Loss"><ResponsiveContainer width="100%" height={240}><LineChart data={ms}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="epoch" /><YAxis /><Tooltip /><Legend />
          <Line dataKey="train_loss" name="training" stroke="#76b900" strokeWidth={2} dot={false} /><Line dataKey="val_loss" name="validation" stroke="#64748b" strokeWidth={2} dot={false} /></LineChart></ResponsiveContainer></Card>
        <Card title="Validation metrics"><ResponsiveContainer width="100%" height={240}><LineChart data={ms}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="epoch" /><YAxis domain={[0, 1]} /><Tooltip /><Legend />
          <Line dataKey="accuracy" stroke="#76b900" strokeWidth={2} dot={false} /><Line dataKey="f1" stroke="#0f766e" dot={false} /><Line dataKey="precision" stroke="#94a3b8" dot={false} /><Line dataKey="recall" stroke="#cbd5e1" dot={false} /></LineChart></ResponsiveContainer></Card>
        {ms.some(x => x.gpu_util != null) && <Card title="GPU utilisation and memory"><ResponsiveContainer width="100%" height={220}><LineChart data={ms}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="epoch" /><YAxis yAxisId="u" unit="%" /><YAxis yAxisId="m" orientation="right" unit=" MB" /><Tooltip /><Legend />
          <Line yAxisId="u" dataKey="gpu_util" name="GPU %" stroke="#76b900" dot={false} /><Line yAxisId="m" dataKey="gpu_mem_mb" name="memory MB" stroke="#64748b" dot={false} /></LineChart></ResponsiveContainer></Card>}
      </div>}
      {cm && <Card title="Confusion matrix (rows: true class, columns: predicted)">
        <div className="overflow-x-auto"><table className="text-xs"><thead><tr><th></th>{m.classes.map((c: string) => <th key={c} className="px-2 py-1 font-medium">{c}</th>)}</tr></thead><tbody>
          {cm.map((row, i) => <tr key={i}><th className="px-2 py-1 text-right font-medium">{m.classes[i]}</th>{row.map((n, k) => (
            <td key={k} className="w-14 h-10 text-center tabular-nums border border-white" style={{ background: `rgba(118,185,0,${n / mx})`, color: n / mx > 0.5 ? "white" : "#14161a" }}>{n}</td>))}</tr>)}</tbody></table></div></Card>}
      <Card title="Hyperparameters"><pre className="text-xs font-mono bg-gray-50 p-3 rounded overflow-x-auto">{JSON.stringify(j.hyperparams, null, 2)}</pre></Card>
      {(j.message || log) && <Card title="Messages and log"><pre className="text-xs font-mono bg-panel text-gray-200 p-3 rounded overflow-auto max-h-80 whitespace-pre-wrap">{[j.message, log].filter(Boolean).join("\n\n")}</pre></Card>}
    </div>
  );
}
