# Frontend API Guide

This guide is based on the route handlers in `main.py` and the Pydantic
schemas in `app/models/schemas.py`.

## Important: captured examples

The referenced `docs/api_reference.md` is not present in this checkout. The
API server was also not reachable while this guide was prepared. Therefore no
UUIDs, timestamps, database values, retrieved sources, or generated diagnostic
text are fabricated here. `audit.py` is the repository's capture script; run
it against a running API to regenerate `docs/api_reference.md` and replace
the **Captured example** sections below with its real JSON output.

## Authentication and validation

Every route except `GET /health` depends on the `X-API-Key` header. The
currently accepted development key is `elespa-test-key-2026`; an `API_KEY`
environment value is accepted as well.

FastAPI returns `422 Unprocessable Entity` when a path, query, or JSON value
does not satisfy the declared type/schema. These validation responses have
the standard FastAPI shape:

```json
{
  "detail": [
    {
      "loc": ["body", "field"],
      "msg": "validation error",
      "type": "..."
    }
  ]
}
```

The exact `msg` and `type` depend on the invalid value. This is a response
shape, not a captured runtime example.

## Health

### `GET /health` — check API and database health

**Request body:** none.

**Response (`200`):** the handler returns:

```json
{
  "status": "ok",
  "database": "healthy",
  "service": "AI Technician Assistant API"
}
```

When the database ping fails, the same endpoint still returns `200`, but
`status` is `"error"` and `database` is `"unhealthy: <database error>"`.
`service` remains unchanged.

**Other status codes:** `500` can be produced by an unhandled dependency or
application failure before the handler returns. No explicit non-200 response
is raised by the handler.

## Telemetry

### `POST /telemetry/ingest` — save a vehicle telemetry snapshot

**Request body:**

| Field | Required | Type |
|---|---:|---|
| `vehicle_id` | yes | UUID |
| `vin` | yes | string, exactly 17 characters |
| `timestamp` | yes | ISO-8601 datetime |
| `telemetry.pack_voltage` | yes | number |
| `telemetry.battery_temp_c` | yes | number |
| `telemetry.motor_rpm` | yes | integer |
| `telemetry.inverter_temp_c` | yes | number |
| `health_scores.battery_health` | yes | number |
| `health_scores.motor_health` | yes | number |
| `health_scores.controller_health` | yes | number |
| `predictive_maintenance.rul_hours` | yes | number |
| `predictive_maintenance.failure_prediction` | yes | string |
| `active_dtcs` | no | array of strings; defaults to `[]` |

If the vehicle does not exist, the handler creates a synthetic vehicle before
storing the log.

**Response (`200`):**

```json
{
  "status": "success",
  "message": "Telemetry snapshot saved.",
  "log_id": "<captured log UUID>",
  "vehicle_id": "<captured vehicle UUID>"
}
```

The values marked as captured placeholders are intentionally not invented;
the repository's missing capture file must supply the real values.

**Other status codes:**

- `403` — `X-API-Key` is missing or invalid.
- `422` — malformed UUID/datetime, VIN not exactly 17 characters, or a
  missing/invalid required nested field.
- `500` — database or persistence failure not converted to an HTTP error.

### `GET /telemetry/{vehicle_id}/latest` — return the newest telemetry snapshot

**Path fields:** `vehicle_id` is required and must be a UUID. Request body:
none.

**Response (`200`):**

```json
{
  "log_id": "<captured log UUID>",
  "timestamp": "<captured ISO-8601 datetime>",
  "active_dtcs": ["<captured DTC>"],
  "health_scores": {
    "battery": "<captured value>",
    "motor": "<captured value>",
    "controller": "<captured value>"
  },
  "rul_estimate_hours": "<captured value>",
  "raw_telemetry": "<captured telemetry object>"
}
```

`active_dtcs` is returned from the stored log and may be `null` if the
database value is null. `raw_telemetry` is the original telemetry object.
`rul_estimate_hours` and health scores may also be `null` when the stored
snapshot has no value.

**Other status codes:**

- `403` — missing or invalid `X-API-Key`.
- `404` — no telemetry record exists for the UUID:
  `{"detail":"No telemetry records found for this vehicle."}`.
- `422` — `vehicle_id` is not a valid UUID.
- `500` — database failure.

## Conversation sessions

There are two session-creation routes in the code. They are not aliases:
`/chat/sessions` stores `active_dtc`, while `/chat/session` uses the newer
conversation service and response model.

