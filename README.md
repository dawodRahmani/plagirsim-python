# Plagiarism â€” Layer 2 (Python) service

Semantic / paraphrase-detection microservice (FastAPI). It embeds document text into
vectors, stores them, and answers "what past documents does this thesis resemble in
meaning?". Verbatim (copy-paste) detection and the corpus of record live in the NestJS
app â€” see [`docs/nestjs-integration-guide.md`](docs/nestjs-integration-guide.md).

Current state and roadmap: see [`PROGRESS.md`](PROGRESS.md).

## Quick start (Windows / PowerShell)

```powershell
# from backend/
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Open http://127.0.0.1:8000/docs for the interactive API, or run the offline check:

```powershell
.venv\Scripts\python.exe scripts\smoke_test.py
```

> Runs with a **fake embedder** and **in-memory store** by default â€” no AI model, no
> database. Flip `EMBEDDER_BACKEND` / `STORE_BACKEND` (see `.env.example`) to go real.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | model, dim, documents indexed |
| POST | `/v1/documents` | index one document `{id, lang?, text}` |
| DELETE | `/v1/documents/{id}` | remove a document |
| POST | `/v1/check` | paraphrase matches for `{text, threshold?, exclude_id?, top_k?}` |

