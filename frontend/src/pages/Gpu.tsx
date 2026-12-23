import { api } from "../api";
import { Card, Empty, useAsync, usePoll } from "../components/ui";

export default function Gpu() {
  const { data, reload } = useAsync(() => api("/api/gpu/status"), []);
  usePoll(() => reload(), 5000, []);
  const sw = data?.software || {};
  return (
    <div className="space-y-6">
      <div><h1 className="h1">GPU Monitoring</h1><p className="muted">Live from NVML on the training worker, refreshed every 5 seconds. Source: {data?.source ?? "…"}{data?.report_age_s != null ? `, report ${data.report_age_s} s old` : ""}.</p></div>
      {data?.gpus?.length ? <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">{data.gpus.map((g: any) => {
        const mem = g.memory_total_mb ? g.memory_used_mb / g.memory_total_mb : 0;
        return <Card key={g.index} title={`GPU ${g.index}`}><div className="text-sm font-medium">{g.name}</div>
          <div className="mt-3 space-y-2 text-sm">
            <Bar label="Compute" v={(g.utilization ?? 0) / 100} text={`${g.utilization ?? 0}%`} />
            <Bar label="Memory" v={mem} text={`${Math.round(g.memory_used_mb / 1024)} / ${Math.round(g.memory_total_mb / 1024)} GB`} />
            <div className="flex justify-between"><span className="muted">Temperature</span><span>{g.temperature_c ?? "–"} °C</span></div>
            <div className="flex justify-between"><span className="muted">Power</span><span>{g.power_w ?? "–"} W</span></div>
            <div className="flex justify-between"><span className="muted">Driver</span><span>{g.driver}</span></div></div></Card>; })}</div>
        : <Card><Empty>No NVIDIA GPU is visible. Start the worker on the DGX with the NVIDIA Container Toolkit; until then training runs on CPU (simulated hardware mode).</Empty></Card>}
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Running jobs">{data?.jobs?.length ? <table className="table"><thead><tr><th>Job</th><th>User</th><th>GPU</th><th>Progress</th></tr></thead><tbody>
          {data.jobs.map((j: any) => <tr key={j.job_id}><td>#{j.job_id} {j.name}</td><td>{j.user}</td><td>{j.gpu ?? "CPU"}</td><td>{Math.round(j.progress * 100)}%</td></tr>)}</tbody></table> : <Empty>No jobs running.</Empty>}</Card>
        <Card title="Software on the worker"><table className="table"><tbody>{Object.entries(sw).map(([k, v]) => <tr key={k}><td className="font-mono text-xs">{k}</td><td>{v === null ? <span className="muted">not installed</span> : String(v)}</td></tr>)}</tbody></table>
          {!Object.keys(sw).length && <p className="muted">The worker has not reported yet.</p>}</Card>
      </div>
    </div>
  );
}

function Bar({ label, v, text }: { label: string; v: number; text: string }) {
  return <div><div className="flex justify-between"><span className="muted">{label}</span><span>{text}</span></div>
    <div className="h-2 bg-gray-100 rounded mt-1"><div className={`h-2 rounded ${v > 0.9 ? "bg-red-500" : "bg-brand"}`} style={{ width: `${Math.min(100, v * 100)}%` }} /></div></div>;
}
