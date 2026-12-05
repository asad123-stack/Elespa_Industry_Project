import { useEffect, useState } from "react";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { getVehicleDashboard, getVehicleStreamConfig } from "../api/client";
import type { VehicleDashboard } from "../types/api";

export type VehicleConnectionState = "connecting" | "live" | "reconnecting" | "offline";

class FatalStreamError extends Error {}

export function useVehicleStream(vehicleId: string) {
  const [dashboard, setDashboard] = useState<VehicleDashboard | null>(null);
  const [connection, setConnection] = useState<VehicleConnectionState>("connecting");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!vehicleId) {
      setDashboard(null);
      setConnection("offline");
      return;
    }

    const controller = new AbortController();
    let retryDelay = 1000;
    setDashboard(null);
    setConnection("connecting");
    setError("");

    async function connect() {
      try {
        const initial = await getVehicleDashboard(vehicleId);
        if (controller.signal.aborted) return;
        setDashboard(initial);
        setConnection(initial.vehicle.online ? "live" : "offline");
        const { apiBaseUrl, apiKey } = getVehicleStreamConfig();
        const base = apiBaseUrl.replace(/\/$/, "");
        const url = `${base}/vehicles/${encodeURIComponent(vehicleId)}/stream`;

        await fetchEventSource(url, {
          headers: { "X-API-Key": apiKey },
          signal: controller.signal,
          openWhenHidden: true,
          async onopen(response) {
            if (response.ok && response.headers.get("content-type")?.includes("text/event-stream")) {
              retryDelay = 1000;
              return;
            }
            const detail = await response.text();
            if (response.status >= 400 && response.status < 500) {
              throw new FatalStreamError(detail || `Stream request failed (${response.status})`);
            }
            throw new Error(detail || `Stream request failed (${response.status})`);
          },
          onmessage(message) {
            if (!message.data) return;
            try {
              const payload = JSON.parse(message.data) as Partial<VehicleDashboard> & {
                vehicle_id?: string;
                cleared?: string[];
                dtcs?: VehicleDashboard["dtcs"];
              };
              if (message.event === "snapshot" || message.event === "telemetry") {
                const next = payload as VehicleDashboard;
                setDashboard(next);
                setConnection(next.vehicle.online ? "live" : "offline");
                setError("");
              } else if (message.event === "dtc") {
                if (payload.dtcs) {
                  setDashboard((current) => current ? { ...current, dtcs: payload.dtcs ?? [] } : current);
                } else {
                  void getVehicleDashboard(vehicleId).then(setDashboard).catch((cause: unknown) => {
                    setError(cause instanceof Error ? cause.message : String(cause));
                  });
                }
              } else if (message.event === "status" && payload.vehicle && payload.link) {
                setDashboard((current) => current
                  ? { ...current, vehicle: { ...current.vehicle, ...payload.vehicle }, link: { ...current.link, ...payload.link } }
                  : current);
                setConnection(payload.vehicle.online ? "live" : "offline");
              }
            } catch (cause) {
              setError(cause instanceof Error ? cause.message : "The telemetry stream sent invalid data.");
            }
          },
          onerror(cause) {
            if (cause instanceof FatalStreamError) throw cause;
            setConnection("reconnecting");
            retryDelay = Math.min(retryDelay * 2, 30_000);
            return retryDelay;
          },
          onclose() {
            setConnection("reconnecting");
            throw new Error("The telemetry stream closed; reconnecting.");
          },
        });
      } catch (cause) {
        if (controller.signal.aborted) return;
        setConnection("offline");
        setError(cause instanceof Error ? cause.message : String(cause));
      }
    }

    void connect();
    return () => controller.abort();
  }, [vehicleId]);

  return { dashboard, connection, error };
}
