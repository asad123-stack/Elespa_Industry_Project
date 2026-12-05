"""Publish correlated synthetic telemetry for a small test fleet."""

import argparse
import math
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import requests


API_URL = os.getenv("TELEMETRY_API_URL", "http://127.0.0.1:8000/telemetry/ingest")
API_KEY = os.getenv("API_KEY", "elespa-test-key-2026")
DEFAULT_VEHICLES = [
    ("123e4567-e89b-12d3-a456-426614174000", "ELESPA2026HEV0001"),
    ("223e4567-e89b-12d3-a456-426614174001", "ELESPA2026HEV0002"),
    ("323e4567-e89b-12d3-a456-426614174002", "ELESPA2026HEV0003"),
]
HEADERS = {"X-API-Key": API_KEY, "Content-Type": "application/json"}
DEFAULT_VEHICLE_COUNT = 3
COMPONENTS = [
    ("MTR_HUB_R", "Rear motor hub", "Motor", 105.0, 3.2),
    ("SEN_BRAKE_HYD", "Hydraulic brake sensor", "Sensor", 85.0, 2.0),
    ("BAT_MOD_04", "Battery module 04", "Battery", 65.0, 4.2),
    ("INV_CTRL_01", "Inverter controller", "Controller", 90.0, 3.8),
    ("ECU_THROTTLE", "Throttle ECU", "ECU", 80.0, 2.5),
]


def _component_readings(vehicle_index: int, elapsed: float, fault: bool) -> list[dict[str, Any]]:
    readings = []
    for index, (component_id, _, _, _, _) in enumerate(COMPONENTS):
        baseline = (37, 28, 33, 41, 32)[index]
        temp = baseline + 2.5 * math.sin(elapsed / 22 + vehicle_index + index / 2)
        if fault and component_id == "BAT_MOD_04":
            temp += 20
        readings.append(
            {
                "id": component_id,
                "temp_c": round(temp, 1),
                "impedance_mohm": round((42 + index * 6) * (1.35 if fault and index == 2 else 1.0), 1),
                "status": "INSPECT" if fault and index == 2 else "NOMINAL",
            }
        )
    return readings


def generate_mock_payload(
    vehicle_id: str,
    vin: str,
    vehicle_index: int,
    seq: int,
    started_at: float,
) -> dict[str, Any]:
    elapsed = time.monotonic() - started_at
    phase = elapsed / 35 + vehicle_index * 0.9
    soc = max(15.0, 96 - elapsed / 1800 - vehicle_index * 1.8)
    pack_voltage = 48.5 + soc * 0.065 + 0.18 * math.sin(phase)
    current = max(0, 19 + 10 * math.sin(phase * 0.75) + vehicle_index * 1.5)
    rpm = max(0, int(900 + current * 138 + 180 * math.sin(phase / 2)))
    cell_voltages = [
        round(pack_voltage / 14 + (0.075 if index == 3 and vehicle_index == 0 and seq % 20 > 8 else 0)
              + 0.009 * math.sin(phase + index / 3), 3)
        for index in range(14)
    ]
    fault = vehicle_index == 0 and seq % 20 in range(9, 15)
    active_dtcs = ["P0A80"] if fault else []
    if seq % 37 in {19, 20}:
        active_dtcs.append("B1024")
    dtc_details = [
        {
            "code": "P0A80",
            "severity": "CRITICAL",
            "source": "BMS",
            "description": "Battery module imbalance detected",
            "detail": "Module voltage delta exceeded the synthetic inspection threshold.",
            "component_id": "BAT_MOD_04",
        }
        for code in active_dtcs
        if code == "P0A80"
    ]
    if "B1024" in active_dtcs:
        dtc_details.append(
            {
                "code": "B1024",
                "severity": "WARNING",
                "source": "CAN",
                "description": "Intermittent CAN communication timeout",
                "detail": "Synthetic bus timeout during the simulator cycle.",
                "component_id": "ECU_THROTTLE",
            }
        )
    battery_temp = 31 + 4 * math.sin(phase / 2) + (12 if fault else 0)
    return {
        "vehicle_id": vehicle_id,
        "vin": vin,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "seq": seq,
        "model": "Elespa HEV",
        "revision": "REV-3",
        "firmware": "BMS-2.6.1",
        "battery_config": "14S8P",
        "motor_type": "BLDC 1200W FOC",
        "data_origin": "simulated",
        "telemetry": {
            "pack_voltage": round(pack_voltage, 2),
            "battery_temp_c": round(battery_temp, 1),
            "motor_rpm": rpm,
            "inverter_temp_c": round(42 + current * 0.32, 1),
        },
        "health_scores": {
            "battery_health": round(92 - vehicle_index * 1.5 - (3 if fault else 0), 1),
            "motor_health": round(97 - vehicle_index, 1),
            "controller_health": round(94 - vehicle_index, 1),
        },
        "predictive_maintenance": {
            "rul_hours": round(480 - vehicle_index * 20 - (12 if fault else 0), 1),
            "failure_prediction": "Monitor battery module balance" if fault else "No elevated risk detected",
        },
        "active_dtcs": active_dtcs,
        "dtc_details": dtc_details,
        "battery": {
            "pack_voltage_v": round(pack_voltage, 2),
            "soc_pct": round(soc, 1),
            "cells": [
                {
                    "index": index + 1,
                    "voltage_v": voltage,
                    "temp_c": round(battery_temp - 4 + 0.6 * math.sin(phase + index / 2), 1),
                    "status": "INSPECT" if fault and index == 3 else "OK",
                }
                for index, voltage in enumerate(cell_voltages)
            ],
        },
        "drive": {
            "current_a": round(current, 1),
            "rpm": rpm,
            "pwm_khz": round(10.5 + current / 15, 1),
            "phase_amplitude_a": round(current * 0.96, 1),
            "electrical_hz": round(rpm / 60 * 7, 1),
            "sync_status": "SYNC SYMMETRIC",
        },
        "components": _component_readings(vehicle_index, elapsed, fault),
    }


