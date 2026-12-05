# Vehicle telemetry pipeline

## Pipeline

```text
Vehicle / simulator
        |
        | POST /telemetry/ingest (X-API-Key)
        v
Pydantic validation -> telemetry_logs + vehicle_states + dtc_records
        |                         |
        |                         +-> vehicle_components reference data
        v
dashboard aggregation -> per-vehicle event hub -> SSE -> React dashboard
```

The in-process event hub is intended for a single API process. A multi-worker or
multi-instance production deployment needs shared pub/sub (for example Redis).
SSE reconnects receive a current `snapshot`; `Last-Event-ID` is accepted as a
best-effort reconnect hint, but historical events are not replayed.

## Authentication

All `/vehicles` routes, telemetry ingestion, health, and chat endpoints require
`X-API-Key`. The stream uses the same header; do not put API keys in query
strings or URLs.

## Ingest

### `POST /telemetry/ingest`

The original fields remain required and accepted:

```json
{
  "vehicle_id": "123e4567-e89b-12d3-a456-426614174000",
  "vin": "ELESPA2026HEV0001",
  "timestamp": "2026-10-30T06:00:00Z",
  "telemetry": {
    "pack_voltage": 52.4,
    "battery_temp_c": 38.6,
    "motor_rpm": 4820,
    "inverter_temp_c": 49.0
  },
  "health_scores": {
    "battery_health": 92.0,
    "motor_health": 97.0,
    "controller_health": 94.0
  },
  "predictive_maintenance": {
    "rul_hours": 480.0,
    "failure_prediction": "No elevated risk detected"
  },
  "data_origin": "real",
  "active_dtcs": [],
  "seq": 18,
  "battery": {
    "pack_voltage_v": 52.4,
    "soc_pct": 94.2,
    "cells": [
      {"index": 1, "voltage_v": 3.74, "temp_c": 31.0, "status": "OK"}
    ]
  },
  "drive": {
    "current_a": 28.4,
    "rpm": 4820,
    "pwm_khz": 12.4,
    "phase_amplitude_a": 27.3,
    "electrical_hz": 562.3,
    "sync_status": "SYNC SYMMETRIC"
  },
  "components": [
    {"id": "BAT_MOD_04", "temp_c": 38.6, "impedance_mohm": 42.0}
  ],
  "dtc_details": []
}
```

`seq`, profile fields, battery, drive, component readings, and detailed DTC
records are optional. Timestamps must include a timezone and are normalized to
UTC. Cell voltage, state of charge, temperatures, RPM, and related numeric
measurements are range-validated. Sequence gaps are counted per vehicle.
`active_dtcs` continues to accept the legacy list of code strings.

## Vehicle endpoints

| Method | Path | Parameters / behavior |
|---|---|---|
| `GET` | `/vehicles` | Lists registered vehicles with model, revision, latest-seen time, and online status. |
| `GET` | `/vehicles/{vehicle_id}/dashboard` | Single current dashboard snapshot. |
| `GET` | `/vehicles/{vehicle_id}/telemetry` | Optional `from`, `to` (ISO timestamps), `metric`, and `bucket` (seconds; `0` means unbucketed). Metrics: `pack_voltage_v`, `soc_pct`, `cell_delta_v`, `peak_temp_c`, `current_a`, `rpm`. |
| `GET` | `/vehicles/{vehicle_id}/dtcs` | `status=active` (default) or `status=resolved`. |
| `POST` | `/vehicles/{vehicle_id}/dtcs/clear` | Resolves stored active DTCs. **Does not send a UDS clear command to a real ECU.** |
| `GET` | `/vehicles/{vehicle_id}/export` | Optional `from`, `to`, `format=csv|json` (default `json`). |
| `GET` | `/vehicles/{vehicle_id}/stream` | Authenticated Server-Sent Events. Browser clients must send the API key as a header. |

### Dashboard snapshot

The snapshot contains `data_origin` (`real`, `simulated`, or `null`), `vehicle`,
`link`, `battery`, `drive`, `dtcs`, `components`, and `session`. Values with no telemetry are `null`, empty lists,
or explicit unavailable labels in the UI; the client does not fill them with
sample readings. `link.bus_status` is `OFFLINE` when no data has arrived within
30 seconds, `DEGRADED` when online with an active CAN-related B/U DTC, otherwise
`NOMINAL`. The data-rate and jitter fields are computed from server-observed
ingest intervals; both are `null` until enough samples exist.

## Stream event catalog

| Event | Payload |
|---|---|
| `snapshot` | Full dashboard snapshot, sent immediately on connect and on reconnect. |
| `telemetry` | Full latest dashboard snapshot after a committed ingest; browser rendering is throttled to at most 2 updates/second. |
| `dtc` | Active DTC list after ingest, or cleared code list and resolution timestamp after a clear. |
| `status` | Vehicle and link status; emitted on ingest and when the stream detects an online-to-offline transition. |
| `: heartbeat` | SSE comment approximately every 15 seconds when no event is sent. |

Each subscriber is isolated by vehicle ID and uses a bounded queue. If a
consumer falls behind, stale queued updates are discarded. The dashboard
re-synchronizes from a snapshot on reconnect.

## Dashboard health and history panels

The vehicle dashboard includes a data-quality summary and a telemetry/DTC
timeline. The quality summary checks whether core telemetry fields were
reported, uses the backend's 30-second online window for freshness, and shows
DTC/component/cell statuses as reported. It does not infer a battery or motor
fault from undocumented OEM thresholds.

The timeline loads the previous 24 hours from the vehicle telemetry endpoint,
requests five-minute buckets, and refreshes every 15 seconds. The metric picker
selects among pack voltage, state of charge, peak temperature, current, and
RPM. DTC opened and resolved markers use the stored lifecycle timestamps; chart
gaps represent times where no sample was recorded. Empty and request-error
states are shown instead of fabricated history.

## Simulator and data provenance

`python -m app.services.seed_telemetry` sends synthetic data for three vehicles
to the real ingest endpoint. Set `SIMULATOR_VEHICLES` or pass `--vehicles N` to
choose a fleet size. Battery, drive, component, and DTC values are
simulated and tagged `data_origin=simulated`, not production hardware
readings. Real application data is whatever an authenticated telemetry source
submits. The waveform is explicitly reconstructed from submitted phase
amplitude data. Unsupported actions (diagnostics, bleed test, RMA) are disabled;
the schematic tab remains an empty state; GPS and fabricated polling/link
specifications are omitted.

## Production considerations

Use shared pub/sub across API workers, short-lived stream tokens or equivalent
browser-safe authentication, a telemetry retention/rollup policy, and a real
UDS gateway before enabling Clear DTC or Run Diagnostics against a vehicle.

## AI provider configuration

The diagnostic assistant sends grounded chat completions to OpenRouter from
the backend. Copy `.env.example` to `.env`, set `OPENROUTER_API_KEY` there, and
choose an OpenRouter model in `OPENROUTER_MODEL` (default:
`openai/gpt-4o-mini`). Optional tuning variables are
`OPENROUTER_TIMEOUT_SECONDS`, `OPENROUTER_MAX_TOKENS`, and
`OPENROUTER_TEMPERATURE`. The OpenRouter key is never used by the frontend:
`VITE_API_KEY` is a separate key for authenticating requests to this backend.
Do not commit either key or put provider secrets in browser-visible variables.
