import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppFilterProvider } from './context/AppFilterContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { useLiveWebSocket } from './hooks/useWebSocket';
import { AppShell } from './components/layout/AppShell';
import { LoginPage } from './pages/LoginPage';
import { OverviewPage } from './pages/OverviewPage';
import { LiveMonitoringPage } from './pages/LiveMonitoringPage';
import { EnergyAnalyticsPage } from './pages/EnergyAnalyticsPage';
import { ForecastingPage } from './pages/ForecastingPage';
import { AnomaliesPage } from './pages/AnomaliesPage';
import { EfficiencyPage } from './pages/EfficiencyPage';
import { DevicesPage } from './pages/DevicesPage';
import { BuildingsPage } from './pages/BuildingsPage';
import { AlertsPage } from './pages/AlertsPage';
import { ReportsPage } from './pages/ReportsPage';
import { DatasetsPage } from './pages/DatasetsPage';
import { DataSourcesPage } from './pages/DataSourcesPage';
import { ModelPerformancePage } from './pages/ModelPerformancePage';
import { GrafanaPage } from './pages/GrafanaPage';
import { UsersPage } from './pages/UsersPage';
import { SettingsPage } from './pages/SettingsPage';

const AuthenticatedRoutes: React.FC = () => {
  const { user, loading } = useAuth();
  const { connected, latestReadings, liveAlerts } = useLiveWebSocket();

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#090B14] text-sm text-[#94A3B8]">
        Initializing VOLTERRA Energy Intelligence...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <AppFilterProvider>
      <AppShell wsConnected={connected}>
        <Routes>
          <Route path="/" element={<OverviewPage latestReadings={latestReadings} />} />
          <Route path="/live" element={<LiveMonitoringPage latestReadings={latestReadings} />} />
          <Route path="/analytics" element={<EnergyAnalyticsPage />} />
          <Route path="/forecasting" element={<ForecastingPage />} />
          <Route path="/anomalies" element={<AnomaliesPage />} />
          <Route path="/efficiency" element={<EfficiencyPage />} />
          <Route path="/devices" element={<DevicesPage />} />
          <Route path="/buildings" element={<BuildingsPage />} />
          <Route path="/alerts" element={<AlertsPage liveAlerts={liveAlerts} />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/datasets" element={<DatasetsPage />} />
          <Route path="/sources" element={<DataSourcesPage />} />
          <Route path="/models" element={<ModelPerformancePage />} />
          <Route path="/grafana" element={<GrafanaPage />} />
          <Route path="/users" element={<UsersPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </AppFilterProvider>
  );
};

export const App: React.FC = () => (
  <BrowserRouter>
    <AuthProvider>
      <AuthenticatedRoutes />
    </AuthProvider>
  </BrowserRouter>
);

export default App;
