import { useState } from "react";
import { Bar as RBar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Loader2, Sparkles, FileSearch } from "lucide-react";
import api, { errMsg } from "../services/api";
import useFetch from "../hooks/useFetch";
import { Empty, ErrorBox, PageHeader, Spinner } from "../components/ui";
import { useToast } from "../components/Toast";

function Node({ n }) {
  return (
    <li className="mt-1">
      <span className={n.kind === "unit" ? "font-medium" : n.kind === "topic" ? "" : "text-ink-soft text-sm"}>
        {n.name}{n.kind === "topic" && <span className="ml-2 text-xs bg-accent-soft text-accent rounded px-1.5">{n.exam_frequency} past-paper Qs</span>}
      </span>
      {n.children.length > 0 && <ul className="ml-5 border-l border-slate-200 pl-3">{n.children.map((c) => <Node key={c.id} n={c} />)}</ul>}
    </li>
  );
}

export default function TopicMapping() {
  const topics = useFetch("/topics");
  const weight = useFetch("/past-papers/weightage");
  const [busy, setBusy] = useState(null);
  const toast = useToast();
  const run = async (key, url, okMsg) => {
    setBusy(key);
    try { const r = await api.post(url); toast(okMsg(r.data)); topics.reload(true); weight.reload(true); }
    catch (e) { toast(errMsg(e), "error"); } finally { setBusy(null); }
  };
  if (topics.loading) return <Spinner />;
  const rows = weight.data?.rows?.filter((r) => r.frequency > 0) || [];
  return (
    <>
      <PageHeader title="Topic mapping" subtitle="Your syllabus structure, with how often each topic appears in past papers.">
        <button className="btn-ghost" disabled={!!busy} onClick={() => run("t", "/topics/generate", (d) => `Syllabus mapped: ${d.created} new, ${d.deactivated} removed.`)}>
          {busy === "t" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}{topics.data?.length ? "Regenerate topics" : "Generate topics"}</button>
        <button className="btn-primary" disabled={!!busy || !topics.data?.length} onClick={() => run("p", "/past-papers/analyze", (d) => `${d.questions_extracted} questions found: ${d.mapped} mapped, ${d.unclassified} unclassified.`)}>
          {busy === "p" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSearch className="h-4 w-4" />}Analyze past papers</button>
      </PageHeader>
      <ErrorBox message={topics.error} />
      {busy && <p className="text-sm text-ink-soft mb-3">Working with Gemini. This can take a minute.</p>}
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card p-5">
          <h2 className="font-medium mb-2">Syllabus hierarchy</h2>
          {topics.data?.length ? <ul>{topics.data.map((n) => <Node key={n.id} n={n} />)}</ul> :
            <Empty title="No topics yet" body="Upload a document as Syllabus. Topics are generated automatically, or press Generate topics." to="/upload?type=syllabus" action="Upload syllabus" />}
        </div>
        <div className="card p-5">
          <h2 className="font-medium mb-2">Exam weightage</h2>
          {weight.data?.total_questions === 0 || rows.length === 0 ? <p className="text-sm text-ink-soft">No mapped past-paper questions yet. Upload past papers and press Analyze past papers.</p> : (
            <>
             <div style={{ height: Math.max(320, rows.length * 42) }}>
  <ResponsiveContainer width="100%" height="100%">
    <BarChart
      data={rows}
      layout="vertical"
      margin={{ left: 10, right: 20 }}
    >
      <CartesianGrid strokeDasharray="3 3" stroke="#E5E8F0" />
      <XAxis type="number" allowDecimals={false} fontSize={12} />
      <YAxis
        type="category"
        dataKey="topic"
        width={150}
        fontSize={11}
        tickFormatter={(value) =>
          value.length > 23 ? value.slice(0, 23) + "..." : value
        }
      />
      <Tooltip />
      <RBar
        dataKey="frequency"
        name="Questions"
        fill="#5B4DDB"
        radius={4}
      />
    </BarChart>
  </ResponsiveContainer>
</div>
              <table className="w-full text-sm mt-3"><thead className="text-left text-ink-soft"><tr><th>Topic</th><th className="text-right">Questions</th><th className="text-right">Share</th></tr></thead>
                <tbody>{rows.map((r) => <tr key={r.topic_id} className="border-t border-slate-100"><td className="py-1">{r.topic}</td><td className="text-right">{r.frequency}</td><td className="text-right">{r.share_percent}%</td></tr>)}</tbody></table>
              <p className="text-xs text-ink-soft mt-2">{weight.data.unclassified} of {weight.data.total_questions} questions could not be matched confidently and are left unclassified.</p>
            </>
          )}
        </div>
      </div>
    </>
  );
}
