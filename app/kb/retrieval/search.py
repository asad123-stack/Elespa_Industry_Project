"""Implements similarity search and hybrid retrieval over vector store documents for technician queries."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rank_bm25 import BM25Okapi

from app.kb.schema import Chunk
from app.kb.vectorstore.embed import embed_query
from app.kb.vectorstore.chroma_store import query as chroma_query

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CHUNKS_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.jsonl"
BM25_FETCH = 20
VECTOR_FETCH = 20
RRF_K = 60

_DTC_RE = re.compile(r"\b(P[0-9A-Fa-f]{4}|ELE-\d{3})\b", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

# ---------------------------------------------------------------------------
# Corpus cache (loaded once per process)
# ---------------------------------------------------------------------------

_chunks: List[Chunk] | None = None
_bm25: BM25Okapi | None = None
_id_to_chunk: Dict[str, Chunk] | None = None


def _normalise_token(t: str) -> str:
    return unicodedata.normalize("NFKC", t).lower()


def _tokenize(text: str) -> List[str]:
    normalised = unicodedata.normalize("NFKC", text).lower()
    return _TOKEN_RE.findall(normalised)


def _load_corpus() -> Tuple[List[Chunk], BM25Okapi, Dict[str, Chunk]]:
    global _chunks, _bm25, _id_to_chunk
    if _chunks is None:
        chunks: List[Chunk] = []
        with CHUNKS_PATH.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    chunks.append(Chunk.model_validate_json(line))
        tokenized = [_tokenize(c.text) for c in chunks]
        _bm25 = BM25Okapi(tokenized)
        _id_to_chunk = {c.chunk_id: c for c in chunks}
        _chunks = chunks
    return _chunks, _bm25, _id_to_chunk  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# DTC lookup helpers
# ---------------------------------------------------------------------------


def lookup_dtc(code: str) -> Optional[Chunk]:
    """Return the chunk for a single DTC code, case-insensitive, or None."""
    _, _, id_to_chunk = _load_corpus()
    target = f"dtc_{code.upper()}"
    return id_to_chunk.get(target)


def lookup_dtcs(codes: List[str]) -> List[Chunk]:
    """Return chunks for a list of DTC codes (e.g. from active_dtcs telemetry)."""
    return [c for code in codes if (c := lookup_dtc(code)) is not None]


# ---------------------------------------------------------------------------
# Metadata filter helpers
# ---------------------------------------------------------------------------

_FILTER_KEYS = {"subsystem", "doc_type", "content_type", "data_origin", "pro_only"}


def _build_chroma_where(filters: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    valid = {k: v for k, v in filters.items() if k in _FILTER_KEYS}
    if not valid:
        return None
    clauses = [{k: {"$eq": v}} for k, v in valid.items()]
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _passes_filter(chunk: Chunk, filters: Dict[str, Any]) -> bool:
    meta = chunk.metadata.model_dump()
    for k, v in filters.items():
        if k not in _FILTER_KEYS:
            continue
        if meta.get(k) != v:
            return False
    return True


# ---------------------------------------------------------------------------
# Core search
# ---------------------------------------------------------------------------


def _chunk_to_result(chunk: Chunk, score: float, matched_by: List[str]) -> Dict[str, Any]:
    return {
        "chunk_id": chunk.chunk_id,
        "text": chunk.text,
        "metadata": chunk.metadata.model_dump(),
        "score": score,
        "matched_by": matched_by,
    }


def search(
    query_text: str,
    k: int = 5,
    filters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Hybrid search: exact DTC → vector + BM25 with reciprocal rank fusion.

    Args:
        query_text: Natural-language query or DTC code.
        k: Number of results to return.
        filters: Dict of equality filters on metadata fields.

    Returns:
        List of result dicts ordered by relevance.
    """
    chunks, bm25, id_to_chunk = _load_corpus()
    filters = filters or {}

    results: Dict[str, Dict[str, Any]] = {}  # chunk_id -> result dict
    rrf_scores: Dict[str, float] = {}

    # ------------------------------------------------------------------
    # 1. Exact DTC matches
    # ------------------------------------------------------------------
    dtc_codes = _DTC_RE.findall(query_text)
    for code in dtc_codes:
        chunk = lookup_dtc(code)
        if chunk and (not filters or _passes_filter(chunk, filters)):
            cid = chunk.chunk_id
            results[cid] = _chunk_to_result(chunk, 1.0, ["exact"])
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0  # boost exact

    # ------------------------------------------------------------------
    # 2. Vector search
    # ------------------------------------------------------------------
    chroma_where = _build_chroma_where(filters) if filters else None
    embedding = embed_query(query_text)
    try:
        vec_results = chroma_query(embedding, k=VECTOR_FETCH, where=chroma_where)
        vector_ids: List[str] = vec_results["ids"]
    except Exception:
        vector_ids = []

    for rank, cid in enumerate(vector_ids, start=1):
        chunk = id_to_chunk.get(cid)
        if chunk is None:
            continue
        rrf_contribution = 1.0 / (RRF_K + rank)
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + rrf_contribution
        if cid not in results:
            results[cid] = _chunk_to_result(chunk, rrf_contribution, ["vector"])
        else:
            if "vector" not in results[cid]["matched_by"]:
                results[cid]["matched_by"].append("vector")

    # ------------------------------------------------------------------
    # 3. BM25 search
    # ------------------------------------------------------------------
    query_tokens = _tokenize(query_text)
    bm25_scores_raw = bm25.get_scores(query_tokens)
    # Get top VECTOR_FETCH indices by score
    top_indices = sorted(
        range(len(bm25_scores_raw)),
        key=lambda i: bm25_scores_raw[i],
        reverse=True,
    )[:BM25_FETCH]

    bm25_rank = 0
    for idx in top_indices:
        chunk = chunks[idx]
        if bm25_scores_raw[idx] <= 0:
            break
        if filters and not _passes_filter(chunk, filters):
            continue
        bm25_rank += 1
        cid = chunk.chunk_id
        rrf_contribution = 1.0 / (RRF_K + bm25_rank)
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + rrf_contribution
        if cid not in results:
            results[cid] = _chunk_to_result(chunk, rrf_contribution, ["bm25"])
        else:
            if "bm25" not in results[cid]["matched_by"]:
                results[cid]["matched_by"].append("bm25")

    # ------------------------------------------------------------------
    # 4. Sort by combined RRF score and return top k
    # ------------------------------------------------------------------
    for cid, res in results.items():
        res["score"] = rrf_scores[cid]

    ranked = sorted(results.values(), key=lambda r: r["score"], reverse=True)
    return ranked[:k]
