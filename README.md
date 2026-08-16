# Plagiarism — Layer 2 (Python) service

Semantic / paraphrase-detection microservice (FastAPI). It embeds document text into
vectors, stores them in Postgres (pgvector), and answers "what past documents does this
thesis resemble in meaning?". Verbatim copy-paste detection and the corpus of record
live in the NestJS app.

- **Integration contract (for NestJS):** [docs/nestjs-integration-guide.md](docs/nestjs-integration-guide.md)
- **Plain-language overview with diagrams:** [docs/how-fastapi-works.html](docs/how-fastapi-works.html)
- **Status / roadmap:** [PROGRESS.md](PROGRESS.md)

## Setup

```bash
# 1. virtualenv
python -m venv .venv
#   Windows:       .venv\Scripts\activate
#   macOS / Linux: source .venv/bin/activate

# 2. install
pip install -r requirements.txt

# 3. configure: copy the example and fill in your Postgres (Neon) URL
cp .env.example .env          # Windows: copy .env.example .env
#   edit .env -> set DATABASE_URL=...  (and API_KEY if you want auth)

# 4. run
uvicorn app.main:app --reload --port 8000
```

Then open:
- http://127.0.0.1:8000/view — dashboard (add documents, run checks)
- http://127.0.0.1:8000/docs — interactive API docs

The first `/check` loads the model into memory (a few seconds); fast afterward.

## Endpoints

| Method + path | Purpose |
|---|---|
| `GET /health` | model, dimension, #docs |
| `POST /v1/documents` | index a document `{id, lang?, text}` |
| `GET /v1/documents` | list indexed documents |
| `DELETE /v1/documents/{id}` | remove a document |
| `POST /v1/check` | paraphrase matches for `{text, threshold?, exclude_id?, top_k?}` |
| `GET /view` | HTML dashboard |

## Notes

- Both this service and NestJS connect to the **same** Postgres DB (shared by document id).
- Set `EMBEDDER_BACKEND=fake` in `.env` to run without downloading the model (wiring tests only).
- Quick demo host: open `host_on_colab.ipynb` in Google Colab.
