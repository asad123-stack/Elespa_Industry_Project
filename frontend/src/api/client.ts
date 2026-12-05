import axios, {
  AxiosError,
  type AxiosInstance,
  type AxiosRequestConfig,
} from "axios";
import type {
  ApiErrorPayload,
  ChatMessageCreate,
  ChatMessageCreateResponse,
  ChatSession,
  ChatSessionCreate,
  ChatSessionWithMessages,
  TechnicianQueryResponse,
  TelemetrySnapshot,
  VehicleDtcRecord,
  VehicleDashboard,
  VehicleSummary,
  VehicleTelemetryPoint,
} from "../types/api";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "/";
const apiKey = import.meta.env.VITE_API_KEY ?? "";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : `API request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export class TimeoutError extends Error {
  constructor(message = "The API request timed out") {
    super(message);
    this.name = "TimeoutError";
  }
}

export class NetworkError extends Error {
  constructor(message = "The API could not be reached") {
    super(message);
    this.name = "NetworkError";
  }
}

export const apiClient = axios.create({
  baseURL: apiBaseUrl,
  timeout: 120_000,
  headers: {
    "Content-Type": "application/json",
    "X-API-Key": apiKey,
  },
});

function getDetail(error: AxiosError<ApiErrorPayload>): unknown {
  return error.response?.data?.detail ?? error.response?.statusText ?? error.message;
}

function toApiError(error: unknown): Error {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error : new Error(String(error));
  }

  if (error.code === "ECONNABORTED" || error.code === "ETIMEDOUT") {
    return new TimeoutError();
  }

  if (!error.response) {
    return new NetworkError(error.message);
  }

  return new ApiError(error.response.status, getDetail(error));
}

async function request<T>(
  config: AxiosRequestConfig,
  client: AxiosInstance = apiClient,
): Promise<T> {
  try {
    const response = await client.request<T>(config);
    return response.data;
  } catch (error) {
    throw toApiError(error);
  }
}

export function createSession(payload: ChatSessionCreate): Promise<ChatSession> {
  return request<ChatSession>({
    method: "POST",
    url: "/chat/session",
    data: payload,
  });
}

export function getSession(sessionId: string): Promise<ChatSessionWithMessages> {
  return request<ChatSessionWithMessages>({
    method: "GET",
    url: `/chat/session/${sessionId}`,
  });
}

export function addMessage(
  sessionId: string,
  payload: ChatMessageCreate,
): Promise<ChatMessageCreateResponse> {
  return request<ChatMessageCreateResponse>({
    method: "POST",
    url: `/chat/session/${sessionId}/message`,
    data: payload,
  });
}

export function submitQuery(
  sessionId: string,
  query: string,
): Promise<TechnicianQueryResponse> {
  return request<TechnicianQueryResponse>({
    method: "POST",
    url: `/chat/session/${sessionId}/query`,
    data: { query },
  });
}

export function getLatestTelemetry(
  vehicleId: string,
): Promise<TelemetrySnapshot> {
  return request<TelemetrySnapshot>({
    method: "GET",
    url: `/telemetry/${vehicleId}/latest`,
  });
}

export function getVehicles(): Promise<VehicleSummary[]> {
  return request<VehicleSummary[]>({ method: "GET", url: "/vehicles" });
}

export function getVehicleDashboard(vehicleId: string): Promise<VehicleDashboard> {
  return request<VehicleDashboard>({
    method: "GET",
    url: `/vehicles/${encodeURIComponent(vehicleId)}/dashboard`,
  });
}

export function clearVehicleDtcs(vehicleId: string): Promise<{ status: string; cleared: string[]; message: string }> {
  return request({
    method: "POST",
    url: `/vehicles/${encodeURIComponent(vehicleId)}/dtcs/clear`,
  });
}

export function exportVehicleTelemetry(vehicleId: string): Promise<Blob> {
  return request<Blob>({
    method: "GET",
    url: `/vehicles/${encodeURIComponent(vehicleId)}/export`,
    params: { format: "csv" },
    responseType: "blob",
  });
}

export function getVehicleTelemetrySeries(
  vehicleId: string,
  from: string,
  to: string,
  bucket = 300,
): Promise<{ vehicle_id: string; metric: null; bucket_seconds: number; points: VehicleTelemetryPoint[] }> {
  return request<{ vehicle_id: string; metric: null; bucket_seconds: number; points: VehicleTelemetryPoint[] }>({
    method: "GET",
    url: `/vehicles/${encodeURIComponent(vehicleId)}/telemetry`,
    params: { from, to, bucket },
  });
}

export async function getVehicleDtcHistory(vehicleId: string): Promise<VehicleDtcRecord[]> {
  const [active, resolved] = await Promise.all([
    request<VehicleDtcRecord[]>({
      method: "GET",
      url: `/vehicles/${encodeURIComponent(vehicleId)}/dtcs`,
      params: { status: "active" },
    }),
    request<VehicleDtcRecord[]>({
      method: "GET",
      url: `/vehicles/${encodeURIComponent(vehicleId)}/dtcs`,
      params: { status: "resolved" },
    }),
  ]);
  return [...active, ...resolved];
}

export function getVehicleStreamConfig() {
  return { apiBaseUrl, apiKey };
}
