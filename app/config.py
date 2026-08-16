"""Runtime configuration, loaded from environment / .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve .env next to the backend/ root, so it loads regardless of the working directory.
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        protected_namespaces=(),  # allow field names starting with "model_"
    )

    app_name: str = "Plagiarism Layer-2 Service"

    # Auth: if set, every /v1 endpoint requires header `X-API-Key: <api_key>`.
    # Empty/None disables auth (dev).
    api_key: str | None = None

    # Pluggable components — swap without touching the rest of the code.
    embedder_backend: str = "fake"          # fake | sentence-transformers
    store_backend: str = "memory"           # memory | pgvector

    # Required when store_backend == "pgvector" (e.g. a Neon connection string).
    database_url: str | None = None

    # Real model settings (used when embedder_backend == "sentence-transformers").
    model_name: str = "paraphrase-multilingual-mpnet-base-v2"
    embedding_dim: int = 768

    # Matching + chunking knobs.
    default_threshold: float = 0.85
    chunk_sentences: int = 3
    top_k: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
