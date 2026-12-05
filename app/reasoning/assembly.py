"""Assemble retrieved evidence and telemetry into deterministic LLM-ready context."""

from __future__ import annotations

import json
from typing import Any, Mapping, Sequence

from app.kb.retrieval.search import lookup_dtcs, search
from app.kb.schema import Chunk

SYNTHETIC_LABEL = "SIMULATED/DEMO DATA — NOT OFFICIAL DOCUMENTATION"


def _json(value: Any) -> str:
    """Render supplied data consistently without adding interpretation."""
    return json.dumps(value, default=str, sort_keys=True)


def _document_block(document: Mapping[str, Any], index: int) -> list[str]:
    metadata = document.get("metadata") or {}
    lines = [f"Document {index}:", f"Chunk ID: {document.get('chunk_id', 'not provided')}"]
    if metadata.get("data_origin") == "synthetic":
        lines.append(SYNTHETIC_LABEL)
    lines.extend(
        [
            f"Text: {document.get('text', '')}",
            f"Source: {metadata.get('source', 'not provided')}",
            f"Section: {metadata.get('section', 'not provided')}",
            f"Page: {metadata.get('page', 'not provided')}",
            f"Metadata: {_json(metadata)}",
        ]
    )
    if "matched_by" in document:
        lines.append(f"Matched By: {_json(document['matched_by'])}")
    if "score" in document:
        lines.append(f"Retrieval Score (relative ranking only, not a probability): {document['score']}")
    return lines


def _dtc_block(chunk: Chunk, index: int) -> list[str]:
    metadata = chunk.metadata.model_dump()
    lines = [
        f"DTC {index}:",
        f"DTC Code: {metadata.get('dtc_code', 'not provided')}",
    ]
    if metadata.get("data_origin") == "synthetic":
        lines.append(SYNTHETIC_LABEL)
    lines.extend(
        [
            f"Chunk ID: {chunk.chunk_id}",
            f"Text: {chunk.text}",
            f"Related Telemetry: {metadata.get('related_telemetry', 'not provided')}",
            f"Source: {metadata.get('source', 'not provided')}",
            f"Section: {metadata.get('section', 'not provided')}",
            f"Page: {metadata.get('page', 'not provided')}",
            f"Metadata: {_json(metadata)}",
        ]
    )
    return lines


def assemble_diagnostic_context(
    technician_query: str,
    telemetry_snapshot: Mapping[str, Any],
    retrieved_documents: Sequence[Mapping[str, Any]] | None = None,
    dtc_chunks: Sequence[Chunk] | None = None,
    *,
    k: int = 5,
) -> str:
    """Return evidence-only diagnostic context from telemetry and Dev 1 retrieval.

    Supplying ``retrieved_documents`` and ``dtc_chunks`` makes assembly pure for
    callers that already performed retrieval and for unit tests. When omitted,
    the existing Dev 1 APIs are called using the technician query and active DTCs.
    """
    active_dtcs = telemetry_snapshot.get("active_dtcs") or []
    documents = list(retrieved_documents) if retrieved_documents is not None else search(technician_query, k=k)
    dtcs = (
        list(dtc_chunks)
        if dtc_chunks is not None
        else lookup_dtcs(active_dtcs) if active_dtcs else []
    )

    health_scores = telemetry_snapshot.get("health_scores") or {}
    lines = [
        "Technician Query",
        technician_query,
        "",
        "Current Vehicle Telemetry",
        f"Timestamp: {telemetry_snapshot.get('timestamp', 'not provided')}",
        f"Active DTCs: {_json(active_dtcs)}",
        f"Battery Health Score: {health_scores.get('battery', 'not provided')}",
        f"Motor Health Score: {health_scores.get('motor', 'not provided')}",
        f"Controller Health Score: {health_scores.get('controller', 'not provided')}",
        f"RUL Estimate Hours: {telemetry_snapshot.get('rul_estimate_hours', 'not provided')}",
        f"Raw Telemetry: {_json(telemetry_snapshot.get('raw_telemetry') or {})}",
        "",
        "Retrieved Knowledge",
    ]
    if documents:
        for index, document in enumerate(documents, start=1):
            lines.extend(_document_block(document, index))
    else:
        lines.append("No retrieved knowledge documents were supplied.")

    lines.extend(["", "DTC Information"])
    if not active_dtcs:
        lines.append("No active DTCs reported.")
    elif dtcs:
        for index, chunk in enumerate(dtcs, start=1):
            lines.extend(_dtc_block(chunk, index))
    else:
        lines.append("No DTC documentation was returned for the active DTCs.")

    lines.extend(
        [
            "",
            "Safety / Evidence Notes",
            "Use only the telemetry and retrieved documentation above as evidence.",
            "Retrieval scores are relative rankings, not probabilities.",
            "Recommendations must be verified by qualified service personnel.",
            "Preserve and follow any high-voltage safety notes in the retrieved documentation.",
        ]
    )
    return "\n".join(lines)
