from app.kb.schema import Chunk, ChunkMetadata
from app.reasoning.assembly import SYNTHETIC_LABEL, assemble_diagnostic_context


def telemetry(active_dtcs=None):
    return {
        "timestamp": "2026-08-09T11:50:00Z",
        "active_dtcs": active_dtcs if active_dtcs is not None else ["P0A80"],
        "health_scores": {"battery": 74.5, "motor": 92.0, "controller": 88.3},
        "rul_estimate_hours": 120.5,
        "raw_telemetry": {"battery_temp_c": 52.1, "pack_voltage": 350.4},
    }


def dtc_chunk(synthetic=False):
    return Chunk(
        chunk_id="dtc_P0A80",
        text="High-voltage safety note: isolate the pack before inspection.",
        metadata=ChunkMetadata(
            source="data/dtc/dtc_mock.json",
            doc_type="dtc",
            section="P0A80",
            page=None,
            subsystem="battery",
            content_type="fault_code",
            vehicle_model="Elespa HEV-Test",
            data_origin="synthetic" if synthetic else "real",
            dtc_code="P0A80",
            related_telemetry="battery_temp_c,battery_health",
        ),
    )


def document(synthetic=False):
    return {
        "chunk_id": "manual_001",
        "text": "Inspect the documented component safely.",
        "metadata": {
            "source": "manual.pdf",
            "section": "Battery inspection",
            "page": 12,
            "data_origin": "synthetic" if synthetic else "real",
        },
        "score": 0.0325,
        "matched_by": ["vector", "bm25"],
    }


def test_assembles_telemetry_retrieval_and_dtc_information():
    context = assemble_diagnostic_context("Why is the battery warning active?", telemetry(), [document()], [dtc_chunk()])

    assert "Technician Query\nWhy is the battery warning active?" in context
    assert "Battery Health Score: 74.5" in context
    assert "Chunk ID: manual_001" in context
    assert 'Matched By: ["vector", "bm25"]' in context
    assert "DTC Code: P0A80" in context
    assert "Related Telemetry: battery_temp_c,battery_health" in context


def test_handles_no_active_dtcs():
    context = assemble_diagnostic_context("Check status", telemetry([]), [document()], [])

    assert "Active DTCs: []" in context
    assert "No active DTCs reported." in context


def test_handles_no_retrieved_documents():
    context = assemble_diagnostic_context("Check status", telemetry(), [], [])

    assert "No retrieved knowledge documents were supplied." in context
    assert "No DTC documentation was returned for the active DTCs." in context


def test_labels_synthetic_documents_and_dtcs():
    context = assemble_diagnostic_context("Check status", telemetry(), [document(True)], [dtc_chunk(True)])

    assert context.count(SYNTHETIC_LABEL) == 2


def test_preserves_safety_and_evidence_information():
    context = assemble_diagnostic_context("Check status", telemetry(), [document()], [dtc_chunk()])

    assert "High-voltage safety note: isolate the pack before inspection." in context
    assert "Recommendations must be verified by qualified service personnel." in context
    assert "Retrieval scores are relative rankings, not probabilities." in context
