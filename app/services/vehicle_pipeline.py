"""Vehicle telemetry aggregation and in-process live event distribution."""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import domain, schemas


ONLINE_WINDOW = timedelta(seconds=30)


class VehicleEventHub:
    """Per-vehicle, bounded pub/sub queues; replaceable with a shared broker."""

    def __init__(self) -> None:
        self._subscribers: dict[UUID, set[asyncio.Queue[tuple[int, str, dict[str, Any]]]]] = {}
        self._event_id = 0

    def subscribe(self, vehicle_id: UUID) -> asyncio.Queue[tuple[int, str, dict[str, Any]]]:
        queue: asyncio.Queue[tuple[int, str, dict[str, Any]]] = asyncio.Queue(maxsize=4)
        self._subscribers.setdefault(vehicle_id, set()).add(queue)
        return queue

    def unsubscribe(self, vehicle_id: UUID, queue: asyncio.Queue[tuple[int, str, dict[str, Any]]]) -> None:
        subscribers = self._subscribers.get(vehicle_id)
        if subscribers is None:
            return
        subscribers.discard(queue)
        if not subscribers:
            self._subscribers.pop(vehicle_id, None)

    async def publish(self, vehicle_id: UUID, event: str, data: dict[str, Any]) -> None:
        self._event_id += 1
        message = (self._event_id, event, data)
        for queue in tuple(self._subscribers.get(vehicle_id, ())):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            queue.put_nowait(message)


event_hub = VehicleEventHub()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _component_for_code(code: str, provided: str | None) -> str | None:
    if provided:
        return provided
    return {
        "P0A80": "BAT_MOD_04",
        "P0A7F": "BAT_MOD_04",
        "B1024": "ECU_THROTTLE",
    }.get(code)


def _severity_for_code(code: str) -> str:
    return {
        "P0A80": "CRITICAL",
        "P0A7F": "WARNING",
        "B1024": "WARNING",
    }.get(code.upper(), "ADVISORY")


def record_dtc_lifecycle(
    db: Session,
    vehicle_id: UUID,
    codes: list[str],
    details: list[schemas.DtcTelemetry],
    observed_at: datetime,
) -> list[dict[str, Any]]:
    metadata = {item.code: item for item in details}
    existing = (
        db.query(domain.DtcRecord)
        .filter(domain.DtcRecord.vehicle_id == vehicle_id, domain.DtcRecord.active.is_(True))
        .all()
    )
    existing_by_code = {item.code: item for item in existing}
    active_by_code: dict[str, domain.DtcRecord] = {}
    for code in codes:
        detail = metadata.get(code)
        record = existing_by_code.pop(code, None)
        if record is None:
            record = domain.DtcRecord(vehicle_id=vehicle_id, code=code, first_seen=observed_at)
            db.add(record)
        active_by_code[code] = record
        record.active = True
        record.last_seen = observed_at
        record.resolved_at = None
        record.severity = detail.severity if detail else _severity_for_code(code)
        record.source = detail.source if detail else None
        record.description = detail.description if detail else None
        record.detail = detail.detail if detail else None
        record.component_id = _component_for_code(code, detail.component_id if detail else None)
    for record in existing_by_code.values():
        record.active = False
        record.resolved_at = observed_at
    return [
        {
            "code": code,
            "severity": metadata[code].severity if code in metadata else _severity_for_code(code),
            "source": metadata[code].source if code in metadata else None,
            "description": metadata[code].description if code in metadata else None,
            "detail": metadata[code].detail if code in metadata else None,
            "component_id": _component_for_code(code, metadata[code].component_id if code in metadata else None),
            "first_seen": active_by_code[code].first_seen.isoformat(),
            "active": True,
        }
        for code in codes
    ]


