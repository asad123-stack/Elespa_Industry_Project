"""Loads and parses Diagnostic Trouble Code (DTC) reference data into knowledge base chunks."""

import json
from pathlib import Path
from typing import List, Dict, Any, Union

from app.kb.schema import Chunk, ChunkMetadata, Subsystem


def format_dtc_text(entry: Dict[str, Any]) -> str:
    """Formats a DTC entry into natural, structured technician reference text.

    Order:
    1. Code and description
    2. Severity
    3. Probable causes
    4. Inspection steps
    5. Recommended action
    6. Safety note
    """
    code = entry["code"]
    description = entry["description"]
    severity = entry.get("severity", "").capitalize()
    probable_causes = entry.get("probable_causes", [])
    inspection_steps = entry.get("inspection_steps", [])
    recommended_action = entry.get("recommended_action", "")
    safety_note = entry.get("safety_note", "")

    lines: List[str] = [
        f"DTC {code}: {description}",
        f"Severity: {severity}",
    ]

    if probable_causes:
        cause_block = "\n".join(f"- {cause}" for cause in probable_causes)
        lines.append(f"Probable Causes:\n{cause_block}")

    if inspection_steps:
        step_block = "\n".join(f"{idx}. {step}" for idx, step in enumerate(inspection_steps, 1))
        lines.append(f"Inspection Steps:\n{step_block}")

    if recommended_action:
        lines.append(f"Recommended Action:\n{recommended_action}")

    if safety_note:
        lines.append(f"Safety Note:\n{safety_note}")

    return "\n\n".join(lines).strip()


def load_dtc_chunks(
    dtc_file_path: Union[str, Path] = "data/dtc/dtc_mock.json",
    vehicle_model: str = "Ather 450S",
) -> List[Chunk]:
    """Loads DTC records from JSON, constructs Chunk objects, and validates each.

    Args:
        dtc_file_path: Path to the DTC JSON definition file.
        vehicle_model: Target vehicle model name.

    Returns:
        List of validated Chunk instances.
    """
    path = Path(dtc_file_path)
    if not path.is_file():
        raise FileNotFoundError(f"DTC data file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Extract list of DTC entries (handling dict with "dtcs" key or raw list)
    if isinstance(data, dict):
        raw_entries = data.get("dtcs", [])
    elif isinstance(data, list):
        raw_entries = data
    else:
        raise ValueError(f"Unexpected JSON format in {path}")

    chunks: List[Chunk] = []
    source_path = str(path).replace("\\", "/")

    for entry in raw_entries:
        if not isinstance(entry, dict) or "code" not in entry:
            continue

        code = entry["code"]
        subsystem: Subsystem = entry["subsystem"]
        telemetry_list = entry.get("related_telemetry", [])
        related_telemetry_str = ",".join(telemetry_list) if telemetry_list else None

        text = format_dtc_text(entry)
        chunk_id = f"dtc_{code}"

        metadata = ChunkMetadata(
            source=source_path,
            doc_type="dtc",
            section=code,
            page=None,
            subsystem=subsystem,
            content_type="fault_code",
            pro_only=False,
            vehicle_model=vehicle_model,
            data_origin="synthetic",
            dtc_code=code,
            related_telemetry=related_telemetry_str,
        )

        chunk = Chunk(
            chunk_id=chunk_id,
            text=text,
            metadata=metadata,
        )
        chunks.append(chunk)

    return chunks
