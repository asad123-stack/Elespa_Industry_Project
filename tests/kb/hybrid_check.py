"""Hybrid retrieval sanity check — prints top 3 results for several test queries."""

from app.kb.retrieval.search import search

QUERIES = [
    ("why is regen not working",                    None),
    ("charger LED is solid red",                    None),
    ("battery pack overheating thermal runaway",    None),
    ("P0A80",                                       None),
    ("P0A7F",                                       None),
    ("what does P0A1B mean",                        None),
    ("ELE-002 regen",                               None),
    ("overheating",       {"doc_type": "dtc", "subsystem": "battery"}),
]

K = 3


def main() -> None:
    for query_text, filters in QUERIES:
        label = repr(query_text)
        if filters:
            label += f"  [filters={filters}]"
        print(f"\nQuery: {label}")
        print("-" * 70)
        results = search(query_text, k=K, filters=filters)
        for rank, r in enumerate(results, start=1):
            section = r["metadata"].get("section", "—")
            matched = "+".join(r["matched_by"])
            print(f"  {rank}. {r['chunk_id']}  [{matched}]  score={r['score']:.4f}")
            print(f"     section={section!r}")


if __name__ == "__main__":
    main()
