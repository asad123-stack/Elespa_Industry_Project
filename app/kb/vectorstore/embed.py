"""Generates vector embeddings for text chunks using embedding models."""

from __future__ import annotations

from typing import List

from sentence_transformers import SentenceTransformer

EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

_model: SentenceTransformer | None = None


def _get_model() -> SentenceTransformer:
    """Load the embedding model once and cache it for the lifetime of the process."""
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    return _model


def embed_documents(texts: List[str]) -> List[List[float]]:
    """Return normalised embeddings for a list of document texts.

    Args:
        texts: Raw document strings to embed.

    Returns:
        List of float vectors, one per input text.
    """
    model = _get_model()
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return vectors.tolist()


def embed_query(query: str) -> List[float]:
    """Return a normalised embedding for a single query string.

    The BGE query prefix is prepended so that the query embedding lies in the
    same semantic space as the document embeddings.

    Args:
        query: Raw user query string.

    Returns:
        Float vector for the query.
    """
    model = _get_model()
    prefixed = QUERY_PREFIX + query
    vector = model.encode([prefixed], normalize_embeddings=True, show_progress_bar=False)
    return vector[0].tolist()
