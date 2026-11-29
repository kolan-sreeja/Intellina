import { useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { UploadCloud, FileText, CheckCircle2, AlertCircle } from "lucide-react";
import api, { errMsg } from "../services/api";
import { PageHeader, fmtSize } from "../components/ui";
import { useToast } from "../components/Toast";

const TYPES = [["syllabus", "Syllabus", "Used to extract units and topics"], ["study_material", "Study Material", "Textbooks and notes. Source for quizzes and tutor"], ["past_paper", "Past Papers", "Used to find exam weightage"]];

export default function UploadDocs() {
  const [searchParams] = useSearchParams();
const [docType, setDocType] = useState(
  searchParams.get("type") === "syllabus" ? "syllabus" : "study_material"
);
  const [items, setItems] = useState([]);
  const [drag, setDrag] = useState(false);
  const input = useRef();
  const toast = useToast();

  const upload = (files) => {
    [...files].forEach(async (file) => {
      const id = Math.random();
      const patch = (p) => setItems((x) => x.map((i) => (i.id === id ? { ...i, ...p } : i)));
      setItems((x) => [...x, { id, name: file.name, size: file.size, type: docType, progress: 0 }]);
      const form = new FormData(); form.append("file", file); form.append("doc_type", docType);
      try {
        await api.post("/documents/upload", form, { onUploadProgress: (e) => patch({ progress: Math.round((100 * e.loaded) / (e.total || file.size)) }) });
        patch({ progress: 100, done: true }); toast(`${file.name} uploaded. Processing started.`);
      } catch (e) { patch({ error: errMsg(e) }); toast(errMsg(e), "error"); }
    });
  };

  return (
    <>
      <PageHeader title="Upload documents" subtitle="PDF or TXT files up to 25 MB. Pick the category first, then add files." />
      <fieldset className="grid sm:grid-cols-3 gap-3 mb-4">
        <legend className="sr-only">Document category</legend>
        {TYPES.map(([v, l, h]) => (
          <label key={v} className={`card p-4 cursor-pointer ${docType === v ? "border-accent ring-1 ring-accent" : ""}`}>
            <input type="radio" className="sr-only" name="t" checked={docType === v} onChange={() => setDocType(v)} />
            <div className="font-medium">{l}</div><div className="text-xs text-ink-soft mt-1">{h}</div>
          </label>
        ))}
      </fieldset>
      <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files); }}
        className={`card border-2 border-dashed p-10 text-center ${drag ? "border-accent bg-accent-soft" : ""}`}>
        <UploadCloud className="h-8 w-8 mx-auto text-accent" />
        <p className="mt-2">Drag files here or</p>
        <button className="btn-primary mt-3" onClick={() => input.current.click()}>Browse files</button>
        <input ref={input} type="file" multiple accept=".pdf,.txt" hidden onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
      </div>
      {items.length > 0 && (
        <div className="card mt-4 divide-y divide-slate-100">
          {items.map((i) => (
            <div key={i.id} className="p-3 flex items-center gap-3 text-sm">
              <FileText className="h-4 w-4 text-ink-faint" />
              <div className="flex-1 min-w-0"><div className="truncate">{i.name} <span className="text-ink-faint">· {fmtSize(i.size)} · {TYPES.find((t) => t[0] === i.type)[1]}</span></div>
                {i.error ? <div className="text-weak">{i.error}</div> : <div className="h-1.5 mt-1 bg-slate-100 rounded"><div className="h-full bg-accent rounded" style={{ width: `${i.progress}%` }} /></div>}</div>
              {i.error ? <AlertCircle className="h-4 w-4 text-weak" /> : i.done ? <CheckCircle2 className="h-4 w-4 text-strong" /> : <span>{i.progress}%</span>}
            </div>
          ))}
          <div className="p-3 text-sm"><Link to="/documents" className="text-accent">View processing status in My Documents</Link></div>
        </div>
      )}
    </>
  );
}
