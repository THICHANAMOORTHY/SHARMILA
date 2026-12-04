import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { AppLayout } from "@/layouts/AppLayout";
import { Skeleton } from "@/components/ui/Primitives";
import type { UserRole } from "@/types/api";

import {
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
} from "@/pages/auth/AuthPages";
import { PublicPassportPage } from "@/pages/public/PublicPassportPage";
import { OverviewDashboardPage } from "@/pages/OverviewDashboardPage";
import { LiveMonitoringPage } from "@/pages/LiveMonitoringPage";
import {
  BatteriesPage,
  BatteryDetailPage,
  DigitalPassportPage,
  QrRfidPage,
} from "@/pages/BatteryInventoryPages";
import { LifecycleTimelinePage, OwnershipTransferPage } from "@/pages/LifecyclePages";
import {
  AiAnalyticsPage,
  DatasetInfoPage,
  DegradationForecastPage,
  HealthAnalysisPage,
  MlModelsPage,
  PredictiveMaintenancePage,
} from "@/pages/AiPages";
import {
  AlertsPage,
  MaintenanceRecordsPage,
  RecyclingPage,
  SecondLifePage,
} from "@/pages/OperationsPages";
import { DevicesPage, HistoricalReplayPage, SimulatorPage } from "@/pages/SimReplayPages";
import {
  AdminUsersPage,
  AuditLogsPage,
  ProfilePage,
  ReportsPage,
  SettingsPage,
} from "@/pages/AdminReportsPages";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 4000,
    },
  },
});

function ProtectedRoute({
  children,
  roles,
}: {
  children: React.ReactNode;
  roles?: UserRole[];
}) {
  const { isAuthenticated, loading, user } = useAuth();
  if (loading) {
    return (
      <div className="p-8">
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  if (roles && user && !roles.includes(user.role)) {
    return <Navigate to="/dashboard" replace />;
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              {/* Public & Auth Routes */}
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />
              <Route path="/passport/public/:token" element={<PublicPassportPage />} />

              {/* Authenticated Application Shell */}
              <Route
                element={
                  <ProtectedRoute>
                    <AppLayout />
                  </ProtectedRoute>
                }
              >
                <Route path="/" element={<Navigate to="/dashboard" replace />} />
                <Route path="/dashboard" element={<OverviewDashboardPage />} />
                <Route path="/monitoring" element={<LiveMonitoringPage />} />
                <Route path="/batteries" element={<BatteriesPage />} />
                <Route path="/batteries/:batteryId" element={<BatteryDetailPage />} />
                <Route path="/passport" element={<DigitalPassportPage />} />
                <Route path="/qr-rfid" element={<QrRfidPage />} />
                <Route path="/lifecycle" element={<LifecycleTimelinePage />} />
                <Route path="/ownership" element={<OwnershipTransferPage />} />
                <Route path="/ai-analytics" element={<AiAnalyticsPage />} />
                <Route path="/health-analysis" element={<HealthAnalysisPage />} />
                <Route path="/degradation" element={<DegradationForecastPage />} />
                <Route path="/predictive-maintenance" element={<PredictiveMaintenancePage />} />
                <Route path="/maintenance" element={<MaintenanceRecordsPage />} />
                <Route path="/alerts" element={<AlertsPage />} />
                <Route
                  path="/second-life"
                  element={
                    <ProtectedRoute roles={["administrator", "service_centre", "recycler", "ev_owner"]}>
                      <SecondLifePage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/recycling"
                  element={
                    <ProtectedRoute roles={["administrator", "recycler", "service_centre"]}>
                      <RecyclingPage />
                    </ProtectedRoute>
                  }
                />
                <Route path="/replay" element={<HistoricalReplayPage />} />
                <Route path="/simulator" element={<SimulatorPage />} />
                <Route path="/devices" element={<DevicesPage />} />
                <Route path="/reports" element={<ReportsPage />} />
                <Route path="/ml-models" element={<MlModelsPage />} />
                <Route path="/dataset" element={<DatasetInfoPage />} />
                <Route
                  path="/admin/users"
                  element={
                    <ProtectedRoute roles={["administrator"]}>
                      <AdminUsersPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="/admin/audit-logs"
                  element={
                    <ProtectedRoute roles={["administrator"]}>
                      <AuditLogsPage />
                    </ProtectedRoute>
                  }
                />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="/profile" element={<ProfilePage />} />
              </Route>

              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          </BrowserRouter>
          <Toaster richColors position="top-right" />
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
