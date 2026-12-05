from fastapi import FastAPI, Depends, HTTPException, Security, Query, Request, Header
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security.api_key import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError
import uuid
import os
import logging
import asyncio
import csv
import io
import json
from datetime import datetime, timezone

# Import local files
import app.models.domain as domain
import app.models.schemas as schemas
from app.models.database import get_db
from app.services.conversation import (
    add_message,
    build_conversation_context,
    create_session,
    get_session,
)
from app.services.orchestrator import handle_technician_query
from app.services.vehicle_pipeline import (
    ONLINE_WINDOW,
    dashboard_snapshot,
    event_hub,
    store_telemetry,
)

# Initialize FastAPI application
app = FastAPI(
    title="AI Technician Assistant API",
    description="Backend service for vehicle telemetry interpretation and diognostic RAG workflow.",
    version="0.1.0"
)


@app.exception_handler(OperationalError)
async def database_unavailable_handler(request, exc):
    """Expose database connectivity failures as an actionable service error."""
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "Database unavailable. Verify DATABASE_URL uses the current "
                "Supabase connection or session-pooler URI."
            )
        },
    )

# --- SECURITY SETUP ---
API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)

# In a real environment, load this from .env. For now, we hardcode a test key.
VALID_API_KEYS = {"elespa-test-key-2026"}
env_api_key = os.getenv("API_KEY")
if env_api_key:
    VALID_API_KEYS.add(env_api_key)

def get_api_key(api_key_header: str = Security(api_key_header)):
    if api_key_header and api_key_header in VALID_API_KEYS:
        return api_key_header
    raise HTTPException(status_code=403, detail="Could not validate API credentials")

# Enable CORS (Allow cross-rigin requests during local development)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True, 
    allow_methods=["*"], # Allow GET, POST, OPTIONS, etc.
    allow_headers=["*"]
)
from sqlalchemy import text