### `POST /chat/sessions` — initialize a diagnostic session

**Request body:**

| Field | Required | Type |
|---|---:|---|
| `technician_id` | yes | string |
| `vehicle_id` | yes | string parsed as UUID by the handler |
| `active_dtc` | no | string or `null`; defaults to `null` |

**Response (`200`):**

```json
{
  "status": "success",
  "session_id": "<captured session UUID>",
  "started_at": "<captured ISO-8601 datetime>",
  "message": "Chat session initialized."
}
```

**Other status codes:**

- `403` — missing or invalid `X-API-Key`.
- `404` — the parsed vehicle UUID does not exist:
  `{"detail":"Vehicle not found."}`.
- `422` — `vehicle_id` is not a valid UUID, or body validation fails.
- `500` — database failure.

### `GET /chat/sessions/{session_id}/messages` — return legacy session history

**Path fields:** `session_id` is required and must be a UUID. Request body:
none.

**Response (`200`):**

```json
{
  "session_id": "<captured session UUID>",
  "vehicle_id": "<captured vehicle UUID>",
  "active_dtc": "<captured DTC or null>",
  "message_count": 0,
  "history": [
    {
      "message_id": "<captured message UUID>",
      "sender": "technician",
      "content": "<captured message>",
      "created_at": "<captured ISO-8601 datetime>"
    }
  ]
}
```

`history` is an empty array for a valid session with no messages;
`message_count` is its length.

**Other status codes:**

- `403` — missing or invalid `X-API-Key`.
- `404` — session does not exist:
  `{"detail":"Chat session not found."}`.
- `422` — invalid `session_id`.
- `500` — database failure.

### `POST /chat/messages` — persist a legacy session message

`session_id` is a required **query parameter**, not a body field.

**Request:**

```text
POST /chat/messages?session_id=<session UUID>
```

Body:

| Field | Required | Type |
|---|---:|---|
| `sender` | yes | `"technician"` or `"assistant"` |
| `content` | yes | string |
| `created_at` | no | ISO-8601 datetime; defaults to current UTC time |

**Response (`200`):**

```json
{
  "status": "success",
  "message_id": "<captured message UUID>",
  "created_at": "<captured ISO-8601 datetime>"
}
```

**Other status codes:**

- `403` — missing or invalid `X-API-Key`.
- `404` — session does not exist:
  `{"detail":"Chat session not found."}`.
- `422` — missing/invalid query UUID or invalid body, including an invalid
  `sender`.
- `500` — database failure.

### `POST /chat/session` — create a conversation session

**Request body:**

| Field | Required | Type |
|---|---:|---|
| `technician_id` | yes | string |
| `vehicle_id` | yes | string containing a UUID |
| `active_dtc` | no | accepted by the shared schema but ignored by this handler |

**Response (`200`):**

```json
{
  "session_id": "<captured session UUID>",
  "vehicle_id": "<captured vehicle UUID as a string>",
  "technician_id": "<captured technician ID>",
  "created_at": "<captured ISO-8601 datetime>"
}
```

**Other status codes:**

- `403` — missing or invalid `X-API-Key`.
- `422` — `vehicle_id` cannot be parsed as a UUID. The handler returns
  `{"detail":"vehicle_id must be a valid UUID"}`; body validation errors also
  return `422`.
- `500` — database failure.

### `POST /chat/session/{session_id}/message` — persist one conversation message

**Path fields:** `session_id` is required and must be a UUID.

**Request body:**

| Field | Required | Type |
|---|---:|---|
| `session_id` | yes | UUID; must equal the path value |
| `role` | yes | `"user"` or `"assistant"` |
| `content` | yes | string |

**Response (`200`):**

```json
{
  "message": {
    "message_id": "<captured message UUID>",
    "session_id": "<captured session UUID>",
    "role": "user",
    "content": "<captured message>",
    "created_at": "<captured ISO-8601 datetime>"
  },
  "context": {
    "session_id": "<captured session UUID>",
    "history": [],
    "current_query": "<captured message>"
  }
}
```

`context.history` contains up to the ten newest prior messages, returned in
chronological order. It is `[]` on the first message in a session. The just
posted message is not included in that prior-history list.

**Other status codes:**

- `400` — body `session_id` differs from the path:
  `{"detail":"Payload session_id must match the path session_id"}`.
- `403` — missing or invalid `X-API-Key`.
- `404` — session does not exist:
  `{"detail":"Chat session not found"}`.
