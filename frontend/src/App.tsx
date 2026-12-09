import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/auth/ProtectedRoute";
import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { AuthPage } from "./pages/AuthPage";
import { ChatPage } from "./pages/ChatPage";
import { CitationsPage } from "./pages/CitationsPage";
import { ComparePage } from "./pages/ComparePage";
import { GapsPage } from "./pages/GapsPage";
import { LandingPage } from "./pages/LandingPage";
import { LibraryPage } from "./pages/LibraryPage";
import { PaperDetailPage } from "./pages/PaperDetailPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UploadPage } from "./pages/UploadPage";
import { WorkspaceDashboardPage } from "./pages/WorkspaceDashboardPage";
import { WorkspacesPage } from "./pages/WorkspacesPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />

      <Route element={<ProtectedRoute />}>
        <Route path="/workspaces" element={<WorkspacesPage />} />
        <Route path="/settings" element={<SettingsPage />} />

        <Route
          path="/workspaces/:workspaceId"
          element={<WorkspaceDashboardPage />}
        />
        <Route
          path="/workspaces/:workspaceId/library"
          element={<LibraryPage />}
        />
        <Route
          path="/workspaces/:workspaceId/upload"
          element={<UploadPage />}
        />
        <Route
          path="/workspaces/:workspaceId/papers/:paperId"
          element={<PaperDetailPage />}
        />
        <Route path="/workspaces/:workspaceId/chat" element={<ChatPage />} />
        <Route
          path="/workspaces/:workspaceId/citations"
          element={<CitationsPage />}
        />
        <Route
          path="/workspaces/:workspaceId/compare"
          element={<ComparePage />}
        />
        <Route path="/workspaces/:workspaceId/gaps" element={<GapsPage />} />
        <Route
          path="/workspaces/:workspaceId/settings"
          element={<SettingsPage />}
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
}

export default App;
