import { FormEvent, useState } from "react";
import { api, del, fmtDate, post, Project } from "../api";
import { Card, Empty, ErrorBox, Field, useAsync } from "../components/ui";
import { useAuth } from "../main";

export default function Projects() {
  const { user } = useAuth();
  const { data, error, reload } = useAsync(() => api<Project[]>("/api/projects"), []);
  const [name, setName] = useState(""); const [desc, setDesc] = useState(""); const [err, setErr] = useState<string | null>(null);
  const [sel, setSel] = useState<Project | null>(null);
  async function create(e: FormEvent) { e.preventDefault(); try { await post("/api/projects", { name, description: desc }); setName(""); setDesc(""); reload(); } catch (x: any) { setErr(x.message); } }
  return (
    <div className="space-y-6">
      <div><h1 className="h1">Projects</h1><p className="muted">Datasets, training jobs and models belong to a project. Share a project to work with others.</p></div>
      <div className="grid lg:grid-cols-3 gap-4">
        <Card title="New project">
          <form onSubmit={create} className="space-y-3">
            <Field label="Name" htmlFor="pn"><input id="pn" className="input" required value={name} onChange={e => setName(e.target.value)} /></Field>
            <Field label="Description" htmlFor="pd"><input id="pd" className="input" value={desc} onChange={e => setDesc(e.target.value)} /></Field>
            <ErrorBox error={err} /><button className="btn-primary">Create project</button>
          </form>
        </Card>
        <Card title="Your projects" className="lg:col-span-2">
          <ErrorBox error={error} />
          {data?.length ? <table className="table"><thead><tr><th>Name</th><th>Created</th><th></th></tr></thead><tbody>
            {data.map(p => <tr key={p.id}><td><b>{p.name}</b><div className="muted">{p.description}</div></td><td>{fmtDate(p.created_at)}</td>
              <td className="text-right space-x-2"><button className="btn" onClick={() => setSel(p)}>Members</button>
                {p.owner_id === user?.id && <button className="btn-danger" onClick={async () => { if (confirmDelete(p.name)) { await del(`/api/projects/${p.id}`).catch(e => setErr(e.message)); reload(); } }}>Delete</button>}</td></tr>)}
          </tbody></table> : <Empty>No projects yet. Create one to upload datasets.</Empty>}
        </Card>
      </div>
      {sel && <Members p={sel} onClose={() => setSel(null)} />}
    </div>
  );
}

function confirmDelete(name: string) { return window.prompt?.(`Type the project name to delete it: ${name}`) === name; }

function Members({ p, onClose }: { p: Project; onClose: () => void }) {
  const { data, reload } = useAsync(() => api<any[]>(`/api/projects/${p.id}/members`), [p.id]);
  const [email, setEmail] = useState(""); const [access, setAccess] = useState("editor"); const [err, setErr] = useState<string | null>(null);
  return (
    <Card title={`Members of ${p.name}`} right={<button className="btn" onClick={onClose}>Close</button>}>
      <table className="table mb-4"><thead><tr><th>Name</th><th>Email</th><th>Access</th></tr></thead><tbody>
        {data?.map(m => <tr key={m.user_id}><td>{m.name}</td><td>{m.email}</td><td>{m.access}</td></tr>)}</tbody></table>
      <form className="flex flex-wrap gap-2 items-end" onSubmit={async e => { e.preventDefault(); try { await post(`/api/projects/${p.id}/members`, { email, access }); setEmail(""); reload(); setErr(null); } catch (x: any) { setErr(x.message); } }}>
        <Field label="Add by email" htmlFor="me"><input id="me" className="input w-64" value={email} onChange={e => setEmail(e.target.value)} required /></Field>
        <Field label="Access" htmlFor="ma"><select id="ma" className="input" value={access} onChange={e => setAccess(e.target.value)}><option value="editor">Editor</option><option value="viewer">Viewer</option></select></Field>
        <button className="btn-primary">Add</button>
      </form><ErrorBox error={err} />
    </Card>
  );
}
