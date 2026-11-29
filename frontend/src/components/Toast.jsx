import { createContext, useCallback, useContext, useState } from "react";
import { CheckCircle2, AlertCircle, X } from "lucide-react";

const Ctx = createContext(null);
export const useToast = () => useContext(Ctx);

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((message, type = "success") => {
    const id = Math.random();
    setItems((x) => [...x, { id, message, type }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 5000);
  }, []);
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`card flex items-start gap-2 p-3 text-sm ${t.type === "error" ? "border-weak/40" : "border-strong/40"}`}>
            {t.type === "error" ? <AlertCircle className="h-4 w-4 mt-0.5 text-weak shrink-0" /> : <CheckCircle2 className="h-4 w-4 mt-0.5 text-strong shrink-0" />}
            <span className="flex-1">{t.message}</span>
            <button aria-label="Dismiss" onClick={() => setItems((x) => x.filter((i) => i.id !== t.id))}><X className="h-4 w-4 text-ink-faint" /></button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
