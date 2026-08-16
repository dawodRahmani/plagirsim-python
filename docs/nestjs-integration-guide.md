# Plagiarism System — Integration Guide for the NestJS Developer

**Audience:** the developer building the NestJS service.
**Purpose:** define exactly what you build, what the Python service builds, and the
contract between them, so both sides can work in parallel without surprises.

**Status of this document:** the contract below is the agreed starting point. The
Python (FastAPI) service is written against it. If you need to change a field, tell
the Python side first — treat §5 as a shared, versioned interface.

---

## 0. TL;DR — who owns what

| Concern | Owner |
|---|---|
| Receiving the thesis from the user (paste text / file upload) | **NestJS** |
| Text extraction (PDF/DOCX → text), if you accept files | **NestJS** (or defer — see §2.1) |
| Dari/Pashto normalization | **NestJS** |
| **Fingerprinting (winnowing)** | **NestJS** |
| The corpus database (all past theses) | **NestJS** |
| **Verbatim matching** (hash lookup, span merge, coverage %) | **NestJS** |
| Building the report + the review UI | **NestJS** |
| **Layer 2: semantic / paraphrase detection (model + vector index)** | **Python (FastAPI)** |

**One sentence:** NestJS owns the product, the corpus of record, and all verbatim
(Layer 1) logic; Python is a **self-contained Layer-2 engine** that keeps its own vector
index of the corpus's *meaning* and answers "what past documents does this thesis
resemble?" Python stores vectors keyed by NestJS's document ids, but **NestJS stays the
system of record** for the documents themselves — Python's index can always be rebuilt
from it.

---

## 1. Architecture

```
                        ┌───────────────────────── NestJS (owns everything) ─────────────────────────┐
 user pastes/uploads ──►│ 1. INTAKE     text in                                                       │
 thesis                 │ 2. NORMALIZE  Dari/Pashto → canonical word array + position map             │
                        │ 3. FINGERPRINT shingle(K=5) → crc32 → winnow(W=4) → {hash,pos}[]            │
                        │ 4. STORE      documents + fingerprints (hash index)  ◄── corpus grows here  │
                        │ 5. MATCH      hash lookup vs corpus → group by doc → merge spans → coverage% │
                        │                                                                             │
                        │ 6. LAYER 2 ───────────────► POST /v1/check ──────────► ┌──── Python ────┐   │
                        │    send the thesis text                               │ FastAPI        │   │
                        │    get paraphrase matches ◄─────── matches ───────────│ model + vector │   │
                        │                                                       │ index (corpus) │   │
                        │ 7. REPORT     verbatim matches + paraphrase matches   └────────────────┘   │
                        │               side by side, "machine surfaces, human decides"              │
                        └────────────────────────────────────────────────────────────────────────────┘
```

Two independent detection layers, reported separately:

- **Layer 1 — verbatim / lightly-edited copying.** Deterministic fingerprinting. This
  is the bulk of your work and catches the majority of real plagiarism. **Ship it first.**
- **Layer 2 — paraphrase / translation.** Neural embeddings via the Python service.
  Add after Layer 1 works. Always labelled "possibly reworded — verify manually."

---

## PART A — What you (NestJS) build

You are re-implementing an engine that already exists in PHP in this repo. **That PHP
code is your reference specification** — port its behaviour to TypeScript. Files:

| Concept | Reference file (this repo) |
|---|---|
| Normalization ruleset | `app/Services/Similarity/DariTextNormalizer.php` |
| Fingerprinting | `app/Services/Similarity/Fingerprinter.php` |
| Span merging + coverage | `app/Services/Similarity/SpanMerger.php` |
| Matching / report assembly | `app/Services/Similarity/SimilarityChecker.php` |
| DB schema | `database/migrations/2026_07_10_000001_create_documents_table.php` and `..._000002_create_fingerprints_table.php` |

### 2.1 Intake

V1 recommendation: **accept pasted text** (a large textarea). This removes PDF/OCR
work entirely. Only add file upload/extraction later if required. If you do accept
files, extraction (PDF→text) is a separate concern and Python's PyMuPDF/Tesseract is
better at Persian PDFs than any Node library — but that's a *future* Python endpoint,
not part of this contract.

### 2.2 Normalization (exact ruleset — Layer 1 only)

Normalization erases cosmetic variation so that *exact* word comparison works. Applied
in this order (port from `DariTextNormalizer.php`):

