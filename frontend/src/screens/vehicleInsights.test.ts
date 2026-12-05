import { describe, expect, it } from "vitest";
import type { VehicleDashboard } from "../types/api";
import { getVehicleDataQuality, VEHICLE_ONLINE_WINDOW_MS } from "./vehicleInsights";

function dashboard(overrides: Partial<VehicleDashboard> = {}): VehicleDashboard {
  const now = new Date().toISOString();
  return {
    data_origin: "real",
    vehicle: {
      id: "vehicle-a",
      name: "Elespa HEV",
      model: "Elespa HEV",
      revision: "REV-3",
      vin: "ELESPA2026HEV0001",
      firmware: "BMS-2.6.1",
      battery_config: "14S8P",
      motor_type: "BLDC",
      online: true,
      last_seen: now,
    },
    link: {
      bus_status: "NOMINAL",
      advisories: 0,
      ingest_rate_hz: 2,
      jitter_ms: 0,
      packets_received: 2,
      packets_dropped: 0,
    },
    battery: {
      pack_voltage_v: 52.4,
      voltage_trend_v: null,
      soc_pct: 90,
      cell_delta_v: null,
      peak_temp_c: 34,
      cells: [{ index: 1, voltage_v: 3.74, temp_c: 30, status: "OK" }],
    },
    drive: {
      current_a: 12,
      rpm: 1200,
      pwm_khz: null,
      phase_amplitude_a: null,
      electrical_hz: null,
      sync_status: null,
    },
    dtcs: [],
    components: [],
    session: { started_at: now, elapsed_s: 0 },
    ...overrides,
  };
}

describe("vehicle data quality", () => {
  it("reports present, recent signals as good without inventing thresholds", () => {
    const now = Date.now();
    const result = getVehicleDataQuality(dashboard({
      vehicle: { ...dashboard().vehicle, last_seen: new Date(now).toISOString() },
    }), now);

    expect(result.state).toBe("GOOD");
    expect(result.completeSignalCount).toBe(5);
    expect(result.missingSignals).toEqual([]);
  });

  it("identifies missing telemetry and vehicle-reported alerts", () => {
    const base = dashboard();
    const result = getVehicleDataQuality({
      ...base,
      battery: { ...base.battery, soc_pct: null },
      dtcs: [{
        code: "P0A80",
        severity: "CRITICAL",
        source: "BMS",
        description: "Module imbalance",
        detail: null,
        component_id: "BAT_MOD_04",
        first_seen: new Date().toISOString(),
        active: true,
      }],
      components: [{
        id: "BAT_MOD_04",
        name: "Battery module",
        type: "Battery",
        temp_c: 45,
        thermal_max_c: 65,
        impedance_mohm: 40,
        status: "INSPECT",
        fault_code: "P0A80",
        disassembly_steps: [],
        torque_nm: null,
      }],
    });

    expect(result.state).toBe("ATTENTION");
    expect(result.missingSignals).toContain("State of charge");
    expect(result.reportedDtcCount).toBe(1);
    expect(result.reportedComponentAlerts).toEqual(["BAT_MOD_04: INSPECT"]);
  });

  it("uses the backend online window for stale/offline classification", () => {
    const now = Date.now();
    const vehicle = dashboard().vehicle;
    const result = getVehicleDataQuality({
      ...dashboard(),
      vehicle: {
        ...vehicle,
        online: false,
        last_seen: new Date(now - VEHICLE_ONLINE_WINDOW_MS).toISOString(),
      },
    }, now);

    expect(result.state).toBe("OFFLINE");
    expect(result.lastSeenAgeSeconds).toBe(30);
  });
});
