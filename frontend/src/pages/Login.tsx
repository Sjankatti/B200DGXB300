import { FormEvent, useState } from "react";
import { post, token, User } from "../api";
import { useAuth } from "../main";
import { ErrorBox, Field } from "../components/ui";

export default function Login() {
  const { setUser } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [f, setF] = useState({ email: "", password: "", full_name: "", department: "" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null);
    try {
      const r = await post<{ access_token: string; user: User }>(mode === "login" ? "/api/auth/login" : "/api/auth/register",
        mode === "login" ? { email: f.email, password: f.password } : f);
      token.set(r.access_token); setUser(r.user);
    } catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  }
  return (
    <div className="min-h-screen grid md:grid-cols-2">
      <div className="bg-panel text-white p-10 flex flex-col justify-between">
        <div className="text-xl font-semibold">AI <span className="text-brand">Factory</span></div>
        <div>
          <h1 className="text-4xl font-semibold leading-tight">Train, optimise and serve AI models on NVIDIA GPUs.</h1>
          <p className="mt-4 text-gray-300 max-w-md">Upload a dataset, train a model on a GPU, export it to ONNX, optimise it with TensorRT and serve it with Triton, all from the browser.</p>
          <ol className="mt-8 grid grid-cols-2 gap-3 text-sm text-gray-300 max-w-md">
            {["Datasets", "Training", "ONNX", "TensorRT", "Triton", "LLM fine-tuning"].map((s, i) => (
              <li key={s} className="flex items-center gap-2"><span className="w-6 h-6 rounded-full bg-brand/20 text-brand grid place-items-center text-xs">{i + 1}</span>{s}</li>))}
          </ol>
        </div>
        <div className="text-xs text-gray-500">Department of Computer Science and Technology · Dayananda Sagar University, AI First University</div>
      </div>
      <div className="flex items-center justify-center p-8">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4">
          <h2 className="h1">{mode === "login" ? "Sign in" : "Create an account"}</h2>
          {mode === "register" && <>
            <Field label="Full name" htmlFor="n"><input id="n" className="input" required value={f.full_name} onChange={set("full_name")} /></Field>
            <Field label="Department" htmlFor="d"><input id="d" className="input" value={f.department} onChange={set("department")} /></Field>
          </>}
          <Field label="Email" htmlFor="e"><input id="e" className="input" type="email" required value={f.email} onChange={set("email")} autoComplete="email" /></Field>
          <Field label="Password" htmlFor="p"><input id="p" className="input" type="password" required minLength={mode === "register" ? 8 : 1} value={f.password} onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} /></Field>
          <ErrorBox error={err} />
          <button className="btn-primary w-full" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</button>
          <button type="button" className="text-sm text-brand-dark underline" onClick={() => { setMode(mode === "login" ? "register" : "login"); setErr(null); }}>
            {mode === "login" ? "New here? Create a student account" : "Have an account? Sign in"}</button>
        </form>
      </div>
    </div>
  );
}
