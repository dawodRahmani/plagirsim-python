"""End-to-end smoke test against the fake embedder — no model needed.

Run from the backend/ folder:
    .venv\\Scripts\\python.exe scripts\\smoke_test.py
"""

import json
import os
import sys

# Windows terminals default to cp1252 and choke on Dari text; force UTF-8 output.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def show(label, resp):
    print(f"\n# {label}  [{resp.status_code}]")
    print(json.dumps(resp.json(), ensure_ascii=False, indent=2))


def main() -> None:
    with TestClient(app) as client:
        show("health (empty)", client.get("/health"))

        doc1 = {
            "id": 1,
            "lang": "da",
            "text": "این یک جمله آزمایشی است. متن دوم برای بررسی شباهت. جمله سوم هم اینجاست.",
        }
        doc2 = {
            "id": 2,
            "lang": "da",
            "text": "موضوع کاملا متفاوت درباره اقتصاد. هیچ ربطی به سند اول ندارد. پایان کار.",
        }
        show("index doc 1", client.post("/v1/documents", json=doc1))
        show("index doc 2", client.post("/v1/documents", json=doc2))
        show("health (2 docs)", client.get("/health"))

        # A "submission" that reuses doc 1's wording -> should match doc 1 (fake embedder
        # gives identical text a cosine of 1.0). doc 2 should NOT match.
        query = {"text": "این یک جمله آزمایشی است. متن دوم برای بررسی شباهت. جمله سوم هم اینجاست."}
        show("check (expect match on doc 1)", client.post("/v1/check", json=query))

        show("delete doc 1", client.delete("/v1/documents/1"))
        show("health (1 doc)", client.get("/health"))


if __name__ == "__main__":
    main()
