import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getLatestTelemetry } from "../api/client";
import { getErrorMessage, StatusMessage } from "../components/StatusMessage";
import { Icon, type IconName } from "../components/Icon";
import type { TelemetrySnapshot } from "../types/api";

const healthSystems: Array<{ name: keyof TelemetrySnapshot["health_scores"]; icon: IconName }> = [
  { name: "battery", icon: "battery_charging_full" },
  { name: "motor", icon: "settings" },
  { name: "controller", icon: "memory" },
];

function displayValue(value: number | null): string {
  return value === null ? "—" : `${value}%`;
}

export function TelemetryScreen() {
  const { vehicleId = "" } = useParams<{ vehicleId: string }>();
  const [telemetry, setTelemetry] = useState<TelemetrySnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [empty, setEmpty] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setEmpty(false);
    setTelemetry(null);
    getLatestTelemetry(vehicleId)
      .then((snapshot) => {
        if (active) setTelemetry(snapshot);
      })
      .catch((cause: unknown) => {
        if (!active) return;
        if (cause instanceof Error && "status" in cause && cause.status === 404) {
          setEmpty(true);
        } else {
          setError(getErrorMessage(cause, "Could not load the latest telemetry."));
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [vehicleId]);

  return (
    <section className="screen-page">
      <div className="page-heading">
        <div>
          <span className="eyebrow accent">TELEMETRY // LATEST SNAPSHOT</span>
          <h1>Vehicle telemetry</h1>
          <p className="vehicle-id-line"><span className="eyebrow">VEHICLE ID</span><code>{vehicleId}</code></p>
        </div>
        <Link className="button button-secondary" to="/">
          <Icon name="arrow_back" />
          Back to workspace
        </Link>
      </div>

      {loading && (
        <div className="panel loading-panel">
          <span className="loading-spinner" />
          <span>Loading latest vehicle telemetry…</span>
        </div>
      )}
      {error && <StatusMessage>{error}</StatusMessage>}
      {empty && (
        <div className="panel empty-state page-empty">
          <Icon name="sensors_off" />
          <h2>No telemetry records</h2>
          <p>No telemetry snapshot was found for this vehicle.</p>
        </div>
      )}
      {telemetry && (
        <>
          <div className="telemetry-meta panel">
            <div>
              <span className="eyebrow">LATEST SNAPSHOT</span>
              <strong>{new Date(telemetry.timestamp).toLocaleString()}</strong>
            </div>
            <span className="count-badge">LOG // {telemetry.log_id}</span>
          </div>
          <div className="telemetry-grid">
            {healthSystems.map(({ name, icon }) => {
              const score = telemetry.health_scores[name];
              return (
                <article className="panel metric-card" key={name}>
                  <div className="metric-heading">
                    <span className="eyebrow">{name.toUpperCase()} HEALTH</span>
                    <Icon name={icon} />
                  </div>
                  <strong className="metric-value">{displayValue(score)}</strong>
                  <div aria-label={`${name} health ${displayValue(score)}`} className="metric-track">
                    {score !== null && <span style={{ width: `${Math.min(100, Math.max(0, score))}%` }} />}
                  </div>
                </article>
              );
            })}
            <article className="panel metric-card dtc-card">
              <div className="metric-heading">
                <span className="eyebrow">ACTIVE DTCS</span>
                <Icon name="warning" />
              </div>
              <strong className="metric-value">{telemetry.active_dtcs?.length ?? 0}</strong>
              {telemetry.active_dtcs?.length ? (
                <ul className="dtc-list">{telemetry.active_dtcs.map((dtc, index) => <li key={`${dtc}-${index}`}>{dtc}</li>)}</ul>
              ) : <span className="metric-caption">No active codes reported</span>}
            </article>
            <article className="panel metric-card rul-card">
              <div className="metric-heading">
                <span className="eyebrow">RUL ESTIMATE</span>
                <Icon name="hourglass_bottom" />
              </div>
              <strong className="metric-value">{telemetry.rul_estimate_hours === null ? "—" : telemetry.rul_estimate_hours}</strong>
              <span className="metric-caption">{telemetry.rul_estimate_hours === null ? "No estimate available" : "hours"}</span>
            </article>
          </div>
          <details className="panel raw-telemetry">
            <summary>
              <span>
                <span className="eyebrow">RAW TELEMETRY</span>
                <strong>Snapshot payload</strong>
              </span>
              <Icon name="keyboard_arrow_down" />
            </summary>
            <pre>{JSON.stringify(telemetry.raw_telemetry, null, 2)}</pre>
          </details>
        </>
      )}
    </section>
  );
}
