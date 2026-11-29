import { useState } from "react";
import { Loader2 } from "lucide-react";
import api, { errMsg } from "../services/api";
import useFetch from "../hooks/useFetch";
import { Empty, ErrorBox, PageHeader, StatusChip, Spinner, fmtDate } from "../components/ui";
import { useToast } from "../components/Toast";

export default function Revision() {
  const cur = useFetch("/revision/current");
  const hist = useFetch("/revision/history");
  const toast = useToast();
  const [days, setDays] = useState(7);
  const [hours, setHours] = useState(2);
  const [start, setStart] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [view, setView] = useState(null);

  const generate = async (e) => {
    e.preventDefault(); setBusy(true); setError(null);
    try { await api.post("/revision/generate", { days_remaining: +days, hours_per_day: +hours, start_date: start || null }); toast("Revision plan created."); setView(null); cur.reload(true); hist.reload(true); }
    catch (err) { setError(errMsg(err)); } finally { setBusy(false); }
  };
  if (cur.loading) return <Spinner />;
  const plan = view || cur.data;
  return (
    <>
      <PageHeader title="Revision plan" subtitle="Time is allocated by priority: (1 − accuracy) × (1 + exam frequency × 0.2). It updates itself after every quiz." />
      <form onSubmit={generate} className="card p-5 grid sm:grid-cols-4 gap-3 items-end">
        <label className="text-sm">Days until exam<input className="input mt-1" type="number" min="1" max="365" value={days} onChange={(e) => setDays(e.target.value)} required /></label>
        <label className="text-sm">Study hours per day<input className="input mt-1" type="number" min="0.5" max="16" step="0.5" value={hours} onChange={(e) => setHours(e.target.value)} required /></label>
        <label className="text-sm">Start date (optional)<input className="input mt-1" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
        <button className="btn-primary" disabled={busy}>{busy && <Loader2 className="h-4 w-4 animate-spin" />}{cur.data ? "Create new plan" : "Create plan"}</button>
      </form>
      <div className="mt-3"><ErrorBox message={error} /></div>
      {!plan ? <div className="mt-4"><Empty title="No plan yet" body="Enter your exam timeline above. Take a diagnostic quiz first for a plan tuned to your gaps." /></div> : (
        <div className="mt-5">
          <div className="text-sm text-ink-soft mb-3">
            {view ? "Viewing an earlier plan. " : "Active plan. "}{plan.days_total} days × {plan.hours_per_day} h · created {fmtDate(plan.created_at)} · {plan.trigger === "quiz_update" ? "auto-updated after a quiz" : "created manually"} · built by {plan.generated_by === "gemini" ? "Gemini (validated)" : "priority algorithm"}
            {view && <button className="text-accent ml-2" onClick={() => setView(null)}>Back to active</button>}
          </div>
          {plan.summary && <p className="card p-3 text-sm mb-3">{plan.summary}</p>}
          {plan.assumptions?.length > 0 && <p className="text-xs text-ink-soft mb-3">Unassessed topics planned with a neutral assumption: {plan.assumptions.join(", ")}.</p>}
          <div className="grid md:grid-cols-2 gap-3">{plan.days.map((d) => (
            <div key={d.day} className="card p-4"><div className="font-medium">Day {d.day} <span className="text-ink-faint text-sm font-normal">· {d.date} · {d.total_minutes / 60} h</span></div>
              <ul className="mt-2 space-y-1 text-sm">{d.sessions.map((s, i) => <li key={i} className="flex justify-between gap-2"><span>{s.topic} <span className="text-ink-faint">· {s.activity}</span></span><span className="flex gap-2 items-center whitespace-nowrap"><StatusChip status={s.status} />{s.minutes} min</span></li>)}</ul></div>))}</div>
          <div className="card p-4 mt-4"><h2 className="font-medium mb-2 text-sm">Time per topic</h2>
            {plan.allocation.map((a) => <div key={a.topic_id} className="flex justify-between text-sm py-0.5"><span>{a.name}</span><span>{a.minutes} min · priority {a.priority}</span></div>)}</div>
        </div>
      )}
      {hist.data?.length > 1 && <div className="card p-4 mt-5"><h2 className="font-medium mb-2 text-sm">Plan history</h2>
        {hist.data.map((h) => <button key={h.id} onClick={() => setView(h)} className="w-full flex justify-between text-sm py-1 border-t border-slate-100 text-left hover:text-accent"><span>{fmtDate(h.created_at)} {h.is_active && "(active)"}</span><span>{h.days_total} d · {h.trigger === "quiz_update" ? "quiz update" : "manual"}</span></button>)}</div>}
    </>
  );
}