1. **Unicode NFKC** first (so ligatures pasted from PDFs decompose). In Node: `s.normalize('NFKC')`.
2. **Letter unification:** `ي ى ئ → ی`, `ك → ک`, `ة → ه`, `أ إ آ ٱ → ا`, `ؤ → و`.
3. **Digit unification:** Arabic-Indic `٠-٩` and Persian `۰-۹` → ASCII `0-9`.
4. **Remove** diacritics `ً ٌ ٍ َ ُ ِ ّ ْ ٰ ٓ ٔ ٕ`, kashida `ـ`, and zero-width /
   directional marks `U+200C U+200D U+200E U+200F U+200B U+FEFF U+00AD U+061C`.
   (ZWNJ is **removed**, so `می‌رود` → `میرود` — one word. Pick this policy and never change it.)
5. **Word boundary:** any character that is *not* a letter or number (`\p{L}\p{N}`)
   ends the current word — this strips all punctuation (Latin and `؟ ، ؛ « »`).
6. **Drop the letter `ا` (alef) *inside* tokens** — but keep it in the position map
   (see §2.4). This makes PDF visual-order corruption (`تحولات` vs `تحوالت`) match.
   ⚠️ This is deliberately *destructive*: the resulting tokens are **matching tokens,
   not readable text.** Do NOT send these to Python for embeddings (see §3.2).
7. **Lowercase** any Latin letters.

Output is a `NormalizedDocument`:

```ts
interface NormalizedDocument {
  words: string[];                 // matching tokens, in order
  offsets: Array<[number, number]>; // per word: [start, end) code-point offsets into the NFKC text
  original: string;                 // the NFKC text (for slicing display passages)
}
```

**Do NOT add** synonym mapping or stop-word removal. For documents, the raw word
sequence — stop words included — is what makes a copied sentence identifiable.

### 2.3 Fingerprinting (winnowing)

Parameters — **must stay fixed** across your corpus and your queries:

```
K = 5   // words per shingle (k-gram)
W = 4   // winnowing window (hashes per window)
```

Guarantee: any copied run of at least `K + W − 1 = 8` consecutive words always shares
a fingerprint. Shorter matches are missed by design (8 shared words is where real
plagiarism starts; 5 is coincidence).

Faithful TypeScript port of `Fingerprinter.php`:

```ts
import { str as crc32str, buf as crc32buf } from 'crc-32';

// PHP crc32 hashes the UTF-8 BYTES and returns an UNSIGNED 32-bit int.
// crc-32 returns a SIGNED int, so coerce with >>> 0.
const crc32u = (s: string) => crc32buf(Buffer.from(s, 'utf8')) >>> 0;

const K = 5, W = 4;

interface FP { hash: number; pos: number }

function fingerprint(words: string[]): FP[] {
  const n = words.length;
  if (n === 0) return [];

  const hashes: FP[] = [];
  if (n < K) {
    hashes.push({ hash: crc32u(words.join(' ')), pos: 0 });
  } else {
    for (let i = 0; i <= n - K; i++) {
      hashes.push({ hash: crc32u(words.slice(i, i + K).join(' ')), pos: i });
    }
  }

  const m = hashes.length;
  if (m <= W) return [minOf(hashes, 0, m)];

  const selected = new Map<string, FP>();
  for (let i = 0; i + W <= m; i++) {
    const min = minOf(hashes, i, W);
    selected.set(`${min.pos}:${min.hash}`, min); // dedupe by (pos,hash)
  }
  return [...selected.values()];
}

// minimum hash in window; TIES → RIGHTMOST (note the <=)
function minOf(h: FP[], off: number, len: number): FP {
  let best = off;
  for (let j = off + 1; j < off + len; j++) {
    if (h[j].hash <= h[best].hash) best = j;
  }
  return h[best];
}
```

The tie-break (`<=`, rightmost wins) matters — get it wrong and your corpus and query
fingerprints diverge and stop matching.

### 2.4 Position map (needed for the side-by-side report)

`offsets[i] = [start, end)` are code-point offsets of word *i* into the NFKC text. To
show a matched passage from words `from..to`, slice the original NFKC text from
`offsets[from][0]` to `offsets[to][1]`. (See `NormalizedDocument::slice()`.) Store the
NFKC text with each document so you can render passages later.

### 2.5 Storage schema (your DB — Postgres in production)

Model it however you like (Prisma/TypeORM); the reference shape:

