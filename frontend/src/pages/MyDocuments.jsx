import { useEffect } from "react";
import { Trash2, RefreshCw } from "lucide-react";
import api, { errMsg } from "../services/api";
import useFetch from "../hooks/useFetch";
import { Empty, ErrorBox, PageHeader, Spinner, fmtDate, fmtSize } from "../components/ui";
import { useToast } from "../components/Toast";

const LABEL = { syllabus: "Syllabus", study_material: "Study Material", past_paper: "Past Papers" };
const CHIP = { pending: "bg-slate-100 text-ink-soft", processing: "bg-accent-soft text-accent", ready: "bg-strong-soft text-strong", failed: "bg-weak-soft text-weak" };

export default function MyDocuments() {
  const { data, error, loading, reload } = useFetch("/documents");
  const toast = useToast();
  const busy = data?.some((d) => d.status === "pending" || d.status === "processing");
  useEffect(() => { if (!busy) return; const t = setInterval(() => reload(true), 2500); return () => clearInterval(t); }, [busy, reload]);

  const remove = async (d) => {
    if (!confirm(`Delete ${d.filename}? Its indexed content is removed too.`)) return;
    try { await api.delete(`/documents/${d.id}`); toast("Document deleted."); reload(true); } catch (e) { toast(errMsg(e), "error"); }
  };
  const retry = async (d) => { try { await api.post(`/documents/${d.id}/reprocess`); reload(true); } catch (e) { toast(errMsg(e), "error"); } };

  if (loading) return <Spinner />;
  return (
    <>
      <PageHeader title="My documents" subtitle="Everything you have uploaded and whether it has been indexed." />
      <ErrorBox message={error} />
      {data?.length === 0 ? <Empty title="No documents yet" body="Upload a syllabus, notes and past papers to get started." to="/upload" action="Upload documents" /> : (
        <div className="card overflow-x-auto"><table className="w-full text-sm min-w-[640px]">
          <thead className="text-left text-ink-soft"><tr><th className="p-3">Name</th><th>Category</th><th>Size</th><th>Uploaded</th><th>Status</th><th /></tr></thead>
          <tbody>{data?.map((d) => (
            <tr key={d.id} className="border-t border-slate-100 align-top">
              <td className="p-3 max-w-[220px] truncate">{d.filename}{d.status === "ready" && <div className="text-xs text-ink-faint">{d.chunk_count} chunks · {d.page_count || "—"} pages</div>}</td>
              <td>{LABEL[d.doc_type]}</td><td>{fmtSize(d.size_bytes)}</td><td>{fmtDate(d.created_at)}</td>
              <td><span className={`text-xs px-2 py-0.5 rounded-full ${CHIP[d.status]}`}>{d.status}</span>{d.error && <div className="text-xs text-weak mt-1 max-w-xs">{d.error}</div>}</td>
              <td className="text-right whitespace-nowrap pr-2">
                {d.status === "failed" && <button className="btn-ghost !px-2" aria-label="Retry processing" onClick={() => retry(d)}><RefreshCw className="h-4 w-4" /></button>}
                <button className="btn-danger !px-2" aria-label={`Delete ${d.filename}`} onClick={() => remove(d)}><Trash2 className="h-4 w-4" /></button>
              </td>
            </tr>))}</tbody></table></div>
      )}
    </>
  );
}
