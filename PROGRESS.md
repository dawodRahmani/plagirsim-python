# Backend (Python Layer-2 service) â€” Progress Log

Semantic / paraphrase-detection service for the plagiarism system. This is **Layer 2**
only (the ML side). Layer 1 (verbatim fingerprinting) + the corpus of record live in the
NestJS app. Full contract: [`docs/nestjs-integration-guide.md`](docs/nestjs-integration-guide.md).

---

## Status â€” 2026-08-07

**LIVE with the real model.** MiniLM (`paraphrase-multilingual-MiniLM-L12-v2`, 384-dim) is
active, persisting to Neon Postgres (pgvector). Real paraphrase detection verified
end-to-end. Model is swappable via `.env` (see "Pluggable points").

### Done
- [x] `backend/` folder + Python 3.13 venv (`.venv/`)
- [x] Installed deps: fastapi, uvicorn[standard], pydantic-settings, httpx,
      psycopg[binary], psycopg-pool (NO `sentence-transformers` / `torch` yet)
- [x] FastAPI endpoints:
      `GET /health`, `POST /v1/documents`, `DELETE /v1/documents/{id}`, `POST /v1/check`,
      `GET /v1/documents` (list), `GET /view` (HTML dashboard)
- [x] `X-API-Key` auth (disabled when `API_KEY` is empty)
- [x] Error responses shaped as `{"error": {"code", "message"}}` per the contract
- [x] Sentence chunking with char offsets (naive; see TODO)
- [x] Pluggable **embedder**: `FakeEmbedder` + `SentenceTransformerEmbedder`
      â€” **MiniLM active** (384-dim), cached locally, does real semantic matching
- [x] Pluggable **vector store**: `InMemoryVectorStore` + **`PgVectorStore` (Neon)**
- [x] **Connected to Neon** â€” `.env` has `STORE_BACKEND=pgvector` + `DATABASE_URL`.
      Auto-creates `vector` extension (0.8.1), `embeddings` table, and HNSW cosine index.
- [x] `.env` loads by absolute path (works regardless of the current working directory)
- [x] Verified **real persistence**: `scripts/check_db.py` reads rows straight from Neon
      in a fresh process (data survives restarts, not just in-memory)

### Verified behaviour
```
smoke_test.py -> index 2 docs, check matches doc 1 @ 1.0, doc 2 excluded, delete works
check_db.py   -> pgvector 0.8.1; embeddings rows persisted in Neon (doc_id 2 remained)
model_check.py-> MiniLM: paraphrase A~B 0.908, unrelated A~C -0.115, identical 1.000
e2e_neon.py   -> REAL model + Neon: paraphrase of doc 1001 matched @ 0.88, unrelated
                 doc 1002 ignored; test docs cleaned up
seed_and_check-> 5 sample docs indexed (KEPT in Neon); paraphrase of doc1 -> doc1 @0.85,
                 paraphrase of doc3 -> doc3 @0.88, unrelated -> no match
/view + /v1/documents -> both 200; dashboard renders, list returns 5 docs
```

**Neon currently holds 5 sample docs (ids 1â€“5)** from `seed_and_check.py`. Clear them
anytime with `scripts/reset_index.py` (drops the table; it recreates empty on next start).

### Scripts
- `scripts/smoke_test.py`     â€” full API flow (any backend)
- `scripts/check_db.py`       â€” inspect Neon (extension, rows, doc_ids)
- `scripts/model_check.py`    â€” model sanity check (paraphrase vs unrelated scores)
- `scripts/e2e_neon.py`       â€” real model + Neon paraphrase test
- `scripts/seed_and_check.py` â€” index several docs (kept) + run checks
- `scripts/reset_index.py`    â€” drop the embeddings table (after a model/dim change)

### Hosting
- `host_on_colab.ipynb` â€” run the API on Google Colab, exposed at a public URL via a free
  Cloudflare quick tunnel. Temporary (URL changes per run, dies on disconnect) â€” for a
  quick shared demo, not stable integration. Needs the repo on GitHub (set `REPO_URL`).
- For stable integration: run locally (`uvicorn`) or on the VPS; the friend can point
  NestJS at either, sharing the same Neon DB.

