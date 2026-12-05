import { useEffect, useMemo, useState } from "react";
import { getVehicleDtcHistory, getVehicleTelemetrySeries } from "../api/client";
import type { VehicleDtcRecord, VehicleTelemetryPoint } from "../types/api";
import { getErrorMessage } from "../components/StatusMessage";
import { TIMELINE_METRICS, timelineDtcTime, type TimelineMetric } from "./vehicleInsights";

interface TelemetryTimelineProps {
  vehicleId: string;
}

const CHART = { left: 62, right: 778, top: 26, bottom: 184 };
const WINDOW_MS = 24 * 60 * 60 * 1000;

function formatValue(value: number, digits: number): string {
  return value.toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function formatTime(value: number): string {
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function TelemetryTimeline({ vehicleId }: TelemetryTimelineProps) {
  const [metric, setMetric] = useState<TimelineMetric>("pack_voltage_v");
  const [points, setPoints] = useState<VehicleTelemetryPoint[]>([]);
  const [dtcs, setDtcs] = useState<VehicleDtcRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    let active = true;
    let pending = false;
    setLoading(true);
    setError("");

    async function refresh() {
      if (pending) return;
      pending = true;
      const end = Date.now();
      const start = end - WINDOW_MS;
      try {
        const [series, dtcRecords] = await Promise.all([
          getVehicleTelemetrySeries(
            vehicleId,
            new Date(start).toISOString(),
            new Date(end).toISOString(),
            300,
          ),
          getVehicleDtcHistory(vehicleId),
        ]);
        if (!active) return;
        setPoints(series.points);
        setDtcs(dtcRecords);
        setNow(end);
        setError("");
      } catch (cause) {
        if (active) setError(getErrorMessage(cause, "Could not load vehicle timeline data."));
      } finally {
        pending = false;
        if (active) setLoading(false);
      }
    }

    void refresh();
    const timer = window.setInterval(() => void refresh(), 15_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [vehicleId]);

  const selectedMetric = TIMELINE_METRICS.find((item) => item.key === metric) ?? TIMELINE_METRICS[0];
  const chartData = useMemo(() => {
    const values = points
      .map((point) => ({ timestamp: Date.parse(point.timestamp), value: point[metric] }))
      .filter((point): point is { timestamp: number; value: number } =>
        Number.isFinite(point.timestamp) && typeof point.value === "number" && Number.isFinite(point.value),
      )
      .sort((left, right) => left.timestamp - right.timestamp);
    if (values.length === 0) return { values, path: "", min: 0, max: 0 };
    const rawMin = Math.min(...values.map((point) => point.value));
    const rawMax = Math.max(...values.map((point) => point.value));
    const padding = rawMax === rawMin ? Math.max(Math.abs(rawMax) * 0.05, 1) : (rawMax - rawMin) * 0.12;
    const min = rawMin - padding;
    const max = rawMax + padding;
    const width = CHART.right - CHART.left;
    const height = CHART.bottom - CHART.top;
    const path = values.map((point, index) => {
      const x = Math.min(
        CHART.right,
        Math.max(CHART.left, CHART.left + ((point.timestamp - (now - WINDOW_MS)) / WINDOW_MS) * width),
      );
      const y = CHART.bottom - ((point.value - min) / (max - min)) * height;
      return `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
    }).join(" ");
    return { values, path, min, max };
  }, [metric, now, points]);

  const dtcMarkers = useMemo(() => dtcs.flatMap((record) => {
    const events = [
      { at: timelineDtcTime(record), kind: "opened" as const },
      ...(record.resolved_at ? [{ at: Date.parse(record.resolved_at), kind: "resolved" as const }] : []),
    ];
    return events
      .filter((event) => Number.isFinite(event.at) && event.at >= now - WINDOW_MS && event.at <= now)
      .map((event) => ({
        ...event,
        record,
        x: CHART.left + ((event.at - (now - WINDOW_MS)) / WINDOW_MS) * (CHART.right - CHART.left),
      }));
  }), [dtcs, now]);
  const recentDtcEvents = useMemo(
    () => [...dtcMarkers].sort((left, right) => right.at - left.at),
    [dtcMarkers],
  );

  const latest = chartData.values[chartData.values.length - 1];
  const startLabel = formatTime(now - WINDOW_MS);
  const endLabel = formatTime(now);

  return (
    <section aria-labelledby="timeline-title" className="dash-card timeline-card">
      <div className="timeline-heading">
        <div>
          <span className="eyebrow">MEASURED HISTORY // LAST 24 HOURS</span>
          <h2 id="timeline-title">Telemetry &amp; fault timeline</h2>
        </div>
        <label className="timeline-metric-select">
          <span>MEASURED SIGNAL</span>
          <select value={metric} onChange={(event) => setMetric(event.target.value as TimelineMetric)}>
            {TIMELINE_METRICS.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
          </select>
        </label>
      </div>

      {error ? <div className="timeline-message is-error" role="status">{error}</div> : null}
      {!error && loading ? <div className="timeline-message" role="status">Loading stored telemetry and DTC history…</div> : null}
      {!error && !loading && chartData.values.length === 0 ? (
        <div className="timeline-message">{recentDtcEvents.length > 0 ? "No recorded values for this signal in the last 24 hours; recorded DTC events are listed below." : "No recorded values or DTC events in the last 24 hours."}</div>
      ) : null}

      {!error && !loading && chartData.values.length > 0 ? (
        <>
          <div className="timeline-summary">
            <div><span className="eyebrow">LATEST RECORDED</span><strong>{formatValue(latest?.value ?? 0, selectedMetric.digits)} <small>{selectedMetric.unit}</small></strong></div>
            <div><span className="eyebrow">SAMPLES SHOWN</span><strong>{chartData.values.length.toLocaleString()}</strong></div>
            <div className="timeline-legend"><span className="legend-signal" />Measured telemetry<span className="legend-dtc" />DTC opened<span className="legend-resolved" />DTC resolved</div>
          </div>
          <div className="timeline-chart-wrap">
            <svg
              aria-label={`${selectedMetric.label} measured over the last 24 hours, with diagnostic trouble code events`}
              className="timeline-chart"
              role="img"
              viewBox="0 0 800 224"
              preserveAspectRatio="none"
            >
              <defs>
                <linearGradient id="timeline-fill" x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0" stopColor="var(--color-primary)" stopOpacity=".22" />
                  <stop offset="1" stopColor="var(--color-primary)" stopOpacity="0" />
                </linearGradient>
              </defs>
              {[0, 1, 2, 3].map((line) => {
                const y = CHART.top + ((CHART.bottom - CHART.top) * line) / 3;
                const value = chartData.max - ((chartData.max - chartData.min) * line) / 3;
                return (
                  <g key={line}>
                    <line className="timeline-grid-line" x1={CHART.left} x2={CHART.right} y1={y} y2={y} />
                    <text className="timeline-axis-label" textAnchor="end" x={CHART.left - 9} y={y + 4}>{formatValue(value, selectedMetric.digits)}</text>
                  </g>
                );
              })}
              {chartData.values.length > 1 ? <path className="timeline-area" d={`${chartData.path} L${CHART.right} ${CHART.bottom} L${CHART.left} ${CHART.bottom} Z`} /> : null}
              {chartData.values.length > 1 ? <path className="timeline-signal" d={chartData.path} /> : null}
              {chartData.values.length === 1 ? (
                <circle className="timeline-single-point" cx={Math.min(CHART.right, Math.max(CHART.left, CHART.left + ((chartData.values[0].timestamp - (now - WINDOW_MS)) / WINDOW_MS) * (CHART.right - CHART.left)))} cy={CHART.bottom - ((chartData.values[0].value - chartData.min) / (chartData.max - chartData.min)) * (CHART.bottom - CHART.top)} r="5">
                  <title>{`${formatValue(chartData.values[0].value, selectedMetric.digits)} ${selectedMetric.unit} · ${new Date(chartData.values[0].timestamp).toLocaleString()}`}</title>
                </circle>
              ) : null}
              {dtcMarkers.map((marker, index) => (
                <g key={`${marker.record.code}-${marker.kind}-${marker.at}-${index}`}>
                  <line
                    className={`dtc-event-line ${marker.kind}`}
                    x1={marker.x}
                    x2={marker.x}
                    y1={CHART.top}
                    y2={CHART.bottom}
                  />
                  <circle
                    className={`dtc-event-point ${marker.kind}`}
                    cx={marker.x}
                    cy={CHART.bottom}
                    r="5"
                  >
                    <title>{`${marker.record.code} ${marker.kind} · ${new Date(marker.at).toLocaleString()}`}</title>
                  </circle>
                </g>
              ))}
              <text className="timeline-axis-label" textAnchor="start" x={CHART.left} y="210">{startLabel}</text>
              <text className="timeline-axis-label" textAnchor="end" x={CHART.right} y="210">{endLabel}</text>
            </svg>
          </div>
          <p className="timeline-footnote">
            Chart values and DTC timestamps come from stored vehicle records. The API groups samples into five-minute buckets; gaps are left visible.
          </p>
        </>
      ) : null}
      {!error && !loading && recentDtcEvents.length > 0 ? (
        <ol aria-label="Recent diagnostic trouble code events" className="timeline-event-list">
          {recentDtcEvents.map((event, index) => (
            <li className={event.kind} key={`${event.record.code}-${event.kind}-${event.at}-${index}`}>
              <span className="timeline-event-dot" />
              <strong>{event.record.code}</strong>
              <span>{event.kind === "opened" ? "DTC opened" : "DTC resolved"}</span>
              <time dateTime={new Date(event.at).toISOString()}>{new Date(event.at).toLocaleString()}</time>
              {event.record.component_id ? <small>{event.record.component_id}</small> : null}
            </li>
          ))}
        </ol>
      ) : null}
    </section>
  );
}
