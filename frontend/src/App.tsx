import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth/AuthContext";
import { ErrorState, Loading } from "./components/QueryState";
import AppLayout from "./components/AppLayout";
import LoginPage from "./pages/LoginPage";
import HomePage from "./pages/HomePage";
import MyWorkPage from "./pages/MyWorkPage";
import InboxPage from "./pages/InboxPage";
import VaultPage from "./pages/VaultPage";
import DocsPage from "./pages/DocsPage";
import AdminPage from "./pages/AdminPage";
import TokensPage from "./pages/TokensPage";
import TemplatesPage from "./pages/TemplatesPage";
import ClientsPage from "./pages/ClientsPage";
import ClientPage from "./pages/ClientPage";
import ProjectPage from "./pages/project/ProjectPage";
import BoardTab from "./pages/project/BoardTab";
import MilestonesTab from "./pages/project/MilestonesTab";
import MembersTab from "./pages/project/MembersTab";
import AccessTab from "./pages/project/AccessTab";
import SettingsTab from "./pages/project/SettingsTab";
import DocsTab from "./pages/project/DocsTab";

export default function App() {
  const { user, loading, backendDown, retry } = useAuth();

  if (loading) return <Loading />;
  if (backendDown)
    return (
      <ErrorState
        error={new Error("Не удалось связаться с backend. Проверьте, что сервер запущен.")}
        onRetry={retry}
      />
    );
  if (!user) return <LoginPage />;

  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/projects" element={<HomePage />} />
        <Route path="/my" element={<MyWorkPage />} />
        <Route path="/inbox" element={<InboxPage />} />
        <Route path="/docs" element={<DocsPage />} />
        <Route path="/templates" element={<TemplatesPage />} />
        <Route path="/clients" element={<ClientsPage />} />
        <Route path="/clients/:id" element={<ClientPage />} />

        <Route path="/projects/:key" element={<ProjectPage />}>
          <Route index element={<BoardTab />} />
          <Route path="milestones" element={<MilestonesTab />} />
          <Route path="members" element={<MembersTab />} />
          <Route path="access" element={<AccessTab />} />
          <Route path="docs" element={<DocsTab />} />
          <Route path="settings" element={<SettingsTab />} />
        </Route>

        <Route path="/vault" element={<VaultPage />} />
        <Route path="/tokens" element={<TokensPage />} />
        {user.role === "admin" && <Route path="/admin" element={<AdminPage />} />}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
