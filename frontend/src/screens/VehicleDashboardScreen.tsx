import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { clearVehicleDtcs, createSession, exportVehicleTelemetry, getSession, getVehicles, submitQuery } from "../api/client";
import { useVehicleStream } from "../hooks/useVehicleStream";
import { useSession } from "../context/SessionContext";
import { readRecentSessions, rememberSession } from "../context/localStorage";
import type { ChatMessage, TechnicianQueryResponse, VehicleSummary } from "../types/api";
import { getErrorMessage, StatusMessage } from "../components/StatusMessage";
import { MarkdownContent } from "../components/MarkdownContent";
import { getVehicleDataQuality } from "./vehicleInsights";
import { TelemetryTimeline } from "./TelemetryTimeline";
import "./VehicleDashboard.css";

const QUICK_PROMPTS = [
  "What should I inspect first?",
  "Explain the active fault codes",
  "The inverter temperature is high. What should I check?",
];

const HOTSPOT_POSITIONS: Record<string, { left: string; top: string }> = {
  MTR_HUB_R: { left: "21%", top: "76%" },
  SEN_BRAKE_HYD: { left: "80%", top: "76%" },
  BAT_MOD_04: { left: "43%", top: "65%" },
  INV_CTRL_01: { left: "59%", top: "60%" },
  ECU_THROTTLE: { left: "76%", top: "29%" },
};

function formatNumber(value: number | null, digits = 1): string {
  return value === null || !Number.isFinite(value) ? "—" : value.toFixed(digits);
}

function formatDuration(seconds: number): string {
  const hours = Math.floor(seconds / 3600).toString().padStart(2, "0");
  const minutes = Math.floor((seconds % 3600) / 60).toString().padStart(2, "0");
  const secs = (seconds % 60).toString().padStart(2, "0");
  return `${hours}:${minutes}:${secs}`;
}

function makeWave(amplitude: number, phase: number): string {
  const points = Array.from({ length: 49 }, (_, index) => {
    const x = index * 5;
    const y = 30 - Math.sin((index / 48) * Math.PI * 4 + phase) * Math.min(22, amplitude);
    return `${index === 0 ? "M" : "L"}${x} ${y.toFixed(1)}`;
  });
  return points.join(" ");
}

