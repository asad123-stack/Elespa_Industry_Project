# Ingestion & Knowledge Base Progress

## 1. Done
- Defined knowledge base data models using Pydantic v2 in [`app/kb/schema.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/schema.py) (`Chunk`, `ChunkMetadata`, with scalar fields including `dtc_code` and `related_telemetry`).
- Documented chunk metadata schema and scalar field specifications in [`docs/chunk_schema.md`](file:///d:/Advit/ERI/ai-technician-assistant/docs/chunk_schema.md).
- Implemented PDF parsing via PyMuPDF in [`app/kb/ingestion/parse.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/ingestion/parse.py).
- Implemented cleaning, header/footer removal, and diagram filtering in [`app/kb/ingestion/clean.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/ingestion/clean.py).
- Implemented section-aware chunking pipeline in [`app/kb/ingestion/chunk.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/ingestion/chunk.py) with explicit heading override maps (`SECTION_METADATA_MAP` and `SECTION_PAGE_OVERRIDE_MAP`).
- Created synthetic DTC catalog in [`data/dtc/dtc_mock.json`](file:///d:/Advit/ERI/ai-technician-assistant/data/dtc/dtc_mock.json) (23 codes across standard OBD-II and custom `ELE-` series).
- Implemented DTC ingestion loader in [`app/kb/ingestion/dtc_loader.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/ingestion/dtc_loader.py) generating validated `Chunk` instances.
- Updated pipeline runner [`app/kb/ingestion/run.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/ingestion/run.py) to unify PDF and DTC ingestion with deduplication into `data/processed/chunks.jsonl` (94 total chunks).
- Implemented embedding module [`app/kb/vectorstore/embed.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/vectorstore/embed.py): lazy-loads `BAAI/bge-small-en-v1.5` once; `embed_documents()` and `embed_query()` with normalised embeddings; query prefix applied automatically.
- Implemented ChromaDB store [`app/kb/vectorstore/chroma_store.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/vectorstore/chroma_store.py): `PersistentClient` at `data/chroma_db/`, collection `kb_chunks` with cosine distance; `upsert_chunks_with_embeddings()` drops `None` metadata values; `query()` returns ids/documents/metadatas/distances.
- Implemented index builder [`app/kb/vectorstore/build_index.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/vectorstore/build_index.py): reads `chunks.jsonl`, embeds in batches of 32, upserts idempotently. Verified: two consecutive runs both yield collection count **94** (no duplicates).
- Implemented hybrid retrieval [`app/kb/retrieval/search.py`](file:///d:/Advit/ERI/ai-technician-assistant/app/kb/retrieval/search.py): BM25 (NFKC-normalised, DTC-aware tokenizer) + vector search (top-20 each) merged with reciprocal rank fusion (k=60); exact DTC code match boosted first; `filters` applied via Chroma `where` and BM25 post-filter; `lookup_dtc` / `lookup_dtcs` helpers.
- Added `rank-bm25>=0.2.2` to `requirements.txt`.
- Added [`tests/kb/hybrid_check.py`](file:///d:/Advit/ERI/ai-technician-assistant/tests/kb/hybrid_check.py): verified 8 queries including exact DTC, natural-language, and filtered retrieval.
- Populated [`tests/kb/retrieval_queries.json`](file:///d:/Advit/ERI/ai-technician-assistant/tests/kb/retrieval_queries.json) with 20 technician-style queries and verified expected chunk_ids.
- Created [`tests/kb/evaluate.py`](file:///d:/Advit/ERI/ai-technician-assistant/tests/kb/evaluate.py): compares vector-only vs hybrid retrieval. Results: **Vector-only** 85% top-1, 95% top-3; **Hybrid** 90% top-1, **100% top-3**.

## 2. In Progress
- None.

## 3. Remaining
- None — all ingestion, vectorstore, and retrieval tasks complete.

## 4. Known Issues
- None currently identified in PDF extraction, DTC generation, or chunk schema validation.
