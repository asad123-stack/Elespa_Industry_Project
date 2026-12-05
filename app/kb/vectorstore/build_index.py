"""Build (or rebuild) the ChromaDB vector index from data/processed/chunks.jsonl.

Run with:
    python -m app.kb.vectorstore.build_index
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from app.kb.schema import Chunk
from app.kb.vectorstore.embed import embed_documents
from app.kb.vectorstore.chroma_store import upsert_chunks_with_embeddings, collection_count

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CHUNKS_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.jsonl"
BATCH_SIZE = 32


def load_chunks() -> List[Chunk]:
    """Load and validate all chunks from the JSONL file."""
    chunks: List[Chunk] = []
    with CHUNKS_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                chunks.append(Chunk.model_validate_json(line))
    return chunks


def build_index() -> None:
    print(f"Loading chunks from {CHUNKS_PATH} ...")
    chunks = load_chunks()
    print(f"  {len(chunks)} chunks loaded.")

    print("Embedding and upserting in batches ...")
    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start : start + BATCH_SIZE]
        texts = [c.text for c in batch]
        embeddings = embed_documents(texts)
        upsert_chunks_with_embeddings(batch, embeddings)
        end = min(start + BATCH_SIZE, len(chunks))
        print(f"  Upserted batch {start + 1}–{end}")

    count = collection_count()
    print(f"\nCollection count after build: {count}")


if __name__ == "__main__":
    build_index()