export function VehicleDashboardScreen() {
  const { vehicleId: routeVehicleId } = useParams<{ vehicleId?: string }>();
  const navigate = useNavigate();
  const { sessionId, vehicleId: sessionVehicleId, setCurrentSession } = useSession();
  const [vehicles, setVehicles] = useState<VehicleSummary[]>([]);
  const [vehicleListError, setVehicleListError] = useState("");
  const [selectedId, setSelectedId] = useState(routeVehicleId ?? sessionVehicleId ?? "");
  const [activeSection, setActiveSection] = useState<"overview" | "telemetry" | "vehicle" | "faults" | "assistant">("overview");
  const [activeTab, setActiveTab] = useState<"physical" | "schematic">("physical");
  const [zoom, setZoom] = useState(1);
  const [selectedComponentId, setSelectedComponentId] = useState("");
  const [dashboardError, setDashboardError] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionMessage, setActionMessage] = useState("");
  const [query, setQuery] = useState("");
  const [technicianId, setTechnicianId] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [assistantReply, setAssistantReply] = useState<TechnicianQueryResponse | null>(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [qualityNow, setQualityNow] = useState(Date.now());
  const { dashboard, connection, error } = useVehicleStream(selectedId);

  useEffect(() => {
    let active = true;
    getVehicles()
      .then((items) => {
        if (!active) return;
        setVehicles(items);
        setVehicleListError("");
        const preferred = routeVehicleId ?? sessionVehicleId ?? items[0]?.id ?? "";
        if (preferred) {
          setSelectedId(preferred);
          if (!routeVehicleId) navigate(`/dashboard/${encodeURIComponent(preferred)}`, { replace: true });
        }
      })
      .catch((cause: unknown) => {
        if (active) setVehicleListError(getErrorMessage(cause, "Could not load vehicles."));
      });
    return () => { active = false; };
  }, [navigate, routeVehicleId, sessionVehicleId]);

  useEffect(() => {
    if (routeVehicleId && routeVehicleId !== selectedId) setSelectedId(routeVehicleId);
  }, [routeVehicleId, selectedId]);

  useEffect(() => {
    if (!dashboard?.session.started_at) {
      setElapsedSeconds(0);
      return;
    }
    const started = Date.parse(dashboard.session.started_at);
    const tick = () => setElapsedSeconds(Math.max(0, Math.floor((Date.now() - started) / 1000)));
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [dashboard?.session.started_at]);

  useEffect(() => {
    if (!dashboard) return;
    setQualityNow(Date.now());
    const timer = window.setInterval(() => setQualityNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [dashboard?.vehicle.last_seen]);

  useEffect(() => {
    if (!selectedId || (sessionId && sessionVehicleId === selectedId)) return;
    const savedSession = readRecentSessions().find((item) => item.vehicle_id === selectedId);
    if (savedSession) setCurrentSession(savedSession.session_id, savedSession.vehicle_id);
  }, [selectedId, sessionId, sessionVehicleId, setCurrentSession]);

  useEffect(() => {
    setDashboardError(error);
  }, [error]);

  useEffect(() => {
    if (!selectedId || !sessionId || sessionVehicleId !== selectedId) {
      setMessages([]);
      return;
    }
    let active = true;
    getSession(sessionId).then((session) => {
      if (active) setMessages(session.messages);
    }).catch((cause: unknown) => {
      if (active) setActionError(getErrorMessage(cause, "Could not load the current chat session."));
    });
    return () => { active = false; };
  }, [selectedId, sessionId, sessionVehicleId]);

  const selectedComponent = useMemo(
    () => dashboard?.components.find((item) => item.id === selectedComponentId) ?? null,
    [dashboard?.components, selectedComponentId],
  );
  const dataQuality = useMemo(
    () => dashboard ? getVehicleDataQuality(dashboard, qualityNow) : null,
    [dashboard, qualityNow],
  );
  const waveAmplitude = dashboard?.drive.phase_amplitude_a;
  const wavePath = waveAmplitude === null || waveAmplitude === undefined ? "" : makeWave(Math.min(22, waveAmplitude / 3), 0);
  const secondWavePath = waveAmplitude === null || waveAmplitude === undefined ? "" : makeWave(Math.min(22, waveAmplitude / 3), Math.PI);

  async function handleVehicleChange(nextId: string) {
    setSelectedId(nextId);
    setActiveSection("overview");
    setSelectedComponentId("");
    setActionError("");
    setActionMessage("");
    navigate(nextId ? `/dashboard/${encodeURIComponent(nextId)}` : "/dashboard");
  }

  async function handleClearDtcs() {
    if (!selectedId) return;
    setActionError("");
    setActionMessage("");
    try {
      const result = await clearVehicleDtcs(selectedId);
      setActionMessage(result.message);
    } catch (cause) {
      setActionError(getErrorMessage(cause, "Could not clear the stored DTC records."));
    }
  }

  async function handleExport() {
    if (!selectedId) return;
    setActionError("");
    try {
      const blob = await exportVehicleTelemetry(selectedId);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `vehicle-${selectedId}-telemetry.csv`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setActionError(getErrorMessage(cause, "Could not export telemetry."));
    }
  }

  async function sendMessage(event: FormEvent) {
    event.preventDefault();
    const content = query.trim();
    if (!content || !selectedId || chatBusy) return;
    setChatBusy(true);
    setActionError("");
    try {
      let activeSessionId = sessionId;
      if (!activeSessionId || sessionVehicleId !== selectedId) {
        const session = await createSession({
          technician_id: technicianId.trim(),
          vehicle_id: selectedId,
        });
        activeSessionId = session.session_id;
        rememberSession(session);
        setCurrentSession(activeSessionId, selectedId);
      }
      const result = await submitQuery(activeSessionId, content);
      setAssistantReply(result);
      const session = await getSession(activeSessionId);
      setMessages(session.messages);
      setQuery("");
    } catch (cause) {
      setActionError(getErrorMessage(cause, "The assistant could not complete the query."));
    } finally {
      setChatBusy(false);
    }
  }

  return (
    <section className="vehicle-dashboard">
      <header className="dashboard-heading">
        <div>
          <span className="eyebrow accent">ELESPA AI TECHNICIAN ASSISTANT</span>
          <h1>Live vehicle diagnostics</h1>
          <p>Per-vehicle telemetry, component inspection, and technician support.</p>
        </div>
        <div className="dashboard-controls">
          <label className="vehicle-select">
            <span>ACTIVE VEHICLE</span>
            <select value={selectedId} onChange={(event) => void handleVehicleChange(event.target.value)}>
              <option value="">Select a vehicle</option>
              {vehicles.map((vehicle) => (
                <option key={vehicle.id} value={vehicle.id}>
                  {vehicle.model} {vehicle.revision ? `// ${vehicle.revision}` : ""} — {vehicle.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <Link className="button button-secondary" to="/">Workspace</Link>
        </div>
      </header>

      {vehicleListError && <StatusMessage>{vehicleListError}</StatusMessage>}
      {dashboardError && <StatusMessage>{dashboardError}</StatusMessage>}
      {selectedId && !dashboard && !dashboardError && (
        <div className="dashboard-loading"><span className="loading-spinner" /> Loading vehicle snapshot…</div>
      )}
      {!selectedId && !vehicleListError && (
        <div className="dashboard-empty">
          <h2>No vehicles available</h2>
          <p>Ingest telemetry to register a vehicle and begin a live dashboard.</p>
        </div>
      )}

      {dashboard && (
        <>
          <div className="vehicle-profile">
            <div className="profile-title">
              <span className={`connection-indicator ${dashboard.vehicle.online ? "online" : "offline"}`} />
              <div><strong>{dashboard.vehicle.model} {dashboard.vehicle.revision ?? ""}</strong><span>{dashboard.vehicle.online ? "Online" : "Offline"}</span></div>
            </div>
            {connection !== "live" && <span className={`connection-state ${connection === "offline" ? "offline" : ""}`}>{connection}</span>}
            <details className="vehicle-details">
              <summary>Vehicle details</summary>
              <div><span>VIN</span><strong>{dashboard.vehicle.vin}</strong></div>
              <div><span>Firmware</span><strong>{dashboard.vehicle.firmware ?? "—"}</strong></div>
              <div><span>Bus status</span><strong>{dashboard.link.bus_status}</strong></div>
              <div><span>Data source</span><strong>{dashboard.data_origin === "simulated" ? "Simulated" : dashboard.data_origin === "real" ? "Vehicle" : "Unspecified"}</strong></div>
            </details>
          </div>
          <nav aria-label="Vehicle dashboard sections" className="dashboard-section-nav" role="tablist">
            {([
              ["overview", "Overview"],
              ["telemetry", "Live telemetry"],
              ["vehicle", "Vehicle view"],
              ["faults", "Faults & history"],
              ["assistant", "AI assistant"],
            ] as const).map(([section, label]) => (
              <button
                aria-selected={activeSection === section}
                className={activeSection === section ? "selected" : ""}
                key={section}
                onClick={() => setActiveSection(section)}
                role="tab"
                type="button"
              >
                {label}
                {section === "faults" && dashboard.dtcs.length > 0 && <span className="section-count">{dashboard.dtcs.length}</span>}
              </button>
            ))}
          </nav>
          {activeSection === "overview" && dataQuality && (
            <section aria-label="Vehicle overview" className="overview-panel">
              <div className="overview-heading">
                <div><span className="eyebrow">VEHICLE STATUS</span><h2>At a glance</h2></div>
                <span className={`quality-state ${dataQuality.state.toLowerCase()}`}>{dataQuality.state === "GOOD" ? "All signals present" : dataQuality.state === "OFFLINE" ? "Vehicle offline" : "Check signals"}</span>
              </div>
              <div className="overview-metrics">
                <article><span>Battery charge</span><strong>{dashboard.battery.soc_pct === null ? "—" : `${formatNumber(dashboard.battery.soc_pct)}%`}</strong></article>
                <article><span>Battery voltage</span><strong>{dashboard.battery.pack_voltage_v === null ? "—" : `${formatNumber(dashboard.battery.pack_voltage_v, 1)} V`}</strong></article>
                <article><span>Motor current</span><strong>{dashboard.drive.current_a === null ? "—" : `${formatNumber(dashboard.drive.current_a)} A`}</strong></article>
                <article><span>Active faults</span><strong className={dashboard.dtcs.length ? "has-alert" : ""}>{dashboard.dtcs.length}</strong></article>
              </div>
              {(dashboard.dtcs.length > 0 || dataQuality.missingSignals.length > 0) && (
                <div className="overview-alert">
                  {dashboard.dtcs.length > 0 ? `${dashboard.dtcs.length} active diagnostic ${dashboard.dtcs.length === 1 ? "fault" : "faults"} need review.` : `Missing signals: ${dataQuality.missingSignals.join(", ")}.`}
                  <button type="button" onClick={() => setActiveSection("faults")}>Review faults</button>
                </div>
              )}
            </section>
          )}
          {activeSection === "faults" && dataQuality && (
            <section aria-labelledby="data-quality-title" className={`dash-card data-quality-panel ${dataQuality.state.toLowerCase()}`}>
              <div className="data-quality-heading">
                <div>
                  <span className="eyebrow">DATA QUALITY</span>
                  <h2 id="data-quality-title">Signal check</h2>
                </div>
                <span className={`quality-state ${dataQuality.state.toLowerCase()}`}>{dataQuality.state === "GOOD" ? "Signals present" : dataQuality.state === "OFFLINE" ? "Vehicle offline" : "Review signals"}</span>
              </div>
              <div className="quality-grid">
                <article className="quality-item">
                  <span className="eyebrow">Last update</span>
                  <strong>{dataQuality.lastSeenAgeSeconds === null ? "Unknown" : dataQuality.lastSeenAgeSeconds < 2 ? "Just now" : `${dataQuality.lastSeenAgeSeconds}s ago`}</strong>
                  <small>{dashboard.vehicle.online ? "Latest vehicle sample is within the backend online window." : "Vehicle has not sent a recent sample; displayed readings may be stale."}</small>
                </article>
                <article className="quality-item">
                  <span className="eyebrow">Signals received</span>
                  <strong>{dataQuality.completeSignalCount} / {dataQuality.totalSignalCount}</strong>
                  <small>{dataQuality.missingSignals.length ? `Not reported: ${dataQuality.missingSignals.join(", ")}` : "All tracked dashboard signals are present."}</small>
                </article>
                <article className="quality-item">
                  <span className="eyebrow">Reported alerts</span>
                  <strong>{dataQuality.reportedDtcCount + dataQuality.reportedComponentAlerts.length + dataQuality.reportedCellAlerts}</strong>
                  <small>
                    {dataQuality.reportedDtcCount} active DTCs · {dataQuality.reportedComponentAlerts.length} component statuses · {dataQuality.reportedCellAlerts} cell statuses
                  </small>
                </article>
              </div>
              {(dataQuality.missingSignals.length > 0 || dataQuality.reportedDtcCount > 0 || dataQuality.reportedComponentAlerts.length > 0 || dataQuality.reportedCellAlerts > 0) && (
                <div className="quality-findings">
                  {dataQuality.missingSignals.length > 0 && <span><b>Missing data:</b> {dataQuality.missingSignals.join(", ")}</span>}
                  {dataQuality.reportedDtcCount > 0 && <span><b>Active DTCs:</b> {dashboard.dtcs.filter((dtc) => dtc.active).map((dtc) => `${dtc.code} (${dtc.severity})`).join(", ")}</span>}
                  {dataQuality.reportedComponentAlerts.length > 0 && <span><b>Component reports:</b> {dataQuality.reportedComponentAlerts.join(", ")}</span>}
                  {dataQuality.reportedCellAlerts > 0 && <span><b>Cell reports:</b> {dataQuality.reportedCellAlerts} cells reported a non-normal status.</span>}
                </div>
              )}
              <p className="quality-disclaimer">Based on reported signals; no OEM health thresholds are applied.</p>
            </section>
          )}
          <div className="dashboard-grid" data-section={activeSection}>
            <section className="dashboard-column telemetry-column">
              <div className="dashboard-section-title"><span>Live telemetry</span></div>
              <article className="dash-card">
                <div className="card-title-row">
                  <div><strong>Battery</strong></div>
                  <span className="data-chip">Cell Δ {dashboard.battery.cell_delta_v === null ? "—" : `${formatNumber(dashboard.battery.cell_delta_v, 3)} V`}</span>
                </div>
                <div className="metric-pair">
                  <div className="metric-tile"><span className="eyebrow">Voltage</span><strong className="metric-primary">{formatNumber(dashboard.battery.pack_voltage_v, 2)}</strong><small>V {dashboard.battery.voltage_trend_v === null ? "" : `· ${dashboard.battery.voltage_trend_v >= 0 ? "+" : ""}${formatNumber(dashboard.battery.voltage_trend_v, 2)} V trend`}</small></div>
                  <div className="metric-tile"><span className="eyebrow">Charge</span><strong>{dashboard.battery.soc_pct === null ? "—" : formatNumber(dashboard.battery.soc_pct)}<small>%</small></strong><div className="meter"><i style={{ width: `${Math.min(100, Math.max(0, dashboard.battery.soc_pct ?? 0))}%` }} /></div></div>
                </div>
                <div className="cell-matrix">
                  <div className="cell-matrix-heading"><span className="eyebrow">Cell temperatures</span><strong>{dashboard.battery.peak_temp_c === null ? "—" : `${formatNumber(dashboard.battery.peak_temp_c)}°C peak`}</strong></div>
                  {dashboard.battery.cells.length ? (
                    <div className="cell-strip">
                      {dashboard.battery.cells.map((cell) => <div className={`cell ${(cell.status ?? "unknown").toLowerCase()}`} key={cell.index} title={`${formatNumber(cell.voltage_v, 3)} V // ${formatNumber(cell.temp_c)}°C${cell.status ? ` // ${cell.status}` : ""}`}>C{cell.index}</div>)}
                    </div>
                  ) : <p className="no-data">Cell telemetry not provided.</p>}
                </div>
              </article>
              <article className="dash-card">
                <div className="card-title-row"><div><span className="eyebrow">Motor</span><strong>{dashboard.vehicle.motor_type ?? "Drive system"}</strong></div></div>
                <div className="metric-pair">
                  <div className="metric-tile"><span className="eyebrow">Current</span><strong className="metric-primary">{formatNumber(dashboard.drive.current_a)}</strong><small>A</small></div>
                  <div className="metric-tile"><span className="eyebrow">Speed</span><strong>{dashboard.drive.rpm === null ? "—" : Math.round(dashboard.drive.rpm).toLocaleString()}</strong><small>RPM</small></div>
                </div>
                <div className="oscilloscope">
                  <div className="cell-matrix-heading"><span className="eyebrow">Motor phase</span><strong>{dashboard.drive.pwm_khz === null ? "—" : `${formatNumber(dashboard.drive.pwm_khz)} kHz PWM`}</strong></div>
                  {wavePath ? <svg viewBox="0 0 240 60" preserveAspectRatio="none" aria-label="Reconstructed U and V phase waveform"><path d={wavePath} /><path className="phase-v" d={secondWavePath} /></svg> : <p className="no-data">Phase telemetry not provided.</p>}
                  <small>Electrical frequency: {dashboard.drive.electrical_hz === null ? "—" : `${formatNumber(dashboard.drive.electrical_hz)} Hz`}</small>
                </div>
              </article>
              <article className="dash-card dtc-card">
                <div className="card-title-row"><strong>Active faults</strong><span className="data-chip">{dashboard.dtcs.length}</span></div>
                {dashboard.dtcs.length ? dashboard.dtcs.map((dtc) => (
                  <div className={`dtc-item ${dtc.severity.toLowerCase()}`} key={`${dtc.code}-${dtc.first_seen}`}>
                  <div><strong>{dtc.code} · {dtc.severity}</strong>{dtc.source && <span>{dtc.source}</span>}</div>
                    <p>{dtc.description ?? "Description unavailable."}</p>
                    {dtc.detail && <small>{dtc.detail}</small>}
                  </div>
                )) : <p className="no-data">No active diagnostic trouble codes.</p>}
                <div className="action-row"><button className="button button-secondary" onClick={() => void handleClearDtcs()} type="button" disabled={!dashboard.dtcs.length}>Clear stored DTCs</button><button className="button button-secondary" onClick={() => void handleExport()} type="button">Export log</button></div>
                <small className="muted">DTC clear resolves stored records only; no ECU command is sent.</small>
              </article>
            </section>

            <section className="dashboard-column component-column">
              <h2 className="dashboard-section-title vehicle-view-title">Vehicle view</h2>
              <div className="dashboard-tabs" role="tablist">
                <button className={activeTab === "physical" ? "selected" : ""} onClick={() => setActiveTab("physical")} role="tab" type="button">Scooter view</button>
                <button className={activeTab === "schematic" ? "selected" : ""} onClick={() => setActiveTab("schematic")} role="tab" type="button">Schematic</button>
              </div>
              {activeTab === "physical" ? (
                <article className="dash-card cad-card">
                  <div className="cad-toolbar">
                    <span className="eyebrow">Select a component to inspect</span>
                    <div><button title="Zoom out" onClick={() => setZoom((value) => Math.max(0.7, value - 0.1))} type="button">−</button><button title="Reset zoom" onClick={() => setZoom(1)} type="button">RESET</button><button title="Zoom in" onClick={() => setZoom((value) => Math.min(1.5, value + 0.1))} type="button">+</button></div>
                  </div>
                  {dashboard.components.length ? (
                    <div className="cad-stage">
                      <div className="cad-artwork" style={{ transform: `scale(${zoom})` }}>
                        <img alt="Elespa hybrid scooter, side elevation" className="scooter-illustration" src="/scooter.svg" />
                        {dashboard.components.map((component) => {
                          const position = HOTSPOT_POSITIONS[component.id];
                          return position ? <button className={`hotspot ${component.status.toLowerCase().replace(/ /g, "-")}${selectedComponentId === component.id ? " active" : ""}`} key={component.id} onClick={() => setSelectedComponentId(component.id)} style={position} title={`${component.id}: ${component.status}`} type="button"><i />{component.id}{component.fault_code ? ` [FAULT: ${component.fault_code}]` : ""}</button> : null;
                        })}
                      </div>
                    </div>
                  ) : <div className="empty-cad">No component reference data is available for this vehicle.</div>}
                  <div className="component-list">
                    {dashboard.components.map((component) => <button className={`component-row ${component.status.toLowerCase().replace(/ /g, "-")}`} key={component.id} onClick={() => setSelectedComponentId(component.id)} type="button"><span>{component.id}</span><strong>{component.status}</strong><small>{component.temp_c === null ? "—" : `${formatNumber(component.temp_c)}°C`}</small></button>)}
                  </div>
                  {selectedComponent && <div className="inspector-tray">
                    <span className="eyebrow">{selectedComponent.id}</span>
                    <h3>{selectedComponent.name}</h3>
                    <p>{selectedComponent.type} · {selectedComponent.status}</p>
                    <div className="inspector-metrics"><span>Temperature <b>{selectedComponent.temp_c === null ? "—" : `${formatNumber(selectedComponent.temp_c)}°C`}</b></span><span>Thermal max <b>{selectedComponent.thermal_max_c === null ? "—" : `${formatNumber(selectedComponent.thermal_max_c)}°C`}</b></span><span>Impedance <b>{selectedComponent.impedance_mohm === null ? "—" : `${formatNumber(selectedComponent.impedance_mohm)} mΩ`}</b></span><span>Torque <b>{selectedComponent.torque_nm === null ? "—" : `${formatNumber(selectedComponent.torque_nm)} Nm`}</b></span></div>
                    {selectedComponent.disassembly_steps.length > 0 && <ol>{selectedComponent.disassembly_steps.map((step) => <li key={step}>{step}</li>)}</ol>}
                  </div>}
                  <div className="disabled-actions">
                    {["Run diagnostics", "Run bleed test", "Generate RMA"].map((label) => <button disabled key={label} title="Not connected to a vehicle service backend">{label} · Not connected</button>)}
                  </div>
                </article>
              ) : <article className="dash-card schematic-empty"><span className="eyebrow">LOGICAL SCHEMATIC FLOW</span><h2>No schematic data</h2><p>A logical schematic has not been provided for this vehicle.</p></article>}
            </section>

            <section className="dashboard-column assistant-column">
              <h2 className="dashboard-section-title">AI assistant</h2>
              <article className="dash-card assistant-card">
                <div className="assistant-intro"><span className="assistant-mark">EA</span><div><strong>Diagnostic assistant</strong><small>Ask about current telemetry and known service information.</small></div></div>
                {messages.length > 0 ? <div className="chat-messages">
                  {messages.map((message) => (
                    <div className={`chat-message ${message.role}`} key={message.message_id}>
                      <span>{message.role === "user" ? "TECHNICIAN" : "ASSISTANT"}</span>
                      {message.role === "assistant" ? <MarkdownContent content={message.content} /> : <p>{message.content}</p>}
                    </div>
                  ))}
                </div> : <div className="assistant-empty">Start a conversation using a quick prompt or your own question.</div>}
                {assistantReply?.sources?.length ? <div className="assistant-sources"><strong>SOURCES</strong>{assistantReply.sources.map((source, index) => <span key={index}>{String(source.title ?? source.source ?? `Source ${index + 1}`)}</span>)}</div> : null}
                {assistantReply?.degraded_steps?.length ? <div className="assistant-notice">Some reasoning steps were unavailable: {assistantReply.degraded_steps.join(", ")}</div> : null}
                <div className="quick-prompts">{QUICK_PROMPTS.map((prompt) => <button key={prompt} onClick={() => setQuery(prompt)} type="button">{prompt}</button>)}</div>
                {!sessionId || sessionVehicleId !== selectedId ? <label className="technician-field"><span>TECHNICIAN ID</span><input value={technicianId} onChange={(event) => setTechnicianId(event.target.value)} placeholder="Enter technician ID" required /></label> : null}
                <form className="assistant-form" onSubmit={(event) => void sendMessage(event)}>
                  <textarea aria-label="Message the diagnostic assistant" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Describe the issue or ask a question…" />
                  <button className="button button-primary" type="submit" disabled={chatBusy || !query.trim() || ((!sessionId || sessionVehicleId !== selectedId) && !technicianId.trim())}>{chatBusy ? "Sending…" : "Send"}</button>
                </form>
              </article>
            </section>
          </div>
          {activeSection === "faults" && <TelemetryTimeline vehicleId={selectedId} />}
          {actionError && <StatusMessage>{actionError}</StatusMessage>}
          {actionMessage && <div className="pipeline-notice">{actionMessage}</div>}
          <details className="dashboard-footer">
            <summary>Connection and session details</summary>
            <span>{dashboard.link.packets_received} packets received · {dashboard.link.packets_dropped} dropped</span>
            <span>Ingest {dashboard.link.ingest_rate_hz === null ? "—" : `${formatNumber(dashboard.link.ingest_rate_hz, 2)} Hz`} · Jitter {dashboard.link.jitter_ms === null ? "—" : `${formatNumber(dashboard.link.jitter_ms, 2)} ms`}</span>
            <span>{dashboard.session.started_at ? `Session ${formatDuration(elapsedSeconds)}` : "No active session"}</span>
          </details>
        </>
      )}
    </section>
  );
}
