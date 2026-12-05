import asyncio
from datetime import datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.models.schemas import TelemetryIngestRequest
from app.services.seed_telemetry import DEFAULT_VEHICLES, fleet_vehicles
from app.models import domain
from app.services.vehicle_pipeline import VehicleEventHub, _component_for_code, dashboard_snapshot


def valid_payload(**overrides):
    payload = {
        "vehicle_id": "123e4567-e89b-12d3-a456-426614174000",
        "vin": "ELESPA2026HEV0001",
        "timestamp": "2026-10-30T06:00:00+05:30",
        "telemetry": {
            "pack_voltage": 52.4,
            "battery_temp_c": 38.6,
            "motor_rpm": 4820,
            "inverter_temp_c": 49.0,
        },
        "health_scores": {
            "battery_health": 92.0,
            "motor_health": 97.0,
            "controller_health": 94.0,
        },
        "predictive_maintenance": {
            "rul_hours": 480.0,
            "failure_prediction": "No elevated risk detected",
        },
        "active_dtcs": [],
    }
    payload.update(overrides)
    return payload


def test_legacy_ingest_payload_remains_valid_and_timestamp_is_utc():
    request = TelemetryIngestRequest.model_validate(valid_payload())

    assert request.seq is None
    assert request.battery is None
    assert request.components == []
    assert request.timestamp == datetime.fromisoformat("2026-10-30T00:30:00+00:00")


def test_extended_battery_cells_validate_units_and_ranges():
    request = TelemetryIngestRequest.model_validate(
        valid_payload(
            battery={
                "pack_voltage_v": 52.4,
                "soc_pct": 94.2,
                "cells": [{"index": 1, "voltage_v": 3.74, "temp_c": 31.0}],
            }
        )
    )

    assert request.battery is not None
    assert request.battery.cells[0].voltage_v == 3.74
    with pytest.raises(ValidationError):
        TelemetryIngestRequest.model_validate(
            valid_payload(battery={"cells": [{"index": 0, "voltage_v": 3.74, "temp_c": 31.0}]})
        )


def test_ingest_rejects_timezone_naive_timestamps_and_out_of_range_soc():
    with pytest.raises(ValidationError, match="UTC offset"):
        TelemetryIngestRequest.model_validate(valid_payload(timestamp="2026-10-30T06:00:00"))
    with pytest.raises(ValidationError):
        TelemetryIngestRequest.model_validate(valid_payload(battery={"soc_pct": 101}))


def test_vehicle_event_hub_isolates_subscribers_and_cleans_up():
    async def verify():
        hub = VehicleEventHub()
        vehicle_a = UUID("123e4567-e89b-12d3-a456-426614174000")
        vehicle_b = UUID("223e4567-e89b-12d3-a456-426614174001")
        queue_a = hub.subscribe(vehicle_a)
        queue_b = hub.subscribe(vehicle_b)

        await hub.publish(vehicle_a, "telemetry", {"vehicle_id": str(vehicle_a)})

        assert (await queue_a.get())[2]["vehicle_id"] == str(vehicle_a)
        assert queue_b.empty()
        hub.unsubscribe(vehicle_a, queue_a)
        hub.unsubscribe(vehicle_b, queue_b)
        assert vehicle_a not in hub._subscribers
        assert vehicle_b not in hub._subscribers

    asyncio.run(verify())


def test_common_dtcs_link_to_the_expected_vehicle_component():
    assert _component_for_code("P0A80", None) == "BAT_MOD_04"
    assert _component_for_code("B1024", None) == "ECU_THROTTLE"
    assert _component_for_code("P1234", "INV_CTRL_01") == "INV_CTRL_01"
    assert _component_for_code("P1234", None) is None


def test_simulator_defaults_to_the_existing_vehicle_and_supports_custom_fleet_size():
    assert fleet_vehicles(3) == DEFAULT_VEHICLES
    extended = fleet_vehicles(5)

    assert len(extended) == 5
    assert len({vehicle_id for vehicle_id, _ in extended}) == 5
    assert all(len(vin) == 17 for _, vin in extended)
    with pytest.raises(ValueError, match="at least one"):
        fleet_vehicles(0)


