"""Inspect the Neon database directly (fresh connection = proves persistence)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg  # noqa: E402

from app.config import get_settings  # noqa: E402

s = get_settings()
print(f"store_backend={s.store_backend}  dim={s.embedding_dim}")

with psycopg.connect(s.database_url, autocommit=True) as conn:
    ext = conn.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()
    print("pgvector extension:", ext[0] if ext else "NOT INSTALLED")

    rows = conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]
    docs = conn.execute("SELECT DISTINCT doc_id FROM embeddings ORDER BY doc_id").fetchall()
    print(f"embeddings rows: {rows}")
    print("doc_ids present:", [d[0] for d in docs])
