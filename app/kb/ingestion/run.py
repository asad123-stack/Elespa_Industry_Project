"""Orchestrates the end-to-end ingestion pipeline from PDF and DTC data to processed chunks."""

import json
import sys
from pathlib import Path
from collections import Counter
from typing import List

# Ensure UTF-8 output encoding for Windows consoles with ligature characters
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


from app.kb.ingestion.parse import parse_pdf
from app.kb.ingestion.clean import clean_pages
from app.kb.ingestion.chunk import chunk_pages
from app.kb.ingestion.dtc_loader import load_dtc_chunks
from app.kb.schema import Chunk

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def run_ingestion(
    input_pdf: str | None = None,
    dtc_file: str | None = None,
    output_jsonl: str | None = None,
) -> List[Chunk]:
    """Executes the parse -> clean -> chunk pipeline for PDF and loads DTC chunks.

    Persists all combined chunks (with deduplication) to JSONL.

    Args:
        input_pdf: Path to the raw source PDF manual.
        dtc_file: Path to the DTC mock JSON file.
        output_jsonl: Path to the destination JSONL file.

    Returns:
        List of all combined Chunk objects.
    """
    pdf_path = Path(input_pdf) if input_pdf else PROJECT_ROOT / "data" / "raw" / "2025-450S-QSG.pdf"
    dtc_path = Path(dtc_file) if dtc_file else PROJECT_ROOT / "data" / "dtc" / "dtc_mock.json"
    out_path = Path(output_jsonl) if output_jsonl else PROJECT_ROOT / "data" / "processed" / "chunks.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[1/4] Parsing PDF: {pdf_path}...")
    raw_pages = parse_pdf(pdf_path)
    print(f"      Extracted {len(raw_pages)} pages from document.")

    print("[2/4] Cleaning text and filtering diagram pages...")
    cleaned = clean_pages(raw_pages, min_chars=120, min_words=20)
    print(f"      Retained {len(cleaned)} content pages (skipped {len(raw_pages) - len(cleaned)} sparse/diagram pages).")

    print("[3/4] Performing section-aware semantic chunking...")
    pdf_chunks = chunk_pages(
        cleaned,
        source_path=str(pdf_path).replace("\\", "/"),
        vehicle_model="Ather 450S",
        doc_type="owner_manual",
        data_origin="real",
        chunk_size=500,
        chunk_overlap=50,
    )
    print(f"      Generated {len(pdf_chunks)} manual chunks from PDF.")

    print(f"[4/4] Loading DTC fault code reference chunks: {dtc_path}...")
    dtc_chunks = load_dtc_chunks(dtc_path, vehicle_model="Ather 450S")
    print(f"      Loaded and validated {len(dtc_chunks)} DTC chunks.")

    # Combine chunks with deduplication
    combined_chunks: List[Chunk] = []
    seen_ids = set()
    for chunk in pdf_chunks + dtc_chunks:
        if chunk.chunk_id not in seen_ids:
            seen_ids.add(chunk.chunk_id)
            combined_chunks.append(chunk)

    print(f"\nWriting {len(combined_chunks)} total chunks to {out_path}...")
    with open(out_path, "w", encoding="utf-8") as f:
        for chunk in combined_chunks:
            f.write(json.dumps(chunk.model_dump(), ensure_ascii=False) + "\n")
    print("Persistence complete.")

    # Statistics reporting
    total_chunks = len(combined_chunks)
    total_chars = sum(len(c.text) for c in combined_chunks)
    avg_length = total_chars / total_chunks if total_chunks else 0

    doc_type_counts = Counter(c.metadata.doc_type for c in combined_chunks)
    subsystem_counts = Counter(c.metadata.subsystem for c in combined_chunks)
    content_type_counts = Counter(c.metadata.content_type for c in combined_chunks)
    pro_only_counts = Counter(c.metadata.pro_only for c in combined_chunks)

    print("\n" + "=" * 55)
    print("           INGESTION PIPELINE STATISTICS")
    print("=" * 55)
    print(f"Total Chunks Generated : {total_chunks}")
    print(f"Average Chunk Length   : {avg_length:.1f} characters")
    print("-" * 55)
    print("Breakdown by Document Type:")
    for dtype, count in sorted(doc_type_counts.items(), key=lambda x: -x[1]):
        print(f"  - {dtype:<15}: {count}")
    print("-" * 55)
    print("Breakdown by Subsystem:")
    for sub, count in sorted(subsystem_counts.items(), key=lambda x: -x[1]):
        print(f"  - {sub:<15}: {count}")
    print("-" * 55)
    print("Breakdown by Content Type:")
    for ctype, count in sorted(content_type_counts.items(), key=lambda x: -x[1]):
        print(f"  - {ctype:<15}: {count}")
    print("-" * 55)
    print(f"Pro-Only Chunks        : {pro_only_counts.get(True, 0)} (Standard: {pro_only_counts.get(False, 0)})")
    print("=" * 55 + "\n")

    return combined_chunks


if __name__ == "__main__":
    run_ingestion()
