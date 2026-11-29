import { Bar as RBar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import useFetch from "../hooks/useFetch";
import { Bar, Empty, ErrorBox, PageHeader, STATUS, Spinner, StatusChip } from "../components/ui";

export default function GapReport() {
  const { data, error, loading } = useFetch("/diagnostics/report");
  if (loading) return <Spinner />;
  if (error) return <ErrorBox message={error} />;
  if (!data.topics.length) return <><PageHeader title="Gap report" /><Empty title="No topics to diagnose" body="Map your syllabus topics, then take a quiz." to="/topics" action="Go to Topic Mapping" /></>;
  const assessed = data.topics.filter((t) => t.accuracy != null);
  return (
    <>
      <PageHeader title="Gap report" subtitle="Weak and high-weightage topics come first. Accuracy is correct ÷ answered across all your quizzes." />
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        {["weak", "medium", "strong", "unassessed"].map((s) => (
          <div key={s} className="card p-4"><StatusChip status={s} /><div className="text-2xl font-semibold mt-2">{data.counts[s]}</div></div>))}
      </div>
      {assessed.length > 0 && (
        <div className="card p-5 mb-5"><h2 className="font-medium mb-2">Accuracy by topic</h2>
          <div className="h-64"><ResponsiveContainer><BarChart data={assessed}><CartesianGrid strokeDasharray="3 3" stroke="#E5E8F0" /><XAxis dataKey="topic" fontSize={11} interval={0} angle={-20} textAnchor="end" height={60} /><YAxis domain={[0, 100]} unit="%" fontSize={12} /><Tooltip />
            <RBar dataKey="accuracy" name="Accuracy %" radius={4}>{assessed.map((t) => <Cell key={t.topic_id} fill={STATUS[t.status].hex} />)}</RBar></BarChart></ResponsiveContainer></div></div>
      )}
      <div className="space-y-3">{data.topics.map((t) => (
        <div key={t.topic_id} className={`card p-5 ${t.needs_attention ? "border-medium/50" : ""}`}>
          <div className="flex flex-wrap justify-between gap-2"><div className="font-medium">{t.rank}. {t.topic}</div><StatusChip status={t.status} /></div>
          <div className="mt-2"><Bar percent={t.accuracy} status={t.status} /></div>
          <div className="mt-2 grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs text-ink-soft">
            <span>Accuracy: {t.accuracy == null ? "not assessed" : `${t.accuracy}%`}</span><span>Correct: {t.correct}</span><span>Incorrect: {t.incorrect}</span>
            <span>Exam weightage: {t.exam_frequency}</span><span>Priority: {t.priority ?? "—"}</span></div>
          {t.needs_attention && <p className="text-xs text-medium mt-2">High exam weightage and not yet assessed. Needs attention.</p>}
          <p className="text-sm mt-2">{t.explanation}</p>
          <p className="text-sm mt-1 font-medium">{t.action}</p>
        </div>))}</div>
    </>
  );
}
