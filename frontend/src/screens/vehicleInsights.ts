import type { VehicleDashboard, VehicleDtcRecord } from "../types/api";

export const VEHICLE_ONLINE_WINDOW_MS = 30_000;

const REQUIRED_SIGNALS = [
  ["Pack voltage", (dashboard: VehicleDashboard) => dashboard.battery.pack_voltage_v],
  ["State of charge", (dashboard: VehicleDashboard) => dashboard.battery.soc_pct],
  ["Battery temperature", (dashboard: VehicleDashboard) => dashboard.battery.peak_temp_c],
  ["Motor current", (dashboard: VehicleDashboard) => dashboard.drive.current_a],
  ["Motor speed", (dashboard: VehicleDashboard) => dashboard.drive.rpm],
] as const;

const REPORTED_ALERT_STATUSES = new Set(["critical fault", "inspect", "warning", "fault"]);
const NORMAL_REPORTED_STATUSES = new Set(["ok", "nominal", "normal"]);

export interface VehicleDataQuality {
  state: "GOOD" | "ATTENTION" | "OFFLINE";
  lastSeenAgeSeconds: number | null;
  completeSignalCount: number;
  totalSignalCount: number;
  missingSignals: string[];
  reportedDtcCount: number;
  reportedComponentAlerts: string[];
  reportedCellAlerts: number;
}

export function getVehicleDataQuality(
  dashboard: VehicleDashboard,
  now = Date.now(),
): VehicleDataQuality {
  const lastSeenMs = dashboard.vehicle.last_seen
    ? Date.parse(dashboard.vehicle.last_seen)
    : Number.NaN;
  const lastSeenAgeSeconds = Number.isFinite(lastSeenMs)
    ? Math.max(0, Math.floor((now - lastSeenMs) / 1000))
    : null;
  const missingSignals = REQUIRED_SIGNALS
    .filter(([, read]) => read(dashboard) === null || read(dashboard) === undefined)
    .map(([name]) => name);
  const reportedComponentAlerts = dashboard.components
    .filter((component) => REPORTED_ALERT_STATUSES.has(component.status.trim().toLowerCase()))
    .map((component) => `${component.id}: ${component.status}`);
  const reportedCellAlerts = dashboard.battery.cells.filter((cell) => {
    const status = cell.status?.trim().toLowerCase();
    return status !== undefined && status.length > 0 && !NORMAL_REPORTED_STATUSES.has(status);
  }).length;
  const isOffline = !dashboard.vehicle.online
    || lastSeenAgeSeconds === null
    || lastSeenAgeSeconds >= VEHICLE_ONLINE_WINDOW_MS / 1000;
  const hasAttention = missingSignals.length > 0
    || dashboard.dtcs.some((dtc) => dtc.active)
    || reportedComponentAlerts.length > 0
    || reportedCellAlerts > 0;

  return {
    state: isOffline ? "OFFLINE" : hasAttention ? "ATTENTION" : "GOOD",
    lastSeenAgeSeconds,
    completeSignalCount: REQUIRED_SIGNALS.length - missingSignals.length,
    totalSignalCount: REQUIRED_SIGNALS.length,
    missingSignals,
    reportedDtcCount: dashboard.dtcs.filter((dtc) => dtc.active).length,
    reportedComponentAlerts,
    reportedCellAlerts,
  };
}

export type TimelineMetric = "pack_voltage_v" | "soc_pct" | "peak_temp_c" | "current_a" | "rpm";

export const TIMELINE_METRICS: Array<{
  key: TimelineMetric;
  label: string;
  unit: string;
  digits: number;
}> = [
  { key: "pack_voltage_v", label: "Pack voltage", unit: "V", digits: 2 },
  { key: "soc_pct", label: "State of charge", unit: "%", digits: 1 },
  { key: "peak_temp_c", label: "Peak temperature", unit: "°C", digits: 1 },
  { key: "current_a", label: "Motor current", unit: "A", digits: 1 },
  { key: "rpm", label: "Motor speed", unit: "RPM", digits: 0 },
];

export function timelineDtcTime(record: VehicleDtcRecord): number {
  return Date.parse(record.first_seen);
}
