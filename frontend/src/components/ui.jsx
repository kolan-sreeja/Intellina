import { Loader2, Inbox, AlertCircle } from "lucide-react";
import { Link } from "react-router-dom";

export const STATUS = {
  weak: { label: "Weak", bar: "bg-weak", chip: "bg-weak-soft text-weak", hex: "#D64550" },
  medium: { label: "Medium", bar: "bg-medium", chip: "bg-medium-soft text-medium", hex: "#C98A00" },
  strong: { label: "Strong", bar: "bg-strong", chip: "bg-strong-soft text-strong", hex: "#2E9E6B" },
  unassessed: { label: "Unassessed", bar: "bg-slate-300", chip: "bg-slate-100 text-ink-soft", hex: "#B6BDCE" },
};

export const PageHeader = ({ title, subtitle, children }) => (
  <div className="flex flex-wrap items-end justify-between gap-3 mb-6">
    <div>
      <h1 className="font-display text-3xl font-semibold">{title}</h1>
      {subtitle && <p className="text-ink-soft mt-1 max-w-2xl">{subtitle}</p>}
    </div>
    <div className="flex gap-2 flex-wrap">{children}</div>
  </div>
);

export const Spinner = ({ label = "Loading" }) => (
  <div className="flex items-center gap-2 text-ink-soft py-8 justify-center"><Loader2 className="h-4 w-4 animate-spin" />{label}…</div>
);

export const ErrorBox = ({ message }) => message ? (
  <div className="flex gap-2 items-start rounded-lg bg-weak-soft text-weak p-3 text-sm" role="alert"><AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />{message}</div>
) : null;

export const Empty = ({ title, body, to, action }) => (
  <div className="card p-10 text-center">
    <Inbox className="h-8 w-8 mx-auto text-ink-faint" />
    <h3 className="font-medium mt-3">{title}</h3>
    <p className="text-ink-soft text-sm mt-1 max-w-md mx-auto">{body}</p>
    {to && <Link to={to} className="btn-primary mt-4">{action}</Link>}
  </div>
);

export const StatusChip = ({ status }) => <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${STATUS[status].chip}`}>{STATUS[status].label}</span>;

export const Bar = ({ percent, status }) => (
  <div className="h-2 rounded-full bg-slate-100 overflow-hidden" role="progressbar" aria-valuenow={percent ?? 0} aria-valuemin={0} aria-valuemax={100}>
    <div className={`h-full ${STATUS[status].bar}`} style={{ width: `${percent ?? 0}%` }} />
  </div>
);

export const Citation = ({ c }) => (
  <span className="inline-flex items-center text-xs bg-accent-soft text-accent rounded-md px-2 py-0.5 mr-1 mt-1">{c.label || c.filename}</span>
);

export const Stat = ({ label, value, hint }) => (
  <div className="card p-4"><div className="text-sm text-ink-soft">{label}</div><div className="text-2xl font-semibold mt-1">{value}</div>{hint && <div className="text-xs text-ink-faint mt-1">{hint}</div>}</div>
);

export const fmtSize = (b) => b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`;
export const fmtDate = (s) => new Date(s + (s.endsWith("Z") ? "" : "Z")).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