### Dashboard
`GET /view` â€” dark, RTL dashboard: stats (docs/model/dim), an **Add-document** form
(POSTs /v1/documents, auto-suggests the next id), a **Check** form (paste a thesis â†’ shows
matches side by side), and the **document list**. Refresh to update the list.

NOTE: `/view` needs a server started AFTER the route was added â€” if you see 404, you're
hitting a stale uvicorn. Restart with `--reload` so edits load automatically.

### Neon / database
- Shared serverless Postgres (Neon), region us-east-2. Python owns the `embeddings` table;
  NestJS will own its own tables in the SAME database (shared by document id).
- Credentials live in `backend/.env` (git-ignored) â€” also currently in `plan/plan.md`
  which IS committed; **rotate the Neon password later** and keep it out of git.

---

## File map

```
backend/
â”œâ”€ .venv/                 # virtual environment (gitignored)
â”œâ”€ requirements.txt       # core deps installed; future deps commented
â”œâ”€ .env.example           # copy to .env to override defaults
â”œâ”€ README.md              # how to run
â”œâ”€ PROGRESS.md            # this file
â”œâ”€ app/
â”‚  â”œâ”€ config.py           # Settings (env / .env) â€” backends, model, thresholds
â”‚  â”œâ”€ schemas.py          # request/response models = the wire contract
â”‚  â”œâ”€ chunking.py         # text -> ~3-sentence chunks with char offsets
â”‚  â”œâ”€ embeddings.py       # Embedder interface + Fake + SentenceTransformer
â”‚  â”œâ”€ store.py            # VectorStore interface + InMemory
â”‚  â”œâ”€ services.py         # Engine: index / delete / check
â”‚  â””â”€ main.py             # FastAPI routes, auth, error shaping, lifespan
â””â”€ scripts/
   â””â”€ smoke_test.py       # end-to-end test via fastapi TestClient (no model)
```

---

## How to run

From `backend/`:

```powershell
# dev server (auto-reload)
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
# then open http://127.0.0.1:8000/docs  (interactive Swagger UI)

# or just run the smoke test
.venv\Scripts\python.exe scripts\smoke_test.py
```

Config via env vars or a `.env` file (see `.env.example`). Everything has defaults; it
runs with nothing set.

---

## Pluggable points (how the placeholders get replaced)

| Concern | Now | Switch by |
|---|---|---|
| Embedder | `FakeEmbedder` (no download) | set `EMBEDDER_BACKEND=sentence-transformers`, add `sentence-transformers` to deps, allow the model to download |
| Vector store | **`PgVectorStore` on Neon** (or `memory`) | `STORE_BACKEND=memory` for a DB-free run; already on `pgvector` for Neon |

The rest of the code (routes, engine, schemas) doesn't change when these swap.

---

## TODO / open â€” decide as the app takes shape

- [x] ~~Download & wire the real model~~ â€” done: MiniLM (384-d) active on Python 3.13
      (torch installed fine). Can try mpnet (768-d) later: change `.env` + `reset_index.py`.
- [x] ~~Pick + implement the vector store~~ â€” done: pgvector on Neon.
- [ ] **Corpus rebuild path** â€” endpoint/script for NestJS to bulk re-index the corpus
      (the "sync / rebuild" flow), plus handling a model/dim change (table is `VECTOR(768)`).
- [ ] **Better chunker** â€” current one is a naive sentence splitter. Needs Dari/Pashto-
      aware sentence boundaries; decide final chunk size / overlap.
- [ ] **Threshold calibration** â€” 0.85 is a placeholder; calibrate on real Dari
      paraphrase pairs once we have them.
- [ ] **Persist / rebuild flow** â€” endpoint or script for NestJS to bulk re-index the
      corpus (the "sync / rebuild" path).
- [ ] **Score aggregation per source** â€” currently `max` passage score; may want a
      coverage-style metric like Layer 1.
- [ ] Decide deployment (same host as NestJS? container?) and the shared `API_KEY`.

## Known non-issues
- `StarletteDeprecationWarning: Using httpx with starlette.testclient ...` â€” harmless,
  only affects the TestClient used by the smoke test.
- Windows console needs UTF-8 to print Dari (`smoke_test.py` sets it; if running other
  scripts, `set PYTHONIOENCODING=utf-8`).

