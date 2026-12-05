"""Sanity check: embed each query and print top-3 results from kb_chunks."""

from app.kb.vectorstore.embed import embed_query
from app.kb.vectorstore.chroma_store import query

QUERIES = [
    "why is regen not working",
    "charger LED is solid red",
    "battery pack overheating thermal runaway",
    "P0A80",
]

K = 3


def main() -> None:
    for q in QUERIES:
        print(f"\nQuery: {q!r}")
        print("-" * 60)
        embedding = embed_query(q)
        results = query(embedding, k=K)
        for rank, (cid, dist, meta) in enumerate(
            zip(results["ids"], results["distances"], results["metadatas"]), start=1
        ):
            section = meta.get("section", "—")
            doc_type = meta.get("doc_type", "—")
            print(f"  {rank}. chunk_id={cid}  dist={dist:.4f}  doc_type={doc_type}")
            print(f"     section={section!r}")


if __name__ == "__main__":
    main()
