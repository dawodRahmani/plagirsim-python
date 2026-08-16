"""Request/response models — the wire contract with NestJS.

Mirrors plan/nestjs-integration-guide.md §3.3 / §5.
"""

from pydantic import BaseModel, ConfigDict


class _Base(BaseModel):
    # Responses carry a "model" field; disable pydantic's protected "model_" namespace.
    model_config = ConfigDict(protected_namespaces=())


# ---- requests ----

class DocumentIn(_Base):
    """POST /v1/documents — index one corpus document."""
    id: int                       # NestJS's document id — the shared key
    lang: str | None = None
    text: str


class CheckIn(_Base):
    """POST /v1/check — find paraphrase matches for one thesis."""
    text: str
    threshold: float | None = None    # falls back to server default
    exclude_id: int | None = None     # don't match a doc against itself
    top_k: int | None = None          # max source docs to return


# ---- responses ----

class IndexResult(_Base):
    id: int
    chunks_indexed: int
    model: str


class DeleteResult(_Base):
    id: int
    deleted: bool


class Passage(_Base):
    query_text: str
    query_char_start: int
    query_char_end: int
    source_text: str
    source_char_start: int
    source_char_end: int
    score: float


class SourceMatch(_Base):
    source_doc_id: int
    score: float                  # best passage score for this source
    passages: list[Passage]


class CheckResult(_Base):
    model: str
    matches: list[SourceMatch]


class Health(_Base):
    status: str
    model: str
    dim: int
    documents_indexed: int
    ready: bool


class DocumentSummary(_Base):
    doc_id: int
    chunks: int
    sample: str