def seed_component_catalog(vehicle_id: str) -> None:
    from uuid import UUID

    from app.models.database import SessionLocal
    from app.models.domain import VehicleComponent

    db = SessionLocal()
    try:
        for component_id, name, component_type, thermal_max_c, torque_nm in COMPONENTS:
            component = (
                db.query(VehicleComponent)
                .filter(
                    VehicleComponent.vehicle_id == UUID(vehicle_id),
                    VehicleComponent.component_id == component_id,
                )
                .first()
            )
            if component is None:
                db.add(
                    VehicleComponent(
                        vehicle_id=UUID(vehicle_id),
                        component_id=component_id,
                        name=name,
                        component_type=component_type,
                        thermal_max_c=thermal_max_c,
                        disassembly_steps=[
                            "Isolate the vehicle power system.",
                            f"Remove the {name.lower()} service cover.",
                            "Inspect connectors and reassemble to specification.",
                        ],
                        torque_nm=torque_nm,
                    )
                )
            else:
                component.name = name
                component.component_type = component_type
                component.thermal_max_c = thermal_max_c
                component.torque_nm = torque_nm
        db.commit()
    finally:
        db.close()


def fleet_vehicles(count: int) -> list[tuple[str, str]]:
    if count < 1:
        raise ValueError("vehicle count must be at least one")
    fleet = DEFAULT_VEHICLES[:count]
    for index in range(len(fleet) + 1, count + 1):
        vehicle_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"elespa-simulator-{index}")
        fleet.append((str(vehicle_id), f"ELESPA26HEV{index:06d}"))
    return fleet


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish synthetic telemetry for an Elespa vehicle fleet.")
    parser.add_argument(
        "--vehicles",
        type=int,
        default=int(os.getenv("SIMULATOR_VEHICLES", str(DEFAULT_VEHICLE_COUNT))),
        help="number of simulated vehicles (default: 3)",
    )
    args = parser.parse_args()
    fleet = fleet_vehicles(args.vehicles)
    started_at = time.monotonic()
    print(f"Publishing {len(fleet)} synthetic vehicles to {API_URL}; press Ctrl+C to stop.")
    sequence = [0 for _ in fleet]
    while True:
        for index, (vehicle_id, vin) in enumerate(fleet):
            payload = generate_mock_payload(vehicle_id, vin, index, sequence[index], started_at)
            response = requests.post(API_URL, json=payload, headers=HEADERS, timeout=15)
            response.raise_for_status()
            if sequence[index] == 0:
                seed_component_catalog(vehicle_id)
            sequence[index] += 1
            print(f"{vehicle_id[:8]} seq={sequence[index]} status={response.status_code}")
        time.sleep(2)


if __name__ == "__main__":
    main()
