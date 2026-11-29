import { useEffect, useRef, useState } from "react";
import { Send, Loader2, BookX } from "lucide-react";
import api, { errMsg } from "../services/api";
import useFetch from "../hooks/useFetch";
import { Citation, ErrorBox, PageHeader, Spinner } from "../components/ui";

const IDEAS = ["Explain this topic in simple words", "Give an example from my notes", "Why is this formula used?"];

export default function Tutor() {
  const hist = useFetch("/tutor/history");
  const [msgs, setMsgs] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const end = useRef();
  useEffect(() => { if (hist.data) setMsgs(hist.data); }, [hist.data]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);

  const send = async (m) => {
    const message = (m ?? text).trim();
    if (!message || busy) return;
    setText(""); setError(null); setBusy(true);
    setMsgs((x) => [...x, { id: Math.random(), role: "user", content: message }]);
    try {
      const r = (await api.post("/tutor/chat", { message })).data;
      setMsgs((x) => [...x, { id: Math.random(), role: "assistant", content: r.answer, citations: r.citations, grounded: r.grounded }]);
    } catch (e) { setError(errMsg(e)); } finally { setBusy(false); }
  };
  if (hist.loading) return <Spinner />;
  return (
    <div className="flex flex-col h-[calc(100vh-8rem)]">
      <PageHeader title="Intellina AI Tutor" subtitle="Answers come only from your uploaded study material, with sources." />
      <div className="card flex-1 overflow-y-auto p-4 space-y-3">
        {msgs.length === 0 && <div className="text-sm text-ink-soft text-center py-10">Ask about a concept from your notes.<div className="flex flex-wrap gap-2 justify-center mt-3">{IDEAS.map((i) => <button key={i} className="btn-ghost !text-xs" onClick={() => setText(i + ": ")}>{i}</button>)}</div></div>}
        {msgs.map((m) => (
          <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : ""}`}>
            <div className={`max-w-[85%] rounded-xl px-4 py-2 text-sm whitespace-pre-wrap ${m.role === "user" ? "bg-ink text-white" : m.grounded === false ? "bg-medium-soft" : "bg-accent-soft"}`}>
              {m.grounded === false && <BookX className="h-4 w-4 inline mr-1 text-medium" />}{m.content}
              {m.citations?.length > 0 && <div className="mt-2">{m.citations.map((c) => <Citation key={c.source_id + c.label} c={c} />)}</div>}
            </div>
          </div>))}
        {busy && <div className="text-sm text-ink-soft flex items-center gap-2"><Loader2 className="h-4 w-4 animate-spin" />Searching your notes…</div>}
        <div ref={end} />
      </div>
      <div className="mt-2"><ErrorBox message={error} /></div>
      <form className="flex gap-2 mt-2" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <input className="input" placeholder="Ask a question about your notes" value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} />
        <button className="btn-primary" disabled={busy || !text.trim()} aria-label="Send"><Send className="h-4 w-4" /></button>
      </form>
    </div>
  );
}
