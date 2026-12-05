"""Retrieval evaluation: compares vector-only vs hybrid search on the test queries.

Run with: python -m tests.kb.evaluate
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Set

from app.kb.vectorstore.embed import embed_query
from app.kb.vectorstore.chroma_store import query as chroma_query
from app.kb.retrieval.search import search

QUERIES_PATH = Path("tests/kb/retrieval_queries.json")
K = 3


def load_queries() -> List[Dict[str, Any]]:
    with QUERIES_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)


def vector_only_top_k(query_text: str, k: int) -> List[str]:
    """Return top-k chunk_ids from vector-only search."""
    embedding = embed_query(query_text)
    result = chroma_query(embedding, k=k)
    return result["ids"]


def hybrid_top_k(query_text: str, k: int) -> List[str]:
    """Return top-k chunk_ids from hybrid search."""
    results = search(query_text, k=k)
    return [r["chunk_id"] for r in results]


def hit(returned: List[str], expected: Set[str], at_k: int) -> bool:
    """True if any expected id appears in the first at_k returned ids."""
    return bool(expected & set(returned[:at_k]))


def main() -> None:
    queries = load_queries()

    vec_top1_hits = 0
    vec_top3_hits = 0
    hyb_top1_hits = 0
    hyb_top3_hits = 0
    total = len(queries)

    vec_failures: List[Dict[str, Any]] = []
    hyb_failures: List[Dict[str, Any]] = []

    # Header
    print(f"{'#':<3} {'Query':<52} {'Vec@1':>5} {'Vec@3':>5} {'Hyb@1':>5} {'Hyb@3':>5}")
    print("-" * 80)

    for i, entry in enumerate(queries, start=1):
        q = entry["query"]
        expected = set(entry["expected"])

        vec_ids = vector_only_top_k(q, K)
        hyb_ids = hybrid_top_k(q, K)

        v1 = hit(vec_ids, expected, 1)
        v3 = hit(vec_ids, expected, 3)
        h1 = hit(hyb_ids, expected, 1)
        h3 = hit(hyb_ids, expected, 3)

        vec_top1_hits += int(v1)
        vec_top3_hits += int(v3)
        hyb_top1_hits += int(h1)
        hyb_top3_hits += int(h3)

        q_short = q if len(q) <= 50 else q[:47] + "..."
        print(
            f"{i:<3} {q_short:<52} "
            f"{'HIT' if v1 else 'MISS':>5} "
            f"{'HIT' if v3 else 'MISS':>5} "
            f"{'HIT' if h1 else 'MISS':>5} "
            f"{'HIT' if h3 else 'MISS':>5}"
        )

        if not v3:
            vec_failures.append({"query": q, "expected": sorted(expected), "returned": vec_ids})
        if not h3:
            hyb_failures.append({"query": q, "expected": sorted(expected), "returned": hyb_ids})

    # Summary
    print()
    print("=" * 80)
    print("OVERALL HIT RATES")
    print("=" * 80)
    print(f"  {'System':<16} {'Top-1':>8} {'Top-3':>8}")
    print(f"  {'Vector-only':<16} {vec_top1_hits}/{total:>3} ({100*vec_top1_hits/total:.0f}%)  {vec_top3_hits}/{total:>3} ({100*vec_top3_hits/total:.0f}%)")
    print(f"  {'Hybrid':<16} {hyb_top1_hits}/{total:>3} ({100*hyb_top1_hits/total:.0f}%)  {hyb_top3_hits}/{total:>3} ({100*hyb_top3_hits/total:.0f}%)")

    # Failures
    if vec_failures:
        print()
        print(f"VECTOR-ONLY TOP-3 FAILURES ({len(vec_failures)}):")
        for f in vec_failures:
            print(f"  Query: {f['query']!r}")
            print(f"    Expected: {f['expected']}")
            print(f"    Returned: {f['returned']}")

    if hyb_failures:
        print()
        print(f"HYBRID TOP-3 FAILURES ({len(hyb_failures)}):")
        for f in hyb_failures:
            print(f"  Query: {f['query']!r}")
            print(f"    Expected: {f['expected']}")
            print(f"    Returned: {f['returned']}")

    if not vec_failures and not hyb_failures:
        print("\nNo top-3 failures in either system.")


if __name__ == "__main__":
    main()
