# Knowledge Base Chunk Schema Specification

This document defines the schema for semantic chunks ingested into the AI Technician Assistant knowledge base, matching the Pydantic v2 model implemented in `app/kb/schema.py`.

---

## Model Overview

Each document ingested into the RAG knowledge base is split into semantic units represented by the `Chunk` model. Every chunk contains a deterministic unique identifier, the raw/extracted text content, and a structured `ChunkMetadata` object.

### 1. `Chunk` Fields

| Field Name | Type | Description |
| :--- | :--- | :--- |
| `chunk_id` | `str` | Deterministic unique identifier encoding vehicle model, page number, and chunk index within the page (e.g., `ather450s_p27_01`). |
| `text` | `str` | Extracted and normalized text content of the chunk, including its section heading. |
| `metadata` | `ChunkMetadata` | Structured metadata dictionary describing document provenance and technical attributes. |

---

### 2. `ChunkMetadata` Fields

| Field Name | Type | Allowed Values / Format | Description |
| :--- | :--- | :--- | :--- |
| `source` | `str` | Relative file path | Relative path to the original source document (e.g., `data/raw/2025-450S-QSG.pdf`). |
| `doc_type` | `Literal` | `owner_manual`, `dtc`, `service_manual` | Classification of the source document type. |
| `section` | `str` | Free text | Section or chapter heading under which this chunk falls (e.g., `REGENERATIVE BREAKING`). |
| `page` | `int \| None` | Positive integer (1-indexed) or `None` | Physical page number in the source PDF from which the chunk was extracted. |
| `subsystem` | `Literal` | `battery`, `motor`, `controller`, `charger`, `brakes`, `electrical`, `chassis`, `safety`, `general` | Primary automotive or EV subsystem addressed by the chunk content. |
| `content_type` | `Literal` | `warning`, `caution`, `procedure`, `spec`, `maintenance`, `fault_signal`, `fault_code`, `reference` | Functional nature of the text (e.g., safety warning, operating procedure, specification). |
| `pro_only` | `bool` | `true`, `false` | Set to `true` if the feature described in this section is restricted to Pro tier vehicles / software packs. |
| `vehicle_model` | `str` | Free text (e.g., `Ather 450S`) | Make and model of the vehicle to which the technical information applies. |
| `data_origin` | `Literal` | `real`, `synthetic` | Distinguishes authentic OEM documentation (`real`) from generated or simulated records (`synthetic`). |
| `dtc_code` | `str \| None` | Diagnostic trouble code string or `null` | Associated standard or custom DTC identifier (e.g., `P0A80`, `ELE-001`). Scalar value for ChromaDB compatibility. |
| `related_telemetry` | `str \| None` | Comma-separated string or `null` | Relevant telemetry stream metrics (e.g., `pack_voltage,battery_temp_c`). Comma-delimited scalar string because vector databases like ChromaDB reject list-type metadata. |

---

## Example Chunk (JSON)

```json
{
  "chunk_id": "ather450s_p33_01",
  "text": "REGENERATIVE BREAKING\nRecover the scooter’s kinetic energy and convert it to be stored in the battery. To activate Regenerative Braking, the battery should be below 80% and speed, above 20 km/h.",
  "metadata": {
    "source": "data/raw/2025-450S-QSG.pdf",
    "doc_type": "owner_manual",
    "section": "REGENERATIVE BREAKING",
    "page": 33,
    "subsystem": "brakes",
    "content_type": "procedure",
    "pro_only": false,
    "vehicle_model": "Ather 450S",
    "data_origin": "real"
  }
}
```
