import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/AppShell";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ToastProvider } from "@/components/ToastProvider";
import { LoadingState } from "@/components/ui";
import { AuthProvider, useAuth } from "@/features/auth/AuthContext";
import { AuthPage } from "@/features/auth/AuthPage";

const DashboardPage = lazy(() =>
  import("@/features/dashboard/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
const DatasetsPage = lazy(() =>
  import("@/features/datasets/DatasetsPage").then((m) => ({ default: m.DatasetsPage })),
);
const DatasetDetailPage = lazy(() =>
  import("@/features/datasets/DatasetDetailPage").then((m) => ({ default: m.DatasetDetailPage })),
);
const UploadPage = lazy(() =>
  import("@/features/datasets/UploadPage").then((m) => ({ default: m.UploadPage })),
);
const CatalogPage = lazy(() =>
  import("@/features/catalog/CatalogPage").then((m) => ({ default: m.CatalogPage })),
);
const ValidationPage = lazy(() =>
  import("@/features/validation/ValidationPage").then((m) => ({ default: m.ValidationPage })),
);
const QualityPage = lazy(() =>
  import("@/features/quality/QualityPage").then((m) => ({ default: m.QualityPage })),
);
const AnalyticsPage = lazy(() =>
  import("@/features/analytics/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage })),
);
const PipelinesPage = lazy(() =>
  import("@/features/pipelines/PipelinesPage").then((m) => ({ default: m.PipelinesPage })),
);
const LineagePage = lazy(() =>
  import("@/features/lineage/LineagePage").then((m) => ({ default: m.LineagePage })),
);
const IntelligencePage = lazy(() =>
  import("@/features/intelligence/IntelligencePage").then((m) => ({ default: m.IntelligencePage })),
);
const AdminPage = lazy(() =>
  import("@/features/admin/AdminPage").then((m) => ({ default: m.AdminPage })),
);
const StoragePage = lazy(() =>
  import("@/features/storage/StoragePage").then((m) => ({ default: m.StoragePage })),
);
const SettingsPage = lazy(() =>
  import("@/features/settings/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);

function ProtectedRoutes() {
  const { me, loading } = useAuth();
  if (loading) return <LoadingState label="Checking session..." />;
  if (!me) return <Navigate to="/login" replace />;

  return (
    <AppShell>
      <Suspense fallback={<LoadingState label="Loading workspace..." />}>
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
      </Suspense>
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
