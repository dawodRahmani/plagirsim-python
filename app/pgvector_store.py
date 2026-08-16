"""Postgres + pgvector implementation of VectorStore.

Persists chunk vectors in a Postgres table (works with Neon). Uses the text form of
vectors with an explicit `::vector` cast, so it needs only psycopg — no extra pgvector
Python package. The `vector` extension itself must be available server-side (Neon has it).

Table (created on startup):
    embeddings(doc_id, chunk_index, text, char_start, char_end, embedding vector(DIM))
    + HNSW cosine index for fast nearest-neighbour search.
"""

import psycopg
from psycopg_pool import ConnectionPool

from .store import Hit, StoredChunk, VectorStore


def _vec_literal(vec: list[float]) -> str:
    """Render a vector in pgvector's text format: [0.1,-0.2,...]."""
    return "[" + ",".join(repr(float(x)) for x in vec) + "]"


class PgVectorStore(VectorStore):
    def __init__(self, dsn: str, dim: int, table: str = "embeddings") -> None:
        self.dim = dim
        self.table = table

        # The vector extension must exist before anything references the vector type.
        with psycopg.connect(dsn, autocommit=True) as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")

        self.pool = ConnectionPool(dsn, min_size=1, max_size=4, kwargs={"autocommit": True}, open=False)
        self.pool.open()
        self._setup()

    def _setup(self) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {self.table} (
                    doc_id      BIGINT      NOT NULL,
                    chunk_index INT         NOT NULL,
                    text        TEXT        NOT NULL,
                    char_start  INT         NOT NULL,
                    char_end    INT         NOT NULL,
                    embedding   VECTOR({self.dim}) NOT NULL,
                    PRIMARY KEY (doc_id, chunk_index)
                )
                """
            )
            conn.execute(
                f"CREATE INDEX IF NOT EXISTS {self.table}_hnsw "
                f"ON {self.table} USING hnsw (embedding vector_cosine_ops)"
            )

    def upsert(self, doc_id: int, chunks: list[StoredChunk]) -> None:
        with self.pool.connection() as conn, conn.transaction():
            conn.execute(f"DELETE FROM {self.table} WHERE doc_id = %s", (doc_id,))
            if chunks:
                with conn.cursor() as cur:
                    cur.executemany(
                        f"INSERT INTO {self.table} "
                        f"(doc_id, chunk_index, text, char_start, char_end, embedding) "
                        f"VALUES (%s, %s, %s, %s, %s, %s::vector)",
                        [
                            (c.doc_id, c.chunk_index, c.text, c.char_start, c.char_end, _vec_literal(c.vector))
                            for c in chunks
                        ],
                    )

    def delete(self, doc_id: int) -> bool:
        with self.pool.connection() as conn:
            cur = conn.execute(f"DELETE FROM {self.table} WHERE doc_id = %s", (doc_id,))
            return cur.rowcount > 0

    def query(self, vector: list[float], top_k: int, exclude_id: int | None = None) -> list[Hit]:
        literal = _vec_literal(vector)
        sql = (
            f"SELECT doc_id, text, char_start, char_end, "
            f"1 - (embedding <=> %s::vector) AS score FROM {self.table}"
        )
        params: list = [literal]
        if exclude_id is not None:
            sql += " WHERE doc_id <> %s"
            params.append(exclude_id)
        sql += " ORDER BY embedding <=> %s::vector LIMIT %s"
        params.extend([literal, top_k])

        with self.pool.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [Hit(doc_id=r[0], text=r[1], char_start=r[2], char_end=r[3], score=float(r[4])) for r in rows]

    def document_count(self) -> int:
        with self.pool.connection() as conn:
            row = conn.execute(f"SELECT COUNT(DISTINCT doc_id) FROM {self.table}").fetchone()
        return int(row[0]) if row else 0

    def list_documents(self, limit: int = 200) -> list[dict]:
        sql = (
            f"SELECT e.doc_id, COUNT(*) AS chunks, "
            f"(SELECT text FROM {self.table} s WHERE s.doc_id = e.doc_id ORDER BY chunk_index LIMIT 1) AS sample "
            f"FROM {self.table} e GROUP BY e.doc_id ORDER BY e.doc_id LIMIT %s"
        )
        with self.pool.connection() as conn:
            rows = conn.execute(sql, (limit,)).fetchall()
        return [{"doc_id": r[0], "chunks": r[1], "sample": (r[2] or "")[:160]} for r in rows]