```
documents(
  id, source_type('submission'|'archive'), title, author, university, year,
  lang('da'|'ps'), content (the text, for passage display), word_count,
  status('queued'|'processing'|'ready'|'failed'), error, created_by, timestamps
)

fingerprints(
  hash        BIGINT NOT NULL,   -- unsigned crc32 fits in BIGINT
  document_id BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  pos         INT    NOT NULL,   -- word index of the shingle start
  INDEX (hash)                   -- THE index; every check is a lookup on it
)
```

**Scale note:** ~10,000-word thesis → ~2,500 fingerprint rows (W=4). 30,000 archive
docs ≈ 75M rows ≈ 3–4 GB with indexes. **Use PostgreSQL**, not SQLite, in production.
SQLite is fine only for local dev with a few hundred docs. Write DB-portable code.

### 2.6 Matching (port of `SimilarityChecker.php`)

To check a document against the corpus:

1. Normalize + fingerprint the query → `{hash, pos}[]`. Build `queryByHash: hash → pos[]`.
2. **Retrieve:** look up matching hashes in `fingerprints` (chunk the `WHERE hash IN (…)`
   at ~500 hashes per query for portability), joined to `documents`, excluding the
   query's own id, only `status = 'ready'`. Group hits by `document_id`; each hit is
   `{ q: queryPos, s: sourcePos }`.
3. **Noise floor:** drop any source with `< 5` matching hashes.
4. **Top sources:** keep the top `20` sources by hit count.
5. **Span merge, per source:** from the query positions, merge into spans:
   ```
   GAP      = 30   // matches within 30 words join the same span
   MIN_SPAN = 15   // drop spans shorter than 15 words
   span length     = last_pos − first_pos + K
   coverage        = Σ span lengths / word_count × 100   (capped at 100, 2 decimals)
   ```
   Do the same on the source side so the report shows both passages aligned.
6. **Overall coverage:** merge *all* matched query positions across all sources into
   one set of spans and compute coverage against the query word count.

### 2.7 The report object NestJS produces (Layer 1)

```jsonc
{
  "coverage": 37.42,                 // % of query words inside any matched span
  "sources": [
    {
      "document_id": 42,
      "title": "…", "author": "…", "university": "…", "year": "1402",
      "source_type": "archive",
      "matched_words": 512,
      "coverage": 21.3,              // this source's share
      "spans": [
        {
          "q_from": 100, "q_to": 140,   // word indices in the query
          "s_from": 88,  "s_to": 130,   // word indices in the source
          "q_text": "…passage from the query…",
          "s_text": "…passage from the source…"
        }
      ]
    }
  ]
}
```

**Philosophy (keep it):** the machine surfaces, the human decides. Show coverage to a
reviewer; never auto-reject.

### 2.8 Consistency rules & gotchas (read this twice)

- **Same normalizer + fingerprinter for corpus AND queries.** Since NestJS fingerprints
  both, you only need *internal* consistency — you do **not** need bit-for-bit parity
  with the PHP `crc32`, **unless** you plan to reuse a fingerprint index generated by
  another language. If you re-index the corpus in NestJS from scratch, ignore PHP's
  exact hash values and just be consistent with yourself.
- **crc32 is unsigned + byte-based.** Coerce `>>> 0` and hash UTF-8 bytes (`Buffer`),
  or Persian text will hash differently than you expect. Store as `BIGINT`.
- **Never change K, W, or the ZWNJ/alef policy after you've built the index** — it
  invalidates every stored fingerprint. If you must, re-index everything.
- **Fingerprint tokens ≠ display text.** Keep the original (NFKC) text for the report;
  the token array is only for hashing.

---

## PART B — The Python service (Layer 2)

### 3.1 What it is

A **self-contained semantic engine.** It loads a multilingual sentence-embedding model
AND keeps its own **vector index** of the corpus. NestJS treats it as a black box —
"index this document" / "check this document" — and never touches vectors itself.

- **Stores:** for each document, the vectors (and the chunk text + char offsets) of its
  chunks, keyed by the **document id that NestJS assigns** — the shared key between the
  two systems.
- **Does NOT store** the authoritative record. NestJS is the **system of record** (id,
  title, author, text). Python only holds *derived* data; if it ever drifts, NestJS
  re-indexes and Python rebuilds. Think of Python like a search index (e.g.
  Elasticsearch) beside the main DB, keyed by the main DB's ids.
- **Vector store:** an implementation detail we pick at build time. The system is
  **online with a central server**, so a server-based store is fine — **pgvector** (a
  Postgres table Python owns) or **Qdrant**; an embedded store (Chroma/FAISS) also works.
  The vector index lives in Python (not NestJS) for architectural reasons: it keeps all
  embedding/vector concerns with the ML developer, mirrors Layer 1 (each layer owns its
  own index + matching), and lets Python return finished matches instead of leaking raw
  vectors across the boundary.

