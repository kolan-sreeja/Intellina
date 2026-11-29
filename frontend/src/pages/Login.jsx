import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { errMsg } from "../services/api";
import { ErrorBox } from "../components/ui";

export default function Login() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(null);
    try { await login(email, password); nav("/"); } catch (err) { setError(errMsg(err)); } finally { setBusy(false); }
  };
  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-center bg-ink text-white p-16">
        <h1 className="font-display text-5xl font-semibold">Intellina</h1>
        <p className="mt-4 text-lg text-slate-300 max-w-md">Upload your syllabus and notes. Intellina finds exactly what you don’t know yet and builds a revision plan around it.</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="card p-8 w-full max-w-sm space-y-4">
          <h2 className="font-display text-2xl font-semibold">Log in</h2>
          <ErrorBox message={error} />
          <label className="block text-sm">Email<input className="input mt-1" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" /></label>
          <label className="block text-sm">Password<input className="input mt-1" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></label>
          <button className="btn-primary w-full" disabled={busy}>{busy && <Loader2 className="h-4 w-4 animate-spin" />}Log in</button>
          <button type="button" className="text-sm text-accent" onClick={() => { setEmail("student@demo.com"); setPassword("demo123"); }}>Fill demo credentials</button>
        </form>
      </div>
    </div>
  );
}
