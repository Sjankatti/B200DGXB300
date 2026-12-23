import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { Card, ErrorBox, Stat, useAsync, usePoll } from "../components/ui";

export default function Dashboard() {
  const { data: d, error, reload } = useAsync(() => api("/api/dashboard"), []);
  usePoll(() => reload(), 15000, []);
  if (!d) return <ErrorBox error={error} />;
  const c = d.cards;
  const cards: [string, any, string?][] = [
    ["Total users", c.total_users], ["Total projects", c.total_projects], ["Total datasets", c.total_datasets],
    ["Trained models", c.trained_models], ["ONNX models", c.onnx_models, "Phase 2"], ["TensorRT models", c.tensorrt_models, "Phase 2"],
    ["Deployed on Triton", c.triton_deployments, "Phase 3"], ["Hosted LLMs", c.hosted_llms, "Phase 4"], ["Fine-tuning jobs", c.finetune_jobs, "Phase 5"],
    ["Available GPUs", `${c.available_gpus} / ${c.total_gpus}`, d.gpu_mode === "cpu" ? "No GPU visible: CPU mode" : "idle GPUs"],
    ["Active training jobs", c.active_training_jobs, `${c.queued_training_jobs} queued`], ["Inference requests", c.inference_requests, "Phase 3"],
  ];
  const short = (s: string) => s.slice(5);
  return (
    <div className="space-y-6">
      <div><h1 className="h1">Dashboard</h1><p className="muted">Platform activity across all projects you can see.</p></div>
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-3">
        {cards.map(([l, v, h], i) => <Stat key={l} label={l} value={v} hint={h} accent={i === 3 || i === 10} />)}
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="GPU utilisation">
          {d.gpus.length ? (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={d.gpus.map((g: any) => ({ gpu: `GPU ${g.index}`, util: g.utilization ?? 0, mem: g.memory_total_mb ? Math.round(100 * g.memory_used_mb / g.memory_total_mb) : 0 }))}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="gpu" /><YAxis unit="%" domain={[0, 100]} /><Tooltip /><Legend />
                <Bar dataKey="util" name="Compute %" fill="#76b900" /><Bar dataKey="mem" name="Memory %" fill="#94a3b8" />
              </BarChart>
            </ResponsiveContainer>) : <p className="muted">No NVIDIA GPU is visible to the platform. Training runs on CPU until the worker reports GPUs.</p>}
        </Card>
        <Card title="Training jobs, last 14 days">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={d.training_jobs}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="date" tickFormatter={short} /><YAxis allowDecimals={false} /><Tooltip /><Legend />
              <Bar dataKey="succeeded" stackId="a" fill="#76b900" /><Bar dataKey="failed" stackId="a" fill="#dc2626" /><Bar dataKey="other" name="queued/running/cancelled" stackId="a" fill="#cbd5e1" />
            </BarChart>
          </ResponsiveContainer>
        </Card>
        <Card title="Model performance (latest 10 versions)">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={d.model_performance}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="model" /><YAxis domain={[0, 1]} /><Tooltip />
              <Bar dataKey="score" name="accuracy or R²" fill="#5a8f00" /></BarChart>
          </ResponsiveContainer>
        </Card>
        <Card title="User activity (audit events per day)">
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={d.user_activity}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="date" tickFormatter={short} /><YAxis allowDecimals={false} /><Tooltip />
              <Line dataKey="events" stroke="#76b900" strokeWidth={2} dot={false} /></LineChart>
          </ResponsiveContainer>
        </Card>
        <Card title="GPU hours by department" className="lg:col-span-2">
          {d.gpu_hours_by_department.length ? (
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={d.gpu_hours_by_department} layout="vertical"><XAxis type="number" /><YAxis type="category" dataKey="department" width={140} /><Tooltip />
                <Bar dataKey="hours" fill="#76b900" /></BarChart>
            </ResponsiveContainer>) : <p className="muted">No GPU jobs have run yet.</p>}
        </Card>
      </div>
    </div>
  );
}
