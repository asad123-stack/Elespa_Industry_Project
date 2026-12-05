import axios from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  createSession,
  getVehicleDtcHistory,
  getVehicleTelemetrySeries,
} from "./client";

vi.mock("axios", async () => {
  const actual = await vi.importActual<typeof import("axios")>("axios");
  const request = vi.fn();
  const create = vi.fn(() => ({ request }));
  return {
    ...actual,
    default: {
      ...actual.default,
      create,
      isAxiosError: actual.default.isAxiosError,
    },
  };
});

const mockedAxios = vi.mocked(axios);

afterEach(() => {
  vi.clearAllMocks();
});

describe("typed API errors", () => {
  it("converts a 404 response to ApiError", async () => {
    const request = mockedAxios.create().request as ReturnType<typeof vi.fn>;
    request.mockRejectedValueOnce({
      isAxiosError: true,
      response: { status: 404, data: { detail: "Chat session not found" } },
    });

    await expect(
      createSession({ vehicle_id: "vehicle", technician_id: "tech" }),
    ).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      detail: "Chat session not found",
    } satisfies Partial<ApiError>);
  });

  it("converts a 422 response to ApiError", async () => {
    const request = mockedAxios.create().request as ReturnType<typeof vi.fn>;
    request.mockRejectedValueOnce({
      isAxiosError: true,
      response: { status: 422, data: { detail: "Invalid vehicle_id" } },
    });

    await expect(
      createSession({ vehicle_id: "invalid", technician_id: "tech" }),
    ).rejects.toMatchObject({
      name: "ApiError",
      status: 422,
      detail: "Invalid vehicle_id",
    } satisfies Partial<ApiError>);
  });
});

describe("vehicle timeline API", () => {
  it("requests a bucketed telemetry range for the selected vehicle", async () => {
    const request = mockedAxios.create().request as ReturnType<typeof vi.fn>;
    const points = [{
      timestamp: "2026-10-30T12:00:00Z",
      pack_voltage_v: 52.4,
      soc_pct: 90,
      cell_delta_v: 0.04,
      peak_temp_c: 36.2,
      current_a: 12.5,
      rpm: 1200,
    }];
    request.mockResolvedValueOnce({
      data: { vehicle_id: "vehicle/1", metric: null, bucket_seconds: 300, points },
    });

    await expect(getVehicleTelemetrySeries(
      "vehicle/1",
      "2026-10-29T12:00:00Z",
      "2026-10-30T12:00:00Z",
      300,
    )).resolves.toMatchObject({ points });
    expect(request).toHaveBeenCalledWith(expect.objectContaining({
      url: "/vehicles/vehicle%2F1/telemetry",
      params: {
        from: "2026-10-29T12:00:00Z",
        to: "2026-10-30T12:00:00Z",
        bucket: 300,
      },
    }));
  });

  it("combines active and resolved DTC lifecycle records", async () => {
    const request = mockedAxios.create().request as ReturnType<typeof vi.fn>;
    const active = [{ code: "P0A80", active: true }];
    const resolved = [{ code: "B1024", active: false, resolved_at: "2026-10-30T10:00:00Z" }];
    request
      .mockResolvedValueOnce({ data: active })
      .mockResolvedValueOnce({ data: resolved });

    await expect(getVehicleDtcHistory("vehicle-1")).resolves.toEqual([...active, ...resolved]);
    expect(request).toHaveBeenNthCalledWith(1, expect.objectContaining({
      url: "/vehicles/vehicle-1/dtcs",
      params: { status: "active" },
    }));
    expect(request).toHaveBeenNthCalledWith(2, expect.objectContaining({
      url: "/vehicles/vehicle-1/dtcs",
      params: { status: "resolved" },
    }));
  });
});
