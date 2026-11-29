import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import useFetch from "../hooks/useFetch";
import { Empty, ErrorBox, PageHeader, STATUS, Spinner, Stat } from "../components/ui";

const Card = ({ title, children }) => <div className="card p-5"><h2 className="font-medium mb-3">{title}</h2><div className="h-64">{children}</div></div>;

export default function Analytics() {
  const { data: d, error, loading } = useFetch("/dashboard/progress");
  if (loading) return <Spinner />;
  if (error) return <ErrorBox message={error} />;
  if (!d.score_history.length) return <><PageHeader title="Progress analytics" /><Empty title="No quiz data yet" body="Charts are drawn from your saved quiz attempts." to="/quiz" action="Take a quiz" /></>;
  const dist = d.distribution.filter((x) => x.value > 0);
  return (
    <>
      <PageHeader title="Progress analytics" subtitle="Every chart is drawn from your saved quiz attempts." />
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-5">
        <Stat label="Overall accuracy" value={`${d.overall_accuracy}%`} /><Stat label="Quiz attempts" value={d.score_history.length} /><Stat label="Topics assessed" value={d.topic_performance.length} />
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Score history"><ResponsiveContainer><LineChart data={d.score_history}><CartesianGrid strokeDasharray="3 3" stroke="#E5E8F0" /><XAxis dataKey="date" fontSize={12} /><YAxis domain={[0, 100]} unit="%" fontSize={12} /><Tooltip /><Line dataKey="percent" name="Score %" stroke="#5B4DDB" strokeWidth={2} /></LineChart></ResponsiveContainer></Card>
        <Card title="Topic-wise accuracy"><ResponsiveContainer><BarChart data={d.topic_performance}><CartesianGrid strokeDasharray="3 3" stroke="#E5E8F0" /><XAxis dataKey="topic" fontSize={11} interval={0} angle={-20} textAnchor="end" height={60} /><YAxis domain={[0, 100]} unit="%" fontSize={12} /><Tooltip /><Bar dataKey="accuracy" name="Accuracy %" radius={4}>{d.topic_performance.map((t) => <Cell key={t.topic} fill={STATUS[t.status].hex} />)}</Bar></BarChart></ResponsiveContainer></Card>
        <Card title="Weak / Medium / Strong distribution"><ResponsiveContainer><PieChart><Pie data={dist} dataKey="value" nameKey="name" outerRadius={90} label>{dist.map((x) => <Cell key={x.key} fill={STATUS[x.key].hex} />)}</Pie><Legend /><Tooltip /></PieChart></ResponsiveContainer></Card>
        <div className="card p-5"><h2 className="font-medium mb-2">Weak topics improvement</h2>
          {d.weak_improvement.length === 0 ? <p className="text-sm text-ink-soft">Topics that started weak and have been retested will appear here.</p> : d.weak_improvement.map((r) => <div key={r.topic_id} className="flex justify-between text-sm py-1 border-t border-slate-100"><span>{r.topic}</span><span className={r.change >= 0 ? "text-strong" : "text-weak"}>{r.first}% → {r.latest}% ({r.change >= 0 ? "+" : ""}{r.change})</span></div>)}
          <h2 className="font-medium mt-5 mb-2">Strong topics maintained</h2>
          {d.strong_maintained.length === 0 ? <p className="text-sm text-ink-soft">None yet.</p> : d.strong_maintained.map((r) => <div key={r.topic_id} className="flex justify-between text-sm py-1 border-t border-slate-100"><span>{r.topic}</span><span>{r.latest}% over {r.attempts} attempts</span></div>)}</div>
      </div>
    </>
  );
}
