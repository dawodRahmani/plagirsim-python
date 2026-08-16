"""Embedders: turn text into unit vectors. Pluggable via settings.embedder_backend.

- FakeEmbedder: deterministic placeholder, NO model download. Same text -> same vector
  (cosine 1.0), different text -> ~orthogonal. Lets us test the whole API before the real
  model is added. It is NOT semantic — it cannot detect paraphrase.
- SentenceTransformerEmbedder: the real multilingual model. Requires the
  `sentence-transformers` package (not installed yet — see PROGRESS.md).
"""

import hashlib
import math
import random
from abc import ABC, abstractmethod


def _l2_normalize(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v))
    if norm == 0.0:
        return v
    return [x / norm for x in v]


class Embedder(ABC):
    model_name: str
    dim: int

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one unit vector per input text, in order."""
        ...


class FakeEmbedder(Embedder):
    """Deterministic stand-in. Vector is seeded by a hash of the text."""

    def __init__(self, dim: int = 768, model_name: str = "fake-deterministic"):
        self.dim = dim
        self.model_name = model_name

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
            rng = random.Random(seed)
            v = [rng.gauss(0.0, 1.0) for _ in range(self.dim)]
            out.append(_l2_normalize(v))
        return out


class SentenceTransformerEmbedder(Embedder):
    """Real model. Loading it downloads weights on first use — do that deliberately."""

    def __init__(self, model_name: str, dim: int | None = None):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - exercised only once deps are added
            raise RuntimeError(
                "sentence-transformers is not installed. Run "
                "`pip install sentence-transformers` and allow the model to download. "
                "See PROGRESS.md."
            ) from exc

        self._model = SentenceTransformer(model_name)
        self.model_name = model_name
        # method was renamed get_sentence_embedding_dimension -> get_embedding_dimension
        get_dim = getattr(self._model, "get_embedding_dimension", None) or self._model.get_sentence_embedding_dimension
        self.dim = dim or get_dim()

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [[float(x) for x in vec] for vec in vectors]


def build_embedder(settings) -> Embedder:
    backend = settings.embedder_backend
    if backend == "fake":
        return FakeEmbedder(dim=settings.embedding_dim)
    if backend == "sentence-transformers":
        return SentenceTransformerEmbedder(settings.model_name, settings.embedding_dim)
    raise ValueError(f"Unknown embedder_backend: {backend!r}")
