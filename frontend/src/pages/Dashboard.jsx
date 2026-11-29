import { Link } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import useFetch from "../hooks/useFetch";
import { Empty, ErrorBox, PageHeader, Spinner, Stat } from "../components/ui";

export default function Dashboard() {
  const { data: d, error, loading } = useFetch("/dashboard/summary");
  if (loading) return <Spinner />;
  if (error) return <ErrorBox message={error} />;
  const acc = d.overall_accuracy == null ? "—" : `${d.overall_accuracy}%`;
  return (
    <>
      <PageHeader title={`Welcome back, ${d.name.split(" ")[0]}`} subtitle="Where you stand today, based on your uploaded materials and quiz results." />
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Stat label="Documents" value={d.documents} />
        <Stat label="Syllabus topics" value={d.topics} />
        <Stat label="Quiz attempts" value={d.quiz_attempts} />
        <Stat label="Overall accuracy" value={acc} />
        <Stat label="Weak topics" value={<span className="text-weak">{d.counts.weak}</span>} />
        <Stat label="Medium topics" value={<span className="text-medium">{d.counts.medium}</span>} />
        <Stat label="Strong topics" value={<span className="text-strong">{d.counts.strong}</span>} />
        <Stat label="Unassessed" value={d.counts.unassessed} />
      </div>
      <div className="grid lg:grid-cols-3 gap-4 mt-6">
        <div className="card p-5 lg:col-span-2">
          <h2 className="font-medium mb-3">Quiz score over time</h2>
          {d.score_history.length === 0 ? <p className="text-sm text-ink-soft py-10 text-center">No submitted quizzes yet. <Link className="text-accent" to="/quiz">Take a diagnostic quiz</Link> to see your trend.</p> : (
            <div className="h-60"><ResponsiveContainer><LineChart data={d.score_history}><CartesianGrid strokeDasharray="3 3" stroke="#E5E8F0" /><XAxis dataKey="date" fontSize={12} /><YAxis domain={[0, 100]} unit="%" fontSize={12} /><Tooltip /><Line type="monotone" dataKey="percent" stroke="#5B4DDB" strokeWidth={2} name="Score %" /></LineChart></ResponsiveContainer></div>
          )}
        </div>
        <div className="card p-5">
          <h2 className="font-medium mb-3">Upcoming revision</h2>
          {d.upcoming.length === 0 ? <p className="text-sm text-ink-soft">No active plan. <Link className="text-accent" to="/revision">Create a revision plan</Link>.</p> : d.upcoming.map((day) => (
            <div key={day.day} className="mb-3 text-sm"><div className="font-medium">Day {day.day} · {day.date}</div>
              {day.sessions.map((s, i) => <div key={i} className="text-ink-soft">{s.topic} — {s.minutes} min</div>)}</div>
          ))}
        </div>
      </div>
      <div className="card p-5 mt-4">
        <h2 className="font-medium mb-3">Recent quiz activity</h2>
        {d.recent_quizzes.length === 0 ? <Empty title="No quizzes yet" body="Your latest attempts will appear here." to="/quiz" action="Start a quiz" /> : (
          <table className="w-full text-sm"><tbody>{d.recent_quizzes.map((q) => (
            <tr key={q.attempt_id} className="border-t border-slate-100"><td className="py-2">{q.date}</td><td>{q.mode === "full" ? "Complete diagnostic" : "Topic quiz"}</td><td className="text-right">{q.correct}/{q.total} ({q.percent}%)</td></tr>
          ))}</tbody></table>
        )}
      </div>
    </>
  );
}