Why embeddings: fingerprinting can't catch reworded text (no exact words shared). A
sentence-embedding model maps a sentence to a vector so paraphrases land close together
— even across languages (a Dari thesis translated from English). Cosine similarity above
a threshold ≈ "these two passages mean the same thing."

### 3.2 The text you send — important

Send **readable sentence text**, NOT your Layer-1 matching tokens. The alef-stripped,
punctuation-removed token array from §2.2 would confuse the model, which was trained on
natural text. Light cleanup only (whitespace collapse is fine; the letter/digit
unification from §2.2 steps 2–3 is OK) — but **keep words and sentence structure intact.**

**Chunking** (into ~3-sentence chunks with char offsets) is owned by **Python** in this
design — it stores the chunks anyway, so it also returns their text + offsets in match
results, and NestJS never re-derives anything. (If you'd rather chunk on the NestJS side
and send `chunks: [...]`, that's fine too — see §6.)

### 3.3 Endpoints (the contract)

Base URL example: `http://127.0.0.1:8000`. JSON. Version prefix `/v1`. Auth via
`X-API-Key` shared secret.

#### `GET /health`
```json
{ "status": "ok", "model": "paraphrase-multilingual-mpnet-base-v2", "dim": 768,
  "documents_indexed": 12840, "ready": true }
```

#### `POST /v1/documents`  ← index a corpus document

Called whenever NestJS adds a document to the archive (or wants a checked submission
kept). Python chunks, embeds, and stores the vectors under `id`. **Upsert:** re-sending
the same `id` replaces that document's vectors, so re-indexing is safe.

Request:
```json
{
  "id": 42,                       // NestJS's document id — the shared key
  "lang": "da",                   // optional
  "text": "متن کامل سند ..."       // full readable text
}
```
Response:
```json
{ "id": 42, "chunks_indexed": 137, "model": "paraphrase-multilingual-mpnet-base-v2" }
```

#### `DELETE /v1/documents/{id}`  ← remove a document (keep Python in sync)
```json
{ "id": 42, "deleted": true }
```

#### `POST /v1/check`  ← the main call: find paraphrase matches

NestJS sends the thesis under review. Python embeds it, searches its vector index, and
returns the passages semantically close to stored documents.

Request:
```json
{
  "text": "متن پایان‌نامه دانشجو ...",   // the thesis being checked
  "threshold": 0.85,                      // optional; server has a sensible default
  "exclude_id": 42,                       // optional: don't match a doc against itself
  "top_k": 5                              // optional: max number of source docs to return
}
```
Response:
```json
{
  "model": "paraphrase-multilingual-mpnet-base-v2",
  "matches": [
    {
      "source_doc_id": 88,                // NestJS joins this to its own metadata
      "score": 0.91,                      // best passage score for this source
      "passages": [
        {
          "query_text":  "…the reworded passage from the thesis…",
          "query_char_start": 5120, "query_char_end": 5384,
          "source_text": "…the original passage…",
          "source_char_start": 2210, "source_char_end": 2470,
          "score": 0.91
        }
      ]
    }
  ]
}
```

`source_doc_id` is NestJS's own id — it joins that back to title/author/university/year
for the report. Python returns text + char offsets so NestJS can highlight directly.

### 3.4 How NestJS uses it

1. **On archive import / keeping a submission:** `POST /v1/documents {id, text}`
   (fire-and-forget; can be queued). On delete: `DELETE /v1/documents/{id}`. **This is
   the sync** — every add/update/delete in NestJS is echoed to Python, so its index always
   mirrors the corpus. If they ever drift, re-POST the whole corpus to rebuild.
2. **On check:** `POST /v1/check {text}` → render `matches` in the report **separately**
   from Layer-1 verbatim hits, labelled "possibly reworded — verify manually."
3. NestJS never does vector math and never needs pgvector. It only joins `source_doc_id`
   to its `documents` table for metadata.

### 3.5 How much data in / out (your original question, answered)

**Input = one document's text. Output = a short list of matches.** There is no fixed
"number of documents" per request — it's always one thesis in, matches out.

| Call | Request body | Response body |
|---|---|---|
| `POST /v1/documents` | one document's text, ~60–120 KB for a 10k-word thesis (gzip it) | tiny ack `{id, chunks_indexed}` |
| `POST /v1/check` | one thesis's text, same size | only matched passages — a few sources × a few passages, typically a few KB |

**Vectors never cross the wire** — they stay inside Python's index (768 floats × ~137
chunks per doc ≈ ~400 KB/doc on disk). Enable **gzip** on the HTTP client for the text
bodies. Very large theses can be sent in parts, but one request per document is normal.

