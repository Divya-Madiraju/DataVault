import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/AppShell";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ToastProvider } from "@/components/ToastProvider";
import { LoadingState } from "@/components/ui";
import { AuthProvider, useAuth } from "@/features/auth/AuthContext";
import { AuthPage } from "@/features/auth/AuthPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { DatasetDetailPage } from "@/features/datasets/DatasetDetailPage";
import { DatasetsPage } from "@/features/datasets/DatasetsPage";
import { UploadPage } from "@/features/datasets/UploadPage";
import { AnalyticsPage } from "@/features/analytics/AnalyticsPage";
import { CatalogPage } from "@/features/catalog/CatalogPage";
import { QualityPage } from "@/features/quality/QualityPage";
import { ValidationPage } from "@/features/validation/ValidationPage";
import { AdminPage } from "@/features/admin/AdminPage";
import { IntelligencePage } from "@/features/intelligence/IntelligencePage";
import { LineagePage } from "@/features/lineage/LineagePage";
import { PipelinesPage } from "@/features/pipelines/PipelinesPage";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { StoragePage } from "@/features/storage/StoragePage";

function ProtectedRoutes() {
  const { me, loading } = useAuth();
  if (loading) return <LoadingState label="Checking session..." />;
  if (!me) return <Navigate to="/login" replace />;

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/datasets" element={<DatasetsPage />} />
        <Route path="/datasets/:id" element={<DatasetDetailPage />} />
        <Route path="/upload" element={<UploadPage />} />
        <Route path="/catalog" element={<CatalogPage />} />
        <Route path="/validation" element={<ValidationPage />} />
        <Route path="/quality" element={<QualityPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/pipelines" element={<PipelinesPage />} />
        <Route path="/lineage" element={<LineagePage />} />
        <Route path="/intelligence" element={<IntelligencePage />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="/storage" element={<StoragePage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

export function App() {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<AuthPage defaultMode="login" />} />
            <Route path="/register" element={<AuthPage defaultMode="register" />} />
            <Route path="/reset-password" element={<AuthPage defaultMode="reset" />} />
            <Route path="/verify-email" element={<AuthPage defaultMode="verify" />} />
            <Route path="/*" element={<ProtectedRoutes />} />
          </Routes>
        </AuthProvider>
      </ToastProvider>
    </ErrorBoundary>
  );
}

export default App;