def store_telemetry(
    db: Session, payload: schemas.TelemetryIngestRequest
) -> tuple[domain.TelemetryLog, bool, list[dict[str, Any]]]:
    vehicle = db.query(domain.Vehicle).filter(domain.Vehicle.vehicle_id == payload.vehicle_id).first()
    if vehicle is None:
        vehicle = domain.Vehicle(
            vehicle_id=payload.vehicle_id,
            vin=payload.vin,
            model_name=payload.model or "Elespa HEV",
            manufacture_year=2026,
            powertrain_type="Hybrid Electric",
        )
        db.add(vehicle)
        db.flush()
    elif vehicle.vin != payload.vin:
        raise ValueError("VIN does not match the registered vehicle")

    vehicle.model_name = payload.model or vehicle.model_name
    vehicle.revision = payload.revision or vehicle.revision
    vehicle.firmware = payload.firmware or vehicle.firmware
    vehicle.battery_config = payload.battery_config or vehicle.battery_config
    vehicle.motor_type = payload.motor_type or vehicle.motor_type

    now = _utcnow()
    state = db.query(domain.VehicleState).filter(domain.VehicleState.vehicle_id == vehicle.vehicle_id).first()
    if state is None:
        state = domain.VehicleState(vehicle_id=vehicle.vehicle_id)
        db.add(state)
        db.flush()
    previous_last_seen = state.last_seen_at
    interval_s = max(0.0, (now - previous_last_seen).total_seconds()) if previous_last_seen else None
    state.packets_received += 1
    if payload.seq is not None and state.last_sequence is not None and payload.seq > state.last_sequence + 1:
        state.packets_dropped += payload.seq - state.last_sequence - 1
    if payload.seq is not None:
        state.last_sequence = max(payload.seq, state.last_sequence or 0)
    state.last_seen_at = now
    if state.first_seen_session_at is None:
        state.first_seen_session_at = now
    if interval_s and interval_s > 0:
        state.ingest_rate_hz = 1.0 / interval_s
        if state.previous_interval_s is not None:
            state.jitter_ms = abs(interval_s - state.previous_interval_s) * 1000
        state.previous_interval_s = interval_s

    telemetry = payload.telemetry.model_dump()
    battery = payload.battery.model_dump(exclude_none=True) if payload.battery else {}
    drive = payload.drive.model_dump(exclude_none=True) if payload.drive else {}
    if battery.get("pack_voltage_v") is None:
        battery["pack_voltage_v"] = telemetry.get("pack_voltage")
    if not battery.get("cells") and telemetry.get("battery_temp_c") is not None:
        battery["peak_temp_c"] = telemetry["battery_temp_c"]
    raw_telemetry = {
        **telemetry,
        "battery": battery,
        "drive": drive,
        "components": [item.model_dump(exclude_none=True) for item in payload.components],
        "seq": payload.seq,
        "data_origin": payload.data_origin,
    }

    # Keep static component data per vehicle while telemetry remains in the log.
    for reading in payload.components:
        component = (
            db.query(domain.VehicleComponent)
            .filter(
                domain.VehicleComponent.vehicle_id == vehicle.vehicle_id,
                domain.VehicleComponent.component_id == reading.id,
            )
            .first()
        )
        if component is None:
            db.add(
                domain.VehicleComponent(
                    vehicle_id=vehicle.vehicle_id,
                    component_id=reading.id,
                    name=reading.id,
                    component_type="Unconfigured",
                    disassembly_steps=[],
                )
            )

    codes = sorted(set(payload.active_dtcs) | {item.code for item in payload.dtc_details})
    previous_active_codes = {
        record.code
        for record in db.query(domain.DtcRecord.code).filter(
            domain.DtcRecord.vehicle_id == vehicle.vehicle_id,
            domain.DtcRecord.active.is_(True),
        )
    }
    active_codes = record_dtc_lifecycle(db, vehicle.vehicle_id, codes, payload.dtc_details, payload.timestamp)
    dtc_changed = previous_active_codes != set(codes)
    log = domain.TelemetryLog(
        vehicle_id=vehicle.vehicle_id,
        timestamp=payload.timestamp,
        active_dtcs=codes,
        battery_health_score=payload.health_scores.battery_health,
        motor_health_score=payload.health_scores.motor_health,
        controller_health_score=payload.health_scores.controller_health,
        rul_estimate_hours=payload.predictive_maintenance.rul_hours,
        raw_telemetry=raw_telemetry,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log, dtc_changed, active_codes


def dashboard_snapshot(db: Session, vehicle_id: UUID) -> dict[str, Any] | None:
    vehicle = db.query(domain.Vehicle).filter(domain.Vehicle.vehicle_id == vehicle_id).first()
    if vehicle is None:
        return None
    state = db.query(domain.VehicleState).filter(domain.VehicleState.vehicle_id == vehicle_id).first()
    logs = (
        db.query(domain.TelemetryLog)
        .filter(domain.TelemetryLog.vehicle_id == vehicle_id)
        .order_by(domain.TelemetryLog.timestamp.desc())
        .limit(2)
        .all()
    )
    latest = logs[0] if logs else None
    raw = latest.raw_telemetry if latest else {}
    battery_raw = raw.get("battery") or {}
    drive_raw = raw.get("drive") or {}
    cells = battery_raw.get("cells") or []
    voltages = [float(cell["voltage_v"]) for cell in cells if cell.get("voltage_v") is not None]
    temps = [float(cell["temp_c"]) for cell in cells if cell.get("temp_c") is not None]
    peak_temp = max(temps) if temps else battery_raw.get("peak_temp_c", raw.get("battery_temp_c"))
    cell_delta = max(voltages) - min(voltages) if len(voltages) > 1 else None
    pack_voltage = battery_raw.get("pack_voltage_v", raw.get("pack_voltage"))
    previous_voltage = None
    if len(logs) > 1:
        previous_raw = logs[1].raw_telemetry
        previous_voltage = (previous_raw.get("battery") or {}).get(
            "pack_voltage_v", previous_raw.get("pack_voltage")
        )
    voltage_trend = pack_voltage - previous_voltage if pack_voltage is not None and previous_voltage is not None else None
    now = _utcnow()
    last_seen = state.last_seen_at if state else None
    online = bool(last_seen and now - last_seen <= ONLINE_WINDOW)
    active_dtcs = (
        db.query(domain.DtcRecord)
        .filter(domain.DtcRecord.vehicle_id == vehicle_id, domain.DtcRecord.active.is_(True))
        .order_by(domain.DtcRecord.first_seen.asc())
        .all()
    )
    has_can_fault = any(record.code.startswith(("B", "U")) for record in active_dtcs)
    bus_status = "OFFLINE" if not online else "DEGRADED" if has_can_fault else "NOMINAL"
    readings = {item.get("id"): item for item in raw.get("components", [])}
    components = []
    for reference in (
        db.query(domain.VehicleComponent)
        .filter(domain.VehicleComponent.vehicle_id == vehicle_id)
        .order_by(domain.VehicleComponent.component_id.asc())
        .all()
    ):
        reading = readings.get(reference.component_id, {})
        linked_dtc = next((dtc for dtc in active_dtcs if dtc.component_id == reference.component_id), None)
        temp = reading.get("temp_c")
        status = "CRITICAL FAULT" if linked_dtc and linked_dtc.severity == "CRITICAL" else (
            "INSPECT" if linked_dtc or (temp is not None and reference.thermal_max_c and temp >= reference.thermal_max_c)
            else reading.get("status", "NO DATA")
        )
        components.append(
            {
                "id": reference.component_id,
                "name": reference.name,
                "type": reference.component_type,
                "temp_c": temp,
                "thermal_max_c": reference.thermal_max_c,
                "impedance_mohm": reading.get("impedance_mohm"),
                "status": status,
                "fault_code": linked_dtc.code if linked_dtc else None,
                "disassembly_steps": reference.disassembly_steps or [],
                "torque_nm": reference.torque_nm,
            }
        )
    dtcs = [
        {
            "code": record.code,
            "severity": record.severity,
            "source": record.source,
            "description": record.description,
            "detail": record.detail,
            "component_id": record.component_id,
            "first_seen": record.first_seen.isoformat(),
            "active": True,
        }
        for record in active_dtcs
    ]
    return {
        "data_origin": raw.get("data_origin"),
        "vehicle": {
            "id": str(vehicle.vehicle_id),
            "name": vehicle.model_name,
            "model": vehicle.model_name,
            "revision": vehicle.revision,
            "vin": vehicle.vin,
            "firmware": vehicle.firmware,
            "battery_config": vehicle.battery_config,
            "motor_type": vehicle.motor_type,
            "online": online,
            "last_seen": last_seen.isoformat() if last_seen else None,
        },
        "link": {
            "bus_status": bus_status,
            "advisories": sum(dtc.severity in {"WARNING", "ADVISORY"} for dtc in active_dtcs),
            "ingest_rate_hz": state.ingest_rate_hz if state else None,
            "jitter_ms": state.jitter_ms if state else None,
            "packets_received": state.packets_received if state else 0,
            "packets_dropped": state.packets_dropped if state else 0,
        },
        "battery": {
            "pack_voltage_v": pack_voltage,
            "voltage_trend_v": voltage_trend,
            "soc_pct": battery_raw.get("soc_pct"),
            "cell_delta_v": cell_delta,
            "peak_temp_c": peak_temp,
            "cells": cells,
        },
        "drive": {
            "current_a": drive_raw.get("current_a"),
            "rpm": drive_raw.get("rpm", raw.get("motor_rpm")),
            "pwm_khz": drive_raw.get("pwm_khz"),
            "phase_amplitude_a": drive_raw.get("phase_amplitude_a"),
            "electrical_hz": drive_raw.get("electrical_hz"),
            "sync_status": drive_raw.get("sync_status"),
        },
        "dtcs": dtcs,
        "components": components,
        "session": {
            "started_at": state.first_seen_session_at.isoformat() if state and state.first_seen_session_at else None,
            "elapsed_s": max(0, int((now - state.first_seen_session_at).total_seconds()))
            if state and state.first_seen_session_at else 0,
        },
    }