### 3.6 Cross-cutting contract details

- **Model:** default `paraphrase-multilingual-mpnet-base-v2` (768-dim, best quality for
  Persian). Alternatives: `paraphrase-multilingual-MiniLM-L12-v2` (384-dim, ~2× faster,
  smaller) or `LaBSE` (768-dim, strongest cross-lingual). Active model + `dim` are shown
  in `/health` — NestJS shouldn't care about `dim` at all now (it never sees vectors).
- **Threshold:** default 0.82–0.88, overridable per `check` request; calibrate on real
  Dari pairs. This threshold is the whole game — too low = false positives on formulaic
  academic prose.
- **State:** Python is **stateful** (owns the vector index). Back up its store; it can
  always be rebuilt by having NestJS re-`POST /v1/documents` the whole corpus.
- **Versioning:** `/v1` prefix. Any breaking change → `/v2`, both sides agree first.
- **Auth (local/offline):** `X-API-Key: <token>` header, checked by Python; in env on
  both sides.
- **Errors:** `400` malformed input, `404` unknown id (delete/exclude), `503` while the
  model is still loading (check `/health` first). Body:
  `{ "error": { "code": "...", "message": "..." } }`.
- **Timeouts & idempotency:** first request after boot is slow (model load) — set a
  generous client timeout (~60s) and call `/health` on startup. Re-indexing a doc
  (same `id`) is an idempotent upsert; `check` is read-only.

---

## 4. End-to-end flows

**Indexing a corpus document (NestJS):**
```
receive text → normalize → fingerprint → store documents + fingerprints   (Layer 1)
             → POST /v1/documents {id, text} to Python                     (Layer 2)
             → status = ready
```

**Checking a submission (NestJS):**
```
receive text → normalize → fingerprint
   ├─ Layer 1: hash lookup vs fingerprints → group by doc → merge spans → coverage%
   └─ Layer 2: POST /v1/check {text} → Python returns paraphrase matches
→ merge into one report (verbatim + paraphrase, shown separately) → reviewer UI
```

---

## 5. Contract summary (single source of truth)

| Item | Value |
|---|---|
| Transport | HTTP/JSON, base `/v1`, gzip enabled |
| Auth | `X-API-Key` shared secret |
| Index endpoint | `POST /v1/documents` — `{id, lang?, text}` → `{id, chunks_indexed, model}` |
| Delete endpoint | `DELETE /v1/documents/{id}` → `{id, deleted}` |
| Check endpoint | `POST /v1/check` — `{text, threshold?, exclude_id?, top_k?}` → `{model, matches:[{source_doc_id, score, passages:[{query_text, query_char_start, query_char_end, source_text, source_char_start, source_char_end, score}]}]}` |
| Health | `GET /health` → `{status, model, dim, documents_indexed, ready}` |
| Shared key | NestJS's document `id` (Python is keyed by it) |
| Default model | `paraphrase-multilingual-mpnet-base-v2` (768-dim) |
| Similarity threshold | 0.82–0.88 (Python applies it; calibrate) |
| Python state | **stateful** — owns the corpus vector index; NestJS is system of record, can rebuild it |
| Vector store | Python owns it — server-based (pgvector / Qdrant) or embedded (Chroma / FAISS); final choice at build time |

---

## 6. Decisions still open (let's agree before coding the Python side)

1. **Confirm the model** (`mpnet-base-v2` @768 for quality vs `MiniLM-L12-v2` @384 for
   speed/size). Affects the vector store size and latency.
2. **Vector store engine:** pgvector vs Qdrant vs Chroma/FAISS. Since the system is online
   with a server, recommend **pgvector** (reuse Postgres) or **Qdrant** (purpose-built);
   Chroma/FAISS also fine to start.
3. **Chunking owner:** proposed **Python** (it stores chunks and returns their text +
   offsets). Alternative: NestJS pre-splits and sends `chunks: [...]`.
4. **Threshold calibration:** needs a handful of real Dari paraphrase pairs to tune —
   collect these during testing.