class FakeQuery:
    def __init__(self, value):
        self.value = value

    def filter(self, *_conditions):
        return self

    def order_by(self, *_ordering):
        return self

    def limit(self, _count):
        return self

    def first(self):
        if isinstance(self.value, list):
            return self.value[0] if self.value else None
        return self.value

    def all(self):
        return self.value if isinstance(self.value, list) else [self.value]


class FakeDashboardDatabase:
    def __init__(self, values):
        self.values = values

    def query(self, model):
        return FakeQuery(self.values[model])


def test_dashboard_snapshot_computes_derived_metrics_and_component_fault_link():
    from datetime import timedelta, timezone

    from uuid import uuid4

    vehicle_id = uuid4()
    now = datetime.now(timezone.utc)
    vehicle = domain.Vehicle(
        vehicle_id=vehicle_id,
        vin="ELESPA2026HEV0001",
        model_name="Elespa HEV",
        manufacture_year=2026,
        powertrain_type="Hybrid",
        revision="REV-3",
        firmware="BMS-2.6.1",
        battery_config="14S8P",
        motor_type="BLDC 1200W FOC",
    )
    state = domain.VehicleState(
        vehicle_id=vehicle_id,
        packets_received=10,
        packets_dropped=1,
        last_seen_at=now,
        first_seen_session_at=now - timedelta(minutes=2),
        ingest_rate_hz=2.0,
        jitter_ms=4.0,
    )
    latest = domain.TelemetryLog(
        vehicle_id=vehicle_id,
        timestamp=now,
        raw_telemetry={
            "data_origin": "simulated",
            "battery": {
                "pack_voltage_v": 52.4,
                "soc_pct": 94.2,
                "cells": [
                    {"index": 1, "voltage_v": 3.70, "temp_c": 31.0, "status": "OK"},
                    {"index": 2, "voltage_v": 3.78, "temp_c": 38.6, "status": "OK"},
                ],
            },
            "drive": {"current_a": 28.4, "rpm": 4820},
            "components": [{"id": "BAT_MOD_04", "temp_c": 58.4, "impedance_mohm": 118}],
        },
    )
    previous = domain.TelemetryLog(
        vehicle_id=vehicle_id,
        timestamp=now - timedelta(seconds=1),
        raw_telemetry={"battery": {"pack_voltage_v": 52.2}},
    )
    dtc = domain.DtcRecord(
        vehicle_id=vehicle_id,
        code="P0A80",
        severity="CRITICAL",
        source="BMS",
        description="Battery module imbalance",
        detail="Module voltage delta exceeded threshold",
        component_id="BAT_MOD_04",
        first_seen=now - timedelta(seconds=30),
        last_seen=now,
        active=True,
    )
    component = domain.VehicleComponent(
        vehicle_id=vehicle_id,
        component_id="BAT_MOD_04",
        name="Battery module 04",
        component_type="Battery",
        thermal_max_c=65.0,
        disassembly_steps=["Isolate power"],
        torque_nm=4.2,
    )
    db = FakeDashboardDatabase({
        domain.Vehicle: vehicle,
        domain.VehicleState: state,
        domain.TelemetryLog: [latest, previous],
        domain.DtcRecord: [dtc],
        domain.VehicleComponent: [component],
    })

    snapshot = dashboard_snapshot(db, vehicle_id)

    assert snapshot is not None
    assert snapshot["data_origin"] == "simulated"
    assert snapshot["link"]["packets_dropped"] == 1
    assert snapshot["battery"]["cell_delta_v"] == pytest.approx(0.08)
    assert snapshot["battery"]["peak_temp_c"] == 38.6
    assert snapshot["battery"]["voltage_trend_v"] == pytest.approx(0.2)
    assert snapshot["dtcs"][0]["component_id"] == "BAT_MOD_04"
    assert snapshot["components"][0]["status"] == "CRITICAL FAULT"
    assert snapshot["components"][0]["fault_code"] == "P0A80"
