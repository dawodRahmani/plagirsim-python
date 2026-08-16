"""Vector store: holds the corpus vectors, finds nearest matches. Pluggable via
settings.store_backend.

Only an in-memory store is implemented (brute-force cosine — fine for dev / small corpora).
For production, add a pgvector or Qdrant backend behind the same VectorStore interface;
they use an ANN index (HNSW) so search stays fast over millions of vectors.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class StoredChunk:
    doc_id: int
    chunk_index: int
    vector: list[float]   # unit vector
    text: str
    char_start: int
    char_end: int


@dataclass
class Hit:
    doc_id: int
    text: str
    char_start: int
    char_end: int
    score: float          # cosine similarity


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class VectorStore(ABC):
    @abstractmethod
    def upsert(self, doc_id: int, chunks: list[StoredChunk]) -> None:
        """Replace all vectors for doc_id (add-or-update)."""
        ...

    @abstractmethod
    def delete(self, doc_id: int) -> bool:
        """Remove a document's vectors; return True if it existed."""
        ...

    @abstractmethod
    def query(self, vector: list[float], top_k: int, exclude_id: int | None = None) -> list[Hit]:
        """Return the top_k most similar stored chunks to `vector`."""
        ...

    @abstractmethod
    def document_count(self) -> int:
        ...

    @abstractmethod
    def list_documents(self, limit: int = 200) -> list[dict]:
        """Return [{doc_id, chunks, sample}] for listing / the dashboard."""
        ...


class InMemoryVectorStore(VectorStore):
    def __init__(self) -> None:
        self._docs: dict[int, list[StoredChunk]] = {}

    def upsert(self, doc_id: int, chunks: list[StoredChunk]) -> None:
        self._docs[doc_id] = chunks

    def delete(self, doc_id: int) -> bool:
        return self._docs.pop(doc_id, None) is not None

    def query(self, vector: list[float], top_k: int, exclude_id: int | None = None) -> list[Hit]:
        hits: list[Hit] = []
        for doc_id, chunks in self._docs.items():
            if exclude_id is not None and doc_id == exclude_id:
                continue
            for c in chunks:
                # vectors are unit-length, so dot product == cosine similarity
                hits.append(Hit(doc_id, c.text, c.char_start, c.char_end, _dot(vector, c.vector)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]

    def document_count(self) -> int:
        return len(self._docs)

    def list_documents(self, limit: int = 200) -> list[dict]:
        out = []
        for doc_id in sorted(self._docs):
            chunks = self._docs[doc_id]
            out.append({
                "doc_id": doc_id,
                "chunks": len(chunks),
                "sample": (chunks[0].text[:160] if chunks else ""),
            })
        return out[:limit]


def build_store(settings) -> VectorStore:
    backend = settings.store_backend
    if backend == "memory":
        return InMemoryVectorStore()
    if backend == "pgvector":
        if not settings.database_url:
            raise ValueError("STORE_BACKEND=pgvector requires DATABASE_URL to be set")
        from .pgvector_store import PgVectorStore  # lazy: only needs psycopg when used

        return PgVectorStore(settings.database_url, settings.embedding_dim)
    raise ValueError(f"Unknown store_backend: {backend!r} (use 'memory' or 'pgvector')")
