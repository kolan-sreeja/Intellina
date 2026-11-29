import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import UploadDocs from "./pages/UploadDocs";
import MyDocuments from "./pages/MyDocuments";
import TopicMapping from "./pages/TopicMapping";
import Quiz from "./pages/Quiz";
import GapReport from "./pages/GapReport";
import Revision from "./pages/Revision";
import Tutor from "./pages/Tutor";
import Analytics from "./pages/Analytics";
import Settings from "./pages/Settings";

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <Spinner />;
  return user ? children : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route index element={<Dashboard />} />
        <Route path="upload" element={<UploadDocs />} />
        <Route path="documents" element={<MyDocuments />} />
        <Route path="topics" element={<TopicMapping />} />
        <Route path="quiz" element={<Quiz />} />
        <Route path="report" element={<GapReport />} />
        <Route path="revision" element={<Revision />} />
        <Route path="tutor" element={<Tutor />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
