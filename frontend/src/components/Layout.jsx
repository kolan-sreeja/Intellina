import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { LayoutDashboard, Upload, FileText, ListTree, ClipboardCheck, Stethoscope, CalendarDays, MessageSquare, LineChart, Settings, LogOut, Menu, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";

const NAV = [
  ["/", "Dashboard", LayoutDashboard], ["/upload", "Upload Documents", Upload], ["/documents", "My Documents", FileText],
  ["/topics", "Topic Mapping", ListTree], ["/quiz", "Diagnostic Quiz", ClipboardCheck], ["/report", "Gap Report", Stethoscope],
  ["/revision", "Revision Plan", CalendarDays], ["/tutor", "AI Tutor", MessageSquare], ["/analytics", "Progress Analytics", LineChart],
  ["/settings", "Settings", Settings],
];

export default function Layout() {
  const [open, setOpen] = useState(false);
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const sidebar = (
    <nav className="flex flex-col h-full p-4 gap-1" aria-label="Main">
      <div className="font-display text-2xl font-semibold px-3 pb-4 text-white">Intellina</div>
      {NAV.map(([to, label, Icon]) => (
        <NavLink key={to} to={to} end={to === "/"} onClick={() => setOpen(false)}
          className={({ isActive }) => `flex items-center gap-3 px-3 py-2 rounded-lg text-sm ${isActive ? "bg-white/15 text-white" : "text-slate-300 hover:bg-white/10"}`}>
          <Icon className="h-4 w-4" />{label}
        </NavLink>
      ))}
      <button onClick={async () => { await logout(); nav("/login"); }} className="mt-auto flex items-center gap-3 px-3 py-2 rounded-lg text-sm text-slate-300 hover:bg-white/10">
        <LogOut className="h-4 w-4" />Logout <span className="ml-auto text-xs opacity-60 truncate max-w-[80px]">{user?.name}</span>
      </button>
    </nav>
  );
  return (
    <div className="min-h-screen lg:flex">
      <aside className="hidden lg:block w-64 bg-ink shrink-0 sticky top-0 h-screen">{sidebar}</aside>
      <div className="lg:hidden flex items-center justify-between bg-ink text-white px-4 py-3">
        <span className="font-display text-xl">Intellina</span>
        <button aria-label="Open menu" onClick={() => setOpen(true)}><Menu /></button>
      </div>
      {open && (
        <div className="lg:hidden fixed inset-0 z-40 flex">
          <div className="w-64 bg-ink">{sidebar}</div>
          <button aria-label="Close menu" className="flex-1 bg-black/40 text-white p-4 text-right" onClick={() => setOpen(false)}><X className="inline" /></button>
        </div>
      )}
      <main className="flex-1 min-w-0 p-5 lg:p-10 max-w-6xl"><Outlet /></main>
    </div>
  );
}