5. **File upload / PDF extraction:** in scope for V1, or paste-text only? (If files are
   needed, Python's PyMuPDF/Tesseract is the natural home — a future `/extract` endpoint.)

---

## Appendix A — FastAPI skeleton (reference for the Python side)

Stateful Layer-2 engine using an embedded Chroma store. Illustrative — the real service
needs a Persian-aware sentence splitter, auth, and error handling.

```python
# pip install fastapi uvicorn sentence-transformers chromadb
import re
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer
import chromadb

MODEL_NAME = "paraphrase-multilingual-mpnet-base-v2"
model = SentenceTransformer(MODEL_NAME)          # loads once at boot
DIM = model.get_sentence_embedding_dimension()   # 768
db = chromadb.PersistentClient(path="./vector_store")
col = db.get_or_create_collection("corpus", metadata={"hnsw:space": "cosine"})
app = FastAPI()

def chunks_of(text: str, size: int = 3):
    """Naive ~3-sentence chunks with char spans. Replace with a Persian-aware splitter."""
    sents = [(m.start(), m.end(), m.group().strip())
             for m in re.finditer(r"[^.!؟\n]+[.!؟\n]?", text) if m.group().strip()]
    for i in range(0, len(sents), size):
        grp = sents[i:i + size]
        yield " ".join(s[2] for s in grp), grp[0][0], grp[-1][1]

@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_NAME, "dim": DIM,
            "documents_indexed": col.count(), "ready": True}

class DocIn(BaseModel):
    id: int
    lang: str | None = None
    text: str

@app.post("/v1/documents")
def index_doc(doc: DocIn):
    col.delete(where={"doc_id": doc.id})                 # upsert
    ids, embs, metas, docs = [], [], [], []
    for j, (text, cs, ce) in enumerate(chunks_of(doc.text)):
        ids.append(f"{doc.id}:{j}")
        embs.append(model.encode(text, normalize_embeddings=True).tolist())
        metas.append({"doc_id": doc.id, "char_start": cs, "char_end": ce})
        docs.append(text)
    if ids:
        col.add(ids=ids, embeddings=embs, metadatas=metas, documents=docs)
    return {"id": doc.id, "chunks_indexed": len(ids), "model": MODEL_NAME}

@app.delete("/v1/documents/{doc_id}")
def delete_doc(doc_id: int):
    col.delete(where={"doc_id": doc_id})
    return {"id": doc_id, "deleted": True}

class CheckIn(BaseModel):
    text: str
    threshold: float = 0.85
    exclude_id: int | None = None
    top_k: int = 5

@app.post("/v1/check")
def check(q: CheckIn):
    by_doc: dict[int, list] = {}
    for text, cs, ce in chunks_of(q.text):
        emb = model.encode(text, normalize_embeddings=True).tolist()
        res = col.query(query_embeddings=[emb], n_results=5,
                        include=["metadatas", "documents", "distances"])
        for meta, sdoc, dist in zip(res["metadatas"][0], res["documents"][0], res["distances"][0]):
            score = 1 - dist                             # cosine distance → similarity
            if score < q.threshold:
                continue
            if q.exclude_id and meta["doc_id"] == q.exclude_id:
                continue
            by_doc.setdefault(meta["doc_id"], []).append({
                "query_text": text, "query_char_start": cs, "query_char_end": ce,
                "source_text": sdoc,
                "source_char_start": meta["char_start"], "source_char_end": meta["char_end"],
                "score": round(score, 3),
            })
    matches = [{"source_doc_id": did, "score": max(p["score"] for p in ps), "passages": ps}
               for did, ps in by_doc.items()]
    matches.sort(key=lambda m: m["score"], reverse=True)
    return {"model": MODEL_NAME, "matches": matches[:q.top_k]}
```

## Appendix B — Verifying your Layer-1 port against the reference

The PHP engine in this repo is the golden reference. To confirm your TypeScript
normalizer + fingerprinter match it, generate golden vectors from PHP and assert on
them in your Jest tests:

```php
// php artisan tinker
$n = app(App\Services\Similarity\DariTextNormalizer::class);
$f = app(App\Services\Similarity\Fingerprinter::class);
$doc = $n->normalize('اینجا متن آزمایشی برای مقایسه است ...');
$doc->words;                 // expected normalized tokens
$f->fingerprint($doc->words); // expected [{hash,pos}, ...]
```

Feed the same input to your TS code and assert identical `words` and (if you need
cross-language parity) identical `hash` values. If you re-index the corpus entirely in
NestJS, only the `words` array and the *relative* selection must match — exact hash
parity with PHP is not required.

<!-- End of guide -->
