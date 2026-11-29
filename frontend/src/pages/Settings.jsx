import { useAuth } from "../context/AuthContext";
import useFetch from "../hooks/useFetch";
import { PageHeader, Spinner } from "../components/ui";

export default function Settings() {
  const { user } = useAuth();
  const { data, loading } = useFetch("/system/status");
  return (
    <>
      <PageHeader title="Settings" />
      <div className="card p-5 max-w-xl space-y-2 text-sm">
        <h2 className="font-medium">Account</h2>
        <div>Name: {user.name}</div><div>Email: {user.email}</div>
      </div>
      <div className="card p-5 max-w-xl mt-4 text-sm">
        <h2 className="font-medium mb-2">AI configuration</h2>
        {loading ? <Spinner /> : data.gemini_configured ? (
          <p className="text-strong">Gemini API key detected. Generation model: {data.model}. Embedding model: {data.embedding_model}.</p>
        ) : (
          <p className="text-weak">No Gemini API key found. Copy <code>.env.example</code> to <code>.env</code>, set <code>GEMINI_API_KEY</code>, then restart the backend. Quizzes, topic mapping, past-paper analysis, planning and the tutor need it.</p>
        )}
        <p className="text-ink-soft mt-2">The key is read by the backend only and never sent to the browser.</p>
      </div>
    </>
  );
}
