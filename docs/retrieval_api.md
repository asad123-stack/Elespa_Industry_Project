# Knowledge Base Retrieval API (Dev 1)

Module: `app/kb/retrieval/search.py`

```python
from app.kb.retrieval.search import search, lookup_dtc, lookup_dtcs
```

## Setup (once per machine)
`data/processed/chunks.jsonl` and `data/chroma_db/` are gitignored, so build them locally from the repo root:

```bash
pip install -r requirements.txt
python -m app.kb.ingestion.run            # builds data/processed/chunks.jsonl (94 chunks)
python -m app.kb.vectorstore.build_index  # embeds and stores in ChromaDB (prints 94)
```

Notes:
- Paths in the module are relative, so run your app from the **repo root**.
- The first call loads the embedding model and the keyword index (a few seconds). Later calls are fast. Call `search("warm up", k=1)` at app startup.

## `search(query_text, k=5, filters=None)`
Hybrid retrieval. It runs, in order: (1) exact DTC code lookup if the query contains a code such as `P0A80` or `ELE-002`; (2) semantic vector search; (3) BM25 keyword search. The vector and keyword rankings are merged with reciprocal rank fusion.

Returns a list of dicts, best first:

```python
{
  "chunk_id": "dtc_ELE-002",
  "text": "DTC ELE-002: Regenerative Braking Inhibited ... Safety Note: ...",
  "metadata": {
    "source": "data/dtc/dtc_mock.json", "doc_type": "dtc",
    "section": "ELE-002", "page": None, "subsystem": "brakes",
    "content_type": "fault_code", "pro_only": False,
    "vehicle_model": "Ather 450S", "data_origin": "synthetic",
    "dtc_code": "ELE-002", "related_telemetry": "battery_temp_c,battery_health"
  },
  "score": 0.0325,               # relative ranking score, not a probability
  "matched_by": ["vector", "bm25"]   # any of: "exact", "vector", "bm25"
}
```

- Exact code matches get a score above 1.0, so they always rank first.
- **`filters`**: dict of equality filters. Allowed keys: `subsystem`, `doc_type`, `content_type`, `data_origin`, `pro_only`. Example: `{"doc_type": "dtc", "subsystem": "battery"}`.
- Allowed values: subsystem = battery | motor | controller | charger | brakes | electrical | chassis | safety | general. doc_type = owner_manual | dtc. content_type = warning | caution | procedure | spec | maintenance | fault_signal | fault_code | reference.

## `lookup_dtc(code)` / `lookup_dtcs(codes)`
Direct lookup of the knowledge-base entry for a fault code (case-insensitive). Use `lookup_dtcs(snapshot["active_dtcs"])` with the telemetry snapshot.

**These return `Chunk` objects (Pydantic), not dicts:** use `chunk.text` and `chunk.metadata.related_telemetry`, or `chunk.model_dump()`. Unknown codes are silently skipped, so compare the lengths if you need to detect missing codes.

## Suggested use in the diagnostic flow
```python
dtc_chunks = lookup_dtcs(snapshot["active_dtcs"])        # explain the active fault codes
hits = search(technician_query, k=5)                     # manual + fault-code context
context_chunks = dedupe_by_chunk_id(dtc_chunks_as_dicts + hits)
```
Combine these with the telemetry values (`related_telemetry` says which telemetry fields matter for a code) to build the unified context string for the LLM.

## Rules for the LLM prompt
- Answer only from the retrieved text. `search` **always returns k results**, even when nothing is relevant, so the prompt should say: "if the context doesn't cover the question, say so."
- Cite `chunk_id`, `section` and `page` (page is `None` for fault-code entries) in the answer.
- Chunks with `data_origin: "synthetic"` are simulated demo data, not official Elespa or Ather documentation. Label them as such.
- The SRS requires every recommendation to be verified by qualified service personnel. Keep that line in the prompt.
- High-voltage safety notes are part of the fault-code text. Never drop them from a response.

## Known limits
- Knowledge base: the Ather 450S quick-start guide (owner's manual) plus 23 synthetic fault-code entries. No service manual or wiring data yet.
- Measured on our 20-query test set (`tests/kb/evaluate.py`): hybrid top-1 90%, top-3 100%; vector-only 85% / 95%. Small, self-written test set, so treat it as indicative.
- PDF text keeps its original glitches (e.g. "soware" for "software"). It's left as extracted on purpose.