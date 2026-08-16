"""Drop the embeddings table so it is recreated at the current EMBEDDING_DIM.

Run this after changing the model / EMBEDDING_DIM in .env, then restart the service and
re-index your documents (vectors from a different model are not comparable to old ones).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg  # noqa: E402

from app.config import get_settings  # noqa: E402

s = get_settings()
if not s.database_url:
    raise SystemExit("DATABASE_URL not set")

with psycopg.connect(s.database_url, autocommit=True) as conn:
    conn.execute("DROP TABLE IF EXISTS embeddings")

print(f"Dropped 'embeddings'. Restart the service; it will recreate it at VECTOR({s.embedding_dim}).")
print("Then re-index all documents.")
