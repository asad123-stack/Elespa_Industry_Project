import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { HomeScreen } from "./screens/HomeScreen";
import { SessionScreen } from "./screens/SessionScreen";
import { HistoryScreen } from "./screens/HistoryScreen";
import { TelemetryScreen } from "./screens/TelemetryScreen";
import { VehicleDashboardScreen } from "./screens/VehicleDashboardScreen";
import { ErrorBoundary } from "./components/ErrorBoundary";

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<ErrorBoundary><HomeScreen /></ErrorBoundary>} />
        <Route path="/session/:id" element={<ErrorBoundary><SessionScreen /></ErrorBoundary>} />
        <Route path="/history" element={<ErrorBoundary><HistoryScreen /></ErrorBoundary>} />
        <Route path="/telemetry/:vehicleId" element={<ErrorBoundary><TelemetryScreen /></ErrorBoundary>} />
        <Route path="/dashboard/:vehicleId?" element={<ErrorBoundary><VehicleDashboardScreen /></ErrorBoundary>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
