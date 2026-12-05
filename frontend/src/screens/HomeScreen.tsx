import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { createSession } from "../api/client";
import { readRecentSessions, rememberSession } from "../context/localStorage";
import { useSession } from "../context/SessionContext";
import type { ChatSession } from "../types/api";
import { getErrorMessage, StatusMessage } from "../components/StatusMessage";
import { Icon } from "../components/Icon";

export function HomeScreen() {
  const navigate = useNavigate();
  const { setCurrentSession } = useSession();
  const [vehicleId, setVehicleId] = useState("123e4567-e89b-12d3-a456-426614174000");
  const [technicianId, setTechnicianId] = useState("TECH-001");
  const [recent, setRecent] = useState<ChatSession[]>(readRecentSessions);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const session = await createSession({
        vehicle_id: vehicleId.trim(),
        technician_id: technicianId.trim(),
      });
      rememberSession(session);
      setRecent([session, ...recent.filter((item) => item.session_id !== session.session_id)]);
      setCurrentSession(session.session_id, session.vehicle_id);
      navigate(`/session/${session.session_id}`);
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not create a diagnostic session."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="screen-page">
      <div className="page-heading">
        <div>
          <span className="eyebrow accent">WORKSHOP COMMAND CONSOLE</span>
          <h1>Start diagnostic session</h1>
          <p>Connect a technician to a vehicle and begin a guided diagnostic conversation.</p>
        </div>
        <Icon className="heading-mark" name="electric_moped" />
      </div>

      <div className="content-grid start-grid">
        <section className="panel form-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">NEW WORK ORDER</span>
              <h2>Session details</h2>
            </div>
            <Icon className="panel-icon" name="settings_input_component" />
          </div>
          <p className="panel-description">Use the vehicle identifier associated with ingested telemetry.</p>
          <form className="session-form" onSubmit={submit}>
            <label className="field">
              <span>VEHICLE ID</span>
              <input
                autoComplete="off"
                required
                value={vehicleId}
                onChange={(event) => setVehicleId(event.target.value)}
                placeholder="123e4567-e89b-12d3-a456-426614174000"
              />
              <small>Vehicle UUID or VIN used by the telemetry service.</small>
            </label>
            <label className="field">
              <span>TECHNICIAN ID</span>
              <input
                autoComplete="off"
                required
                value={technicianId}
                onChange={(event) => setTechnicianId(event.target.value)}
                placeholder="TECH-001"
              />
              <small>Your assigned technician identifier.</small>
            </label>
            {error && <StatusMessage>{error}</StatusMessage>}
            <button className="button button-primary button-wide" disabled={submitting} type="submit">
              <Icon className={submitting ? "is-spinning" : ""} name={submitting ? "progress_activity" : "play_arrow"} />
              {submitting ? "INITIALIZING SESSION…" : "START NEW SESSION"}
            </button>
          </form>
        </section>

        <section className="panel recent-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">SAVED LOCALLY</span>
              <h2>Recent sessions</h2>
            </div>
            <span className="count-badge">{recent.length.toString().padStart(2, "0")}</span>
          </div>
          {recent.length === 0 ? (
            <div className="empty-state compact-empty">
              <Icon name="inbox" />
              <p>No saved sessions yet.</p>
              <span>Your sessions will appear here after you start one.</span>
            </div>
          ) : (
            <div className="recent-list">
              {recent.slice(0, 5).map((session) => (
                <button
                  className="recent-session"
                  key={session.session_id}
                  onClick={() => {
                    setCurrentSession(session.session_id, session.vehicle_id);
                    navigate(`/session/${session.session_id}`);
                  }}
                  type="button"
                >
                  <Icon className="recent-icon" name="two_wheeler" />
                  <span className="recent-details">
                    <strong>{session.vehicle_id}</strong>
                    <span>{session.technician_id} <i>//</i> {new Date(session.created_at).toLocaleString()}</span>
                  </span>
                  <Icon className="recent-arrow" name="arrow_forward" />
                </button>
              ))}
            </div>
          )}
        </section>
      </div>
    </section>
  );
}
