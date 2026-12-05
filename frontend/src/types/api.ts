export interface ChatSessionCreate {
  technician_id: string;
  vehicle_id: string;
}

export interface ChatSession {
  session_id: string;
  vehicle_id: string;
  technician_id: string;
  created_at: string;
}

export interface ChatMessage {
  message_id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface ChatSessionWithMessages extends ChatSession {
  messages: ChatMessage[];
}

export interface ChatMessageCreate {
  session_id: string;
  role: ChatMessage["role"];
  content: string;
}

export interface ConversationHistoryMessage {
  role: ChatMessage["role"];
  content: string;
}

export interface ConversationContext {
  session_id: string;
  history: ConversationHistoryMessage[];
  current_query: string;
}

export interface ChatMessageCreateResponse {
  message: ChatMessage;
  context: ConversationContext;
}

export interface TechnicianQueryRequest {
  query: string;
}

export interface TechnicianQueryResponse {
  session_id: string;
  response: string;
  sources: Array<Record<string, unknown>>;
  degraded_steps: string[];
}

export interface HealthScores {
  battery: number | null;
  motor: number | null;
  controller: number | null;
}

export interface TelemetrySnapshot {
  log_id: string;
  timestamp: string;
  active_dtcs: string[] | null;
  health_scores: HealthScores;
  rul_estimate_hours: number | null;
  raw_telemetry: Record<string, unknown>;
}

export interface VehicleSummary {
  id: string;
  name: string;
  model: string;
  revision: string | null;
  last_seen: string | null;
  online: boolean;
}

export interface VehicleTelemetryPoint {
  timestamp: string;
  pack_voltage_v: number | null;
  soc_pct: number | null;
  cell_delta_v: number | null;
  peak_temp_c: number | null;
  current_a: number | null;
  rpm: number | null;
}

export interface VehicleDtcRecord {
  code: string;
  severity: "CRITICAL" | "WARNING" | "ADVISORY";
  source: string | null;
  description: string | null;
  detail: string | null;
  component_id: string | null;
  first_seen: string;
  resolved_at: string | null;
  active: boolean;
}

export interface VehicleDashboard {
  data_origin: "real" | "simulated" | null;
  vehicle: {
    id: string;
    name: string;
    model: string;
    revision: string | null;
    vin: string;
    firmware: string | null;
    battery_config: string | null;
    motor_type: string | null;
    online: boolean;
    last_seen: string | null;
  };
  link: {
    bus_status: "NOMINAL" | "DEGRADED" | "OFFLINE";
    advisories: number;
    ingest_rate_hz: number | null;
    jitter_ms: number | null;
    packets_received: number;
    packets_dropped: number;
  };
  battery: {
    pack_voltage_v: number | null;
    voltage_trend_v: number | null;
    soc_pct: number | null;
    cell_delta_v: number | null;
    peak_temp_c: number | null;
    cells: Array<{ index: number; voltage_v: number; temp_c: number; status?: string | null }>;
  };
  drive: {
    current_a: number | null;
    rpm: number | null;
    pwm_khz: number | null;
    phase_amplitude_a: number | null;
    electrical_hz: number | null;
    sync_status: string | null;
  };
  dtcs: Array<{
    code: string;
    severity: "CRITICAL" | "WARNING" | "ADVISORY";
    source: string | null;
    description: string | null;
    detail: string | null;
    component_id: string | null;
    first_seen: string;
    active: boolean;
  }>;
  components: Array<{
    id: string;
    name: string;
    type: string;
    temp_c: number | null;
    thermal_max_c: number | null;
    impedance_mohm: number | null;
    status: string;
    fault_code: string | null;
    disassembly_steps: string[];
    torque_nm: number | null;
  }>;
  session: { started_at: string | null; elapsed_s: number };
}

export interface ApiErrorPayload {
  detail?: string | Record<string, unknown> | Array<unknown>;
}
