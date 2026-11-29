import { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, XCircle, Loader2 } from "lucide-react";
import api, { errMsg } from "../services/api";
import useFetch from "../hooks/useFetch";
import { Citation, Empty, ErrorBox, PageHeader, Spinner } from "../components/ui";
import { useToast } from "../components/Toast";

const flatten = (nodes, unit = "") => nodes.flatMap((n) => n.kind === "unit" ? flatten(n.children, n.name) : n.kind === "topic" ? [{ id: n.id, name: n.name, unit }] : []);

export default function Quiz() {
  const topics = useFetch("/topics");
  const history = useFetch("/quiz/history");
  const toast = useToast();
  const [picked, setPicked] = useState([]);
  const [per, setPer] = useState(2);
  const [quiz, setQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const list = flatten(topics.data || []);
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const generate = async (full) => {
    setBusy(true); setError(null); setResult(null); setAnswers({});
    try { setQuiz((await api.post("/quiz/generate", { topic_ids: full ? null : picked, questions_per_topic: per })).data); }
    catch (e) { setError(errMsg(e)); } finally { setBusy(false); }
  };
  const submit = async () => {
    if (busy) return;
    setBusy(true); setError(null);
    try {
      const r = (await api.post("/quiz/submit", { attempt_id: quiz.attempt_id, answers: quiz.questions.map((q) => ({ question_id: q.id, answer: answers[q.id] || "" })) })).data;
      setResult(r); setQuiz(null); history.reload(true);
      toast(r.plan_message || "Quiz submitted.", r.plan_message?.startsWith("Quiz saved") ? "error" : "success");
    } catch (e) { setError(errMsg(e)); } finally { setBusy(false); }
  };

  if (topics.loading) return <Spinner />;
  if (result) return (
    <>
      <PageHeader title="Quiz results" subtitle={`You scored ${result.score} of ${result.total} (${result.percent}%).`}>
        <button className="btn-ghost" onClick={() => setResult(null)}>Back to topics</button>
        <Link className="btn-primary" to="/report">View gap report</Link>
      </PageHeader>
      {result.plan_updated && <p className="card p-3 text-sm mb-4 border-accent/40">{result.plan_message} <Link className="text-accent" to="/revision">See plan</Link></p>}
      <div className="card p-5 mb-4"><h2 className="font-medium mb-2">By topic</h2>
        {result.topic_performance.map((t) => <div key={t.topic_id} className="flex justify-between text-sm py-1"><span>{t.name}</span><span>{t.correct}/{t.total} ({t.percent}%)</span></div>)}</div>
      <div className="space-y-3">{result.review.map((r, i) => (
        <div key={r.question_id} className="card p-5">
          <div className="flex gap-2 items-start">{r.is_correct ? <CheckCircle2 className="h-5 w-5 text-strong shrink-0" /> : <XCircle className="h-5 w-5 text-weak shrink-0" />}
            <div><div className="text-xs text-ink-faint">{r.topic_name}</div><div className="font-medium">{i + 1}. {r.question}</div></div></div>
          <div className="mt-3 text-sm space-y-1">
            <div>Your answer: <span className={r.is_correct ? "text-strong" : "text-weak"}>{r.your_answer || "No answer"}</span></div>
            {!r.is_correct && <div>Correct answer: <span className="font-medium">{r.correct_answer}</span></div>}
            <div className="text-ink-soft">{r.feedback || r.explanation}</div>
            <div>{r.citation.map((c) => <Citation key={c.source_id} c={c} />)}</div>
          </div>
        </div>))}</div>
    </>
  );

  if (quiz) {
    const done = quiz.questions.filter((q) => (answers[q.id] || "").trim()).length;
    return (
      <>
        <PageHeader title="Diagnostic quiz" subtitle={`${quiz.questions.length} questions generated from your study material. Answered ${done}.`} />
        <ErrorBox message={error} />
        {quiz.skipped_topics.length > 0 && <p className="card p-3 text-sm mb-3">Skipped (not enough material): {quiz.skipped_topics.map((s) => s.topic).join(", ")}.</p>}
        <div className="space-y-3 mt-3">{quiz.questions.map((q, i) => (
          <div key={q.id} className="card p-5">
            <div className="text-xs text-ink-faint">{q.topic_name}</div>
            <div className="font-medium">{i + 1}. {q.question}</div>
            <div className="mt-3 space-y-2">
              {q.question_type === "multiple_choice" ? q.options.map((o, k) => (
                <label key={o} className={`flex gap-2 items-center rounded-lg border p-2 text-sm cursor-pointer ${answers[q.id] === o ? "border-accent bg-accent-soft" : "border-slate-200"}`}>
                  <input type="radio" name={`q${q.id}`} checked={answers[q.id] === o} onChange={() => setAnswers({ ...answers, [q.id]: o })} />{"ABCD"[k]}. {o}</label>
              )) : <textarea className="input" rows={3} placeholder="Type your answer" value={answers[q.id] || ""} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />}
            </div>
            <div className="mt-2 text-xs text-ink-soft">Source: {q.citation.map((c) => <Citation key={c.source_id} c={c} />)}</div>
          </div>))}</div>
        <div className="mt-5 flex gap-2">
          <button className="btn-primary" disabled={busy} onClick={submit}>{busy && <Loader2 className="h-4 w-4 animate-spin" />}{busy ? "Grading…" : "Submit answers"}</button>
          <button className="btn-ghost" disabled={busy} onClick={() => setQuiz(null)}>Discard quiz</button>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Diagnostic quiz" subtitle="Questions are written only from your uploaded study material, each with its source." />
      <ErrorBox message={error} />
      {list.length === 0 ? <Empty title="No syllabus topics yet" body="Upload a syllabus and map its topics first." to="/topics" action="Go to Topic Mapping" /> : (
        <div className="card p-5 mt-2">
          <div className="flex flex-wrap items-center gap-3 mb-3">
            <label className="text-sm">Questions per topic <select className="input !w-auto ml-2" value={per} onChange={(e) => setPer(+e.target.value)}><option>2</option><option>3</option></select></label>
            <button className="btn-ghost" onClick={() => setPicked(picked.length === list.length ? [] : list.map((t) => t.id))}>{picked.length === list.length ? "Clear all" : "Select all"}</button>
          </div>
          <div className="grid sm:grid-cols-2 gap-2">{list.map((t) => (
            <label key={t.id} className={`flex gap-2 items-start rounded-lg border p-3 text-sm cursor-pointer ${picked.includes(t.id) ? "border-accent bg-accent-soft" : "border-slate-200"}`}>
              <input type="checkbox" checked={picked.includes(t.id)} onChange={() => toggle(t.id)} /><span>{t.name}<span className="block text-xs text-ink-faint">{t.unit}</span></span></label>))}</div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button className="btn-primary" disabled={busy || !picked.length} onClick={() => generate(false)}>{busy && <Loader2 className="h-4 w-4 animate-spin" />}Quiz on {picked.length || "selected"} topic{picked.length === 1 ? "" : "s"}</button>
            <button className="btn-ghost" disabled={busy} onClick={() => generate(true)}>Take complete diagnostic</button>
          </div>
          {busy && <p className="text-sm text-ink-soft mt-3">Retrieving your notes and writing questions. This can take up to a minute.</p>}
        </div>
      )}
      {history.data?.length > 0 && <div className="card p-5 mt-4"><h2 className="font-medium mb-2">Past attempts</h2>
        {history.data.slice(0, 8).map((h) => <div key={h.attempt_id} className="flex justify-between text-sm py-1 border-t border-slate-100"><span>{h.date}</span><span>{h.correct}/{h.total} ({h.percent}%)</span></div>)}</div>}
    </>
  );
}
