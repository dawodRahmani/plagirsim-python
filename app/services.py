"""The engine: ties chunking + embedding + vector store into the three operations
NestJS calls — index, delete, check.
"""

from . import schemas
from .chunking import chunk_text
from .config import Settings
from .embeddings import Embedder, build_embedder
from .store import StoredChunk, VectorStore, build_store

# how many nearest chunks to pull per query chunk before thresholding
_HITS_PER_QUERY_CHUNK = 5


class Engine:
    def __init__(self, settings: Settings, embedder: Embedder, store: VectorStore) -> None:
        self.settings = settings
        self.embedder = embedder
        self.store = store

    def health(self) -> schemas.Health:
        return schemas.Health(
            status="ok",
            model=self.embedder.model_name,
            dim=self.embedder.dim,
            documents_indexed=self.store.document_count(),
            ready=True,
        )

    def index_document(self, doc: schemas.DocumentIn) -> schemas.IndexResult:
        chunks = chunk_text(doc.text, self.settings.chunk_sentences)
        vectors = self.embedder.embed([c.text for c in chunks]) if chunks else []
        stored = [
            StoredChunk(
                doc_id=doc.id,
                chunk_index=i,
                vector=vectors[i],
                text=chunks[i].text,
                char_start=chunks[i].char_start,
                char_end=chunks[i].char_end,
            )
            for i in range(len(chunks))
        ]
        self.store.upsert(doc.id, stored)
        return schemas.IndexResult(id=doc.id, chunks_indexed=len(stored), model=self.embedder.model_name)

    def delete_document(self, doc_id: int) -> schemas.DeleteResult:
        return schemas.DeleteResult(id=doc_id, deleted=self.store.delete(doc_id))

    def list_documents(self, limit: int = 200) -> list[schemas.DocumentSummary]:
        return [schemas.DocumentSummary(**d) for d in self.store.list_documents(limit)]

    def check(self, q: schemas.CheckIn) -> schemas.CheckResult:
        threshold = q.threshold if q.threshold is not None else self.settings.default_threshold
        top_k = q.top_k if q.top_k is not None else self.settings.top_k

        query_chunks = chunk_text(q.text, self.settings.chunk_sentences)
        by_doc: dict[int, list[schemas.Passage]] = {}

        if query_chunks:
            query_vectors = self.embedder.embed([c.text for c in query_chunks])
            for qc, qv in zip(query_chunks, query_vectors):
                for hit in self.store.query(qv, _HITS_PER_QUERY_CHUNK, exclude_id=q.exclude_id):
                    if hit.score < threshold:
                        continue
                    by_doc.setdefault(hit.doc_id, []).append(
                        schemas.Passage(
                            query_text=qc.text,
                            query_char_start=qc.char_start,
                            query_char_end=qc.char_end,
                            source_text=hit.text,
                            source_char_start=hit.char_start,
                            source_char_end=hit.char_end,
                            score=round(hit.score, 4),
                        )
                    )

        matches = [
            schemas.SourceMatch(
                source_doc_id=doc_id,
                score=max(p.score for p in passages),
                passages=passages,
            )
            for doc_id, passages in by_doc.items()
        ]
        matches.sort(key=lambda m: m.score, reverse=True)
        return schemas.CheckResult(model=self.embedder.model_name, matches=matches[:top_k])


def build_engine(settings: Settings) -> Engine:
    return Engine(settings, build_embedder(settings), build_store(settings))