@app.get("/health", tags=["Health Check"])
def health_check(
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    try:
        # Pings PostgreSQL to ensure active connectivity
        db.execute(text("SELECT 1"))
        db_status = "healthy"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    return {
        "status": "ok" if db_status == "healthy" else "error",
        "database": db_status,
        "service": "AI Technician Assistant API"
    }

# Telemetry Endpoint

@app.post("/telemetry/ingest", tags=["Telemetry"])
async def ingest_telemetry(
    payload: schemas.TelemetryIngestRequest, 
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key)):
    try:
        new_log, dtc_changed, active_dtcs = store_telemetry(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    snapshot = dashboard_snapshot(db, payload.vehicle_id)
    if snapshot is not None:
        await event_hub.publish(payload.vehicle_id, "telemetry", snapshot)
        if dtc_changed:
            await event_hub.publish(payload.vehicle_id, "dtc", {"dtcs": active_dtcs})
        await event_hub.publish(payload.vehicle_id, "status", {"vehicle": snapshot["vehicle"], "link": snapshot["link"]})
    return {
        "status": "success", 
        "message": "Telemetry snapshot saved.", 
        "log_id": new_log.log_id,
        "vehicle_id": payload.vehicle_id
    }


@app.get("/vehicles", tags=["Vehicles"])
def list_vehicles(
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    vehicles = db.query(domain.Vehicle).order_by(domain.Vehicle.model_name.asc()).all()
    now = datetime.now(timezone.utc)
    results = []
    for vehicle in vehicles:
        state = db.query(domain.VehicleState).filter(domain.VehicleState.vehicle_id == vehicle.vehicle_id).first()
        last_seen = state.last_seen_at if state else None
        results.append(
            {
                "id": str(vehicle.vehicle_id),
                "name": vehicle.model_name,
                "model": vehicle.model_name,
                "revision": vehicle.revision,
                "last_seen": last_seen.isoformat() if last_seen else None,
                "online": bool(last_seen and now - last_seen <= ONLINE_WINDOW),
            }
        )
    return results


@app.get("/vehicles/{vehicle_id}/dashboard", tags=["Vehicles"])
def get_vehicle_dashboard(
    vehicle_id: uuid.UUID,
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    snapshot = dashboard_snapshot(db, vehicle_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    return snapshot


@app.get("/vehicles/{vehicle_id}/telemetry", tags=["Vehicles"])
def get_vehicle_telemetry(
    vehicle_id: uuid.UUID,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    metric: str | None = None,
    bucket: int = Query(default=0, ge=0, le=86400),
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    if db.query(domain.Vehicle.vehicle_id).filter(domain.Vehicle.vehicle_id == vehicle_id).first() is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    query = db.query(domain.TelemetryLog).filter(domain.TelemetryLog.vehicle_id == vehicle_id)
    if from_time:
        query = query.filter(domain.TelemetryLog.timestamp >= from_time)
    if to_time:
        query = query.filter(domain.TelemetryLog.timestamp <= to_time)
    logs = query.order_by(domain.TelemetryLog.timestamp.asc()).all()
    supported = {"pack_voltage_v", "soc_pct", "cell_delta_v", "peak_temp_c", "current_a", "rpm"}
    if metric and metric not in supported:
        raise HTTPException(status_code=422, detail=f"Unsupported metric. Choose one of: {', '.join(sorted(supported))}")
    buckets: dict[int, dict[str, Any]] = {}
    for log in logs:
        raw = log.raw_telemetry
        battery = raw.get("battery") or {}
        drive = raw.get("drive") or {}
        cells = battery.get("cells") or []
        volts = [cell.get("voltage_v") for cell in cells if cell.get("voltage_v") is not None]
        temps = [cell.get("temp_c") for cell in cells if cell.get("temp_c") is not None]
        values = {
            "pack_voltage_v": battery.get("pack_voltage_v", raw.get("pack_voltage")),
            "soc_pct": battery.get("soc_pct"),
            "cell_delta_v": max(volts) - min(volts) if len(volts) > 1 else None,
            "peak_temp_c": max(temps) if temps else battery.get("peak_temp_c", raw.get("battery_temp_c")),
            "current_a": drive.get("current_a"),
            "rpm": drive.get("rpm", raw.get("motor_rpm")),
        }
        ts = log.timestamp
        epoch = int(ts.timestamp())
        key = epoch // bucket * bucket if bucket else epoch
        buckets[key] = {"timestamp": datetime.fromtimestamp(key, timezone.utc).isoformat(), **values}
    points = list(buckets.values())
    return {
        "vehicle_id": str(vehicle_id),
        "metric": metric,
        "bucket_seconds": bucket,
        "points": [
            {"timestamp": point["timestamp"], "value": point.get(metric)}
            if metric else point
            for point in points
        ],
    }


@app.get("/vehicles/{vehicle_id}/dtcs", tags=["Vehicles"])
def get_vehicle_dtcs(
    vehicle_id: uuid.UUID,
    status: str = Query(default="active", pattern="^(active|resolved)$"),
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    if db.query(domain.Vehicle.vehicle_id).filter(domain.Vehicle.vehicle_id == vehicle_id).first() is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    active = status == "active"
    records = (
        db.query(domain.DtcRecord)
        .filter(domain.DtcRecord.vehicle_id == vehicle_id, domain.DtcRecord.active.is_(active))
        .order_by(domain.DtcRecord.first_seen.desc())
        .all()
    )
    return [
        {
            "code": item.code,
            "severity": item.severity,
            "source": item.source,
            "description": item.description,
            "detail": item.detail,
            "component_id": item.component_id,
            "first_seen": item.first_seen.isoformat(),
            "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
            "active": item.active,
        }
        for item in records
    ]


@app.post("/vehicles/{vehicle_id}/dtcs/clear", tags=["Vehicles"])
async def clear_vehicle_dtcs(
    vehicle_id: uuid.UUID,
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    records = (
        db.query(domain.DtcRecord)
        .filter(domain.DtcRecord.vehicle_id == vehicle_id, domain.DtcRecord.active.is_(True))
        .all()
    )
    if not records and db.query(domain.Vehicle.vehicle_id).filter(domain.Vehicle.vehicle_id == vehicle_id).first() is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    cleared_at = datetime.now(timezone.utc)
    for record in records:
        record.active = False
        record.resolved_at = cleared_at
    db.commit()
    event = {"vehicle_id": str(vehicle_id), "cleared": [record.code for record in records], "resolved_at": cleared_at.isoformat()}
    await event_hub.publish(vehicle_id, "dtc", event)
    snapshot = dashboard_snapshot(db, vehicle_id)
    if snapshot is not None:
        await event_hub.publish(vehicle_id, "telemetry", snapshot)
    return {
        "status": "success",
        "cleared": event["cleared"],
        "message": "Stored DTC records were resolved. This does not send a UDS clear command to a real ECU.",
    }


@app.get("/vehicles/{vehicle_id}/export", tags=["Vehicles"])
def export_vehicle_telemetry(
    vehicle_id: uuid.UUID,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    format: str = Query(default="json", pattern="^(csv|json)$"),
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    query = db.query(domain.TelemetryLog).filter(domain.TelemetryLog.vehicle_id == vehicle_id)
    if db.query(domain.Vehicle.vehicle_id).filter(domain.Vehicle.vehicle_id == vehicle_id).first() is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    if from_time:
        query = query.filter(domain.TelemetryLog.timestamp >= from_time)
    if to_time:
        query = query.filter(domain.TelemetryLog.timestamp <= to_time)
    logs = query.order_by(domain.TelemetryLog.timestamp.asc()).all()
    rows = [
        {
            "log_id": str(log.log_id),
            "vehicle_id": str(log.vehicle_id),
            "timestamp": log.timestamp.isoformat(),
            "active_dtcs": log.active_dtcs or [],
            "raw_telemetry": log.raw_telemetry,
        }
        for log in logs
    ]
    if format == "json":
        content = json.dumps(rows, separators=(",", ":"), default=str)
        return StreamingResponse(
            iter([content]),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="vehicle-{vehicle_id}-telemetry.json"'},
        )
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["log_id", "vehicle_id", "timestamp", "active_dtcs", "raw_telemetry"])
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, "active_dtcs": "|".join(row["active_dtcs"]), "raw_telemetry": json.dumps(row["raw_telemetry"], default=str)})
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="vehicle-{vehicle_id}-telemetry.csv"'},
    )


@app.get("/vehicles/{vehicle_id}/stream", tags=["Vehicles"])
async def stream_vehicle_events(
    vehicle_id: uuid.UUID,
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    snapshot = dashboard_snapshot(db, vehicle_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    async def stream():
        queue = event_hub.subscribe(vehicle_id)
        event_id = last_event_id if last_event_id and last_event_id.isdigit() else "0"
        last_sent_at = asyncio.get_running_loop().time()
        previous_online = snapshot["vehicle"]["online"]
        pending: dict[str, tuple[int, str, dict[str, Any]]] = {}
        try:
            yield f"id: {event_id}\nevent: snapshot\ndata: {json.dumps(snapshot, default=str)}\n\n"
            while not await request.is_disconnected():
                try:
                    if not pending:
                        message = await asyncio.wait_for(queue.get(), timeout=1.0)
                        pending[message[1]] = message
                    while not queue.empty():
                        message = queue.get_nowait()
                        pending[message[1]] = message

                    delay = 0.5 - (asyncio.get_running_loop().time() - last_sent_at)
                    if delay > 0:
                        try:
                            message = await asyncio.wait_for(queue.get(), timeout=delay)
                            pending[message[1]] = message
                            while not queue.empty():
                                message = queue.get_nowait()
                                pending[message[1]] = message
                        except asyncio.TimeoutError:
                            pass

                    message_id, event_name, data = min(pending.values(), key=lambda item: item[0])
                    pending.pop(event_name, None)
                    last_sent_at = asyncio.get_running_loop().time()
                    yield f"id: {message_id}\nevent: {event_name}\ndata: {json.dumps(data, default=str)}\n\n"
                    if event_name in {"telemetry", "status"} and isinstance(data.get("vehicle"), dict):
                        previous_online = bool(data["vehicle"].get("online"))
                except asyncio.TimeoutError:
                    latest = dashboard_snapshot(db, vehicle_id)
                    online = bool(latest and latest["vehicle"]["online"])
                    if previous_online and not online and latest is not None:
                        previous_online = False
                        yield f"event: status\ndata: {json.dumps({'vehicle': latest['vehicle'], 'link': latest['link']})}\n\n"
                    if asyncio.get_running_loop().time() - last_sent_at >= 15:
                        yield ": heartbeat\n\n"
                        last_sent_at = asyncio.get_running_loop().time()
        finally:
            event_hub.unsubscribe(vehicle_id, queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@app.get("/telemetry/{vehicle_id}/latest", tags=["Telemetry"])
def get_latest_telemetry(
    vehicle_id: uuid.UUID, 
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key)
):
    # Fetch the most recent telemetry log for the requested vehicle
    latest_log = db.query(domain.TelemetryLog)\
        .filter(domain.TelemetryLog.vehicle_id == vehicle_id)\
        .order_by(domain.TelemetryLog.timestamp.desc())\
        .first()
        
    if not latest_log:
        raise HTTPException(status_code=404, detail="No telemetry records found for this vehicle.")
        
    return {
        "log_id": latest_log.log_id,
        "timestamp": latest_log.timestamp,
        "active_dtcs": latest_log.active_dtcs,
        "health_scores": {
            "battery": latest_log.battery_health_score,
            "motor": latest_log.motor_health_score,
            "controller": latest_log.controller_health_score
        },
        "rul_estimate_hours": latest_log.rul_estimate_hours,
        "raw_telemetry": latest_log.raw_telemetry
    }

# --- CONVERSATION MANAGEMENT ENDPOINTS ---

@app.post("/chat/sessions", tags=["Conversation"])
def create_chat_session(
    payload: schemas.ChatSessionCreate, 
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key)
):
    # 1. Verify the vehicle exists before starting a session
    try:
        vehicle_id = uuid.UUID(payload.vehicle_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="vehicle_id must be a valid UUID") from exc

    vehicle = db.query(domain.Vehicle).filter(domain.Vehicle.vehicle_id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
        
    # 2. Initialize the chat session
    new_session = domain.ChatSession(
        technician_id=payload.technician_id,
        vehicle_id=vehicle_id,
        active_dtc=payload.active_dtc
    )
    
    db.add(new_session)
    db.commit()
    db.refresh(new_session)
    
    return {
        "status": "success",
        "session_id": new_session.session_id,
        "started_at": new_session.started_at,
        "message": "Chat session initialized."
    }

@app.get("/chat/sessions/{session_id}/messages", tags=["Conversation"])
def get_chat_history(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key)
):
    # 1. Verify session exists
    session = db.query(domain.ChatSession).filter(domain.ChatSession.session_id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found.")
        
    # 2. Fetch messages ordered by creation time
    messages = db.query(domain.ChatMessage)\
        .filter(domain.ChatMessage.session_id == session_id)\
        .order_by(domain.ChatMessage.created_at.asc())\
        .all()
        
    return {
        "session_id": session_id,
        "vehicle_id": session.vehicle_id,
        "active_dtc": session.active_dtc,
        "message_count": len(messages),
        "history": [
            {
                "message_id": msg.message_id,
                "sender": msg.sender,
                "content": msg.content,
                "created_at": msg.created_at
            } for msg in messages
        ]
    }

@app.post("/chat/messages", tags=["Conversation"])
def create_chat_message(
    session_id: uuid.UUID,
    payload: schemas.ChatMessage,
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key)
):
    session = db.query(domain.ChatSession).filter(domain.ChatSession.session_id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found.")
        
    new_message = domain.ChatMessage(
        session_id=session_id,
        sender=payload.sender,
        content=payload.content,
        created_at=payload.created_at
    )
    
    db.add(new_message)
    db.commit()
    db.refresh(new_message)
    
    return {
        "status": "success",
        "message_id": new_message.message_id,
        "created_at": new_message.created_at
    }


@app.post(
    "/chat/session",
    response_model=schemas.ChatSessionResponse,
    tags=["Conversation"],
)
def create_conversation_session(
    payload: schemas.ChatSessionCreate,
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    """Create and return a new conversation session."""
    try:
        session = create_session(db, payload.vehicle_id, payload.technician_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="vehicle_id must be a valid UUID") from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return {
        "session_id": session.session_id,
        "vehicle_id": str(session.vehicle_id),
        "technician_id": session.technician_id,
        "created_at": session.started_at,
    }


@app.post(
    "/chat/session/{session_id}/message",
    tags=["Conversation"],
)
def create_conversation_message(
    session_id: uuid.UUID,
    payload: schemas.ChatMessageCreate,
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    """Persist a message in an existing conversation session."""
    if session_id != payload.session_id:
        raise HTTPException(
            status_code=400,
            detail="Payload session_id must match the path session_id",
        )
    if get_session(db, session_id) is None:
        raise HTTPException(status_code=404, detail="Chat session not found")

    message = add_message(db, session_id, payload.role, payload.content)
    context = build_conversation_context(db, session_id, payload.content)
    return {
        "message": {
            "message_id": message.message_id,
            "session_id": message.session_id,
            "role": message.sender,
            "content": message.content,
            "created_at": message.created_at,
        },
        "context": context,
    }


@app.get(
    "/chat/session/{session_id}",
    tags=["Conversation"],
)
def get_conversation_session(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    """Return a conversation session and its messages."""
    session = get_session(db, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Chat session not found")

    return {
        "session_id": session.session_id,
        "vehicle_id": str(session.vehicle_id),
        "technician_id": session.technician_id,
        "created_at": session.started_at,
        "messages": [
            {
                "message_id": message.message_id,
                "session_id": message.session_id,
                "role": message.sender,
                "content": message.content,
                "created_at": message.created_at,
            }
            for message in sorted(session.messages, key=lambda item: item.created_at)
        ],
    }


@app.post("/chat/session/{session_id}/query", tags=["Conversation"])
async def handle_chat_query(
    session_id: uuid.UUID,
    payload: schemas.TechnicianQueryRequest,
    db: Session = Depends(get_db),
    api_key: str = Depends(get_api_key),
):
    """Run the end-to-end technician diagnostic workflow."""
    try:
        return await handle_technician_query(db, session_id, payload.query)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)