"""Sanity-check the real embedding model: does it score paraphrases high and
unrelated text low? Runs in isolation — no DB, no .env changes.
"""

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.embeddings import SentenceTransformerEmbedder  # noqa: E402

MODEL = os.environ.get("MODEL_NAME", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

print(f"loading {MODEL} ...", flush=True)
emb = SentenceTransformerEmbedder(MODEL)
print(f"loaded OK. dim = {emb.dim}\n", flush=True)

a = "شبکه‌های اجتماعی بر زندگی جوانان تأثیر زیادی دارند."       # original
b = "رسانه‌های اجتماعی نقش بزرگی در زندگی نسل جوان ایفا می‌کنند."  # paraphrase of A
c = "قیمت نفت در بازار جهانی امروز کاهش یافت."                     # unrelated (oil prices)

va, vb, vc = emb.embed([a, b, c])


def cos(x, y):
    return sum(p * q for p, q in zip(x, y))


print(f"A ~ B (paraphrase) : {cos(va, vb):.3f}   <- expect HIGH")
print(f"A ~ C (unrelated)  : {cos(va, vc):.3f}   <- expect LOW")
print(f"A ~ A (identical)  : {cos(va, va):.3f}")
