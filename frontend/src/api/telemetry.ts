import { apiClient } from "./client";
import type { TelemetrySnapshot } from "../types/api";

export async function getLatestTelemetry(
  vehicleId: string,
): Promise<TelemetrySnapshot> {
  const response = await apiClient.get<TelemetrySnapshot>(
    `/telemetry/${vehicleId}/latest`,
  );
  return response.data;
}