- `422` — invalid UUID or body validation failure.
- `500` — database failure.

### `GET /chat/session/{session_id}` — return a session and all messages

**Path fields:** `session_id` is required and must be a UUID. Request body:
none.

**Response (`200`):**

```json
{
  "session_id": "<captured session UUID>",
  "vehicle_id": "<captured vehicle UUID as a string>",
  "technician_id": "<captured technician ID>",
  "created_at": "<captured ISO-8601 datetime>",
  "messages": [
    {
      "message_id": "<captured message UUID>",
      "session_id": "<captured session UUID>",
      "role": "user",
      "content": "<captured message>",
      "created_at": "<captured ISO-8601 datetime>"
    }
  ]
}
```

`messages` is always present. It is `[]` when the session has no messages,
and is sorted by `created_at` ascending.

**Other status codes:**

- `403` — missing or invalid `X-API-Key`.
- `404` — session does not exist:
  `{"detail":"Chat session not found"}`.
- `422` — invalid `session_id`.
- `500` — database failure.

## Diagnostic query

### `POST /chat/session/{session_id}/query` — run the end-to-end diagnostic workflow

**Path fields:** `session_id` is required and must be a UUID.

**Request body:**

| Field | Required | Type |
|---|---:|---|
| `query` | yes | string |

The handler reads `session_id` from the path; there is no `session_id` body
field for this route.

**Response (`200`):**

```json
{
  "session_id": "<captured session UUID>",
  "response": "<captured diagnostic response>",
  "sources": [
    "<captured retrieval metadata object>"
  ],
  "degraded_steps": []
}
```

`response` is the generated technician-facing answer. `sources` contains the
metadata objects returned by retrieval; it is `[]` when retrieval returns no
documents or retrieval is degraded. `degraded_steps` is always returned:

- `[]` means no workflow step reported degradation.
- `"telemetry"` means the latest telemetry lookup failed; the workflow
  continued with an empty telemetry snapshot.
- `"retrieval"` means vector/BM25 retrieval failed.
- `"context_assembly"` means context construction failed and fell back to the
  query text.
- `"response_generation"` means generation failed and the fallback response
  was returned.
- `"retrieval_reasoning_generation_timeout"` means the configured diagnostic
  pipeline timeout was reached.
- `"retrieval_reasoning_generation"` means that pipeline failed for another
  exception.
- `"conversation_persistence"` means saving the user or assistant message
  failed after processing.

Multiple values can be present. `sources` and `degraded_steps` are not
omitted; an empty array is meaningful.

**Other status codes:**

- `403` — missing or invalid `X-API-Key`.
- `404` — session does not exist, or no telemetry record exists for the
  session's vehicle:
  `{"detail":"Chat session not found"}` or
  `{"detail":"No telemetry record found for this vehicle"}`.
- `422` — invalid `session_id` or missing/invalid `query`.
- `500` — an unhandled database/application failure outside the workflow's
  graceful degradation paths.

### Recommended loading pattern

This endpoint is a synchronous HTTP request even though the handler is
`async`. Retrieval, reasoning, and generation can take several seconds, and
the diagnostic pipeline has a configured timeout. It does not return a job ID,
stream partial results, or expose a separate status endpoint.

For the chat UI:

1. Disable the send control for the active turn, append the user's message
   optimistically, and show an assistant loading state.
2. Send one `POST /chat/session/{id}/query` request with a client timeout of
   at least 120 seconds. Do not poll by repeatedly posting the same query:
   each request runs the workflow and persists another user/assistant turn.
3. Keep the loading state until the single request resolves. On `200`, render
   `response`, optionally show `sources`, and inspect `degraded_steps` to
   label a degraded answer rather than treating it as a transport failure.
4. On timeout or a network failure, show retry UI and require an explicit
   retry; do not automatically replay without warning because the server may
   already have persisted the turn.
5. Re-enable input after success or failure. Use `GET /chat/session/{id}` to
   refresh authoritative history when the UI reconnects or needs recovery.

## Captured examples to restore

`audit.py` captures real responses for:

- `POST /chat/session`
- `POST /chat/session/{id}/message`
- `GET /chat/session/{id}`
- `POST /chat/session/{id}/query`

It does not currently capture the telemetry routes, legacy plural session
routes, or `GET /health` response body. Because `docs/api_reference.md` is
missing from this checkout, those examples cannot be reproduced without
running the application against its configured database and telemetry data.
