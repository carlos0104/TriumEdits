import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { AuthProvider, useAuth } from "./auth";
import { AppShell } from "./components/AppShell";
import { DesignEditorPage } from "./design/DesignEditorPage";
import { EditorPage } from "./editor/EditorPage";
import { CreatorPage } from "./pages/CreatorPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LibraryPage } from "./pages/LibraryPage";
import { LoginPage } from "./pages/LoginPage";
import { ProjectPage } from "./pages/ProjectPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ReelsPage } from "./pages/ReelsPage";
import { VoicePage } from "./pages/VoicePage";

function Routed() {
  const { user, loading } = useAuth();
  if (loading) return <div className="splash" aria-busy="true" />;
  if (!user) return <LoginPage />;
  return (
    <Routes>
      <Route path="projetos/:id/editar" element={<EditorPage />} />
      <Route path="projetos/:id/arte" element={<DesignEditorPage />} />
      <Route element={<AppShell />}>
        <Route index element={<DashboardPage />} />
        <Route path="projetos" element={<ProjectsPage />} />
        <Route path="projetos/:id" element={<ProjectPage />} />
        <Route path="biblioteca" element={<LibraryPage />} />
        <Route path="criar" element={<CreatorPage />} />
        <Route path="reels" element={<ReelsPage />} />
        <Route path="voz" element={<VoicePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routed />
      </BrowserRouter>
    </AuthProvider>
  );
}
