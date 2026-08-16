"""Full end-to-end against Neon with the REAL model.

Indexes an original doc + an unrelated doc, then checks a PARAPHRASE of the first
(different words). A working semantic engine flags doc 1 and ignores doc 2.
Cleans up its test docs afterward so the corpus is left empty.
"""

import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DOC1 = {
    "id": 1001,
    "lang": "da",
    "text": (
        "شبکه‌های اجتماعی بر زندگی جوانان تأثیر زیادی دارند. "
        "بسیاری از نوجوانان ساعت‌ها در این پلتفرم‌ها وقت می‌گذرانند. "
        "این موضوع نگرانی والدین را افزایش داده است."
    ),
}
DOC2 = {
    "id": 1002,
    "lang": "da",
    "text": (
        "قیمت نفت در بازار جهانی امروز کاهش یافت. "
        "تحلیلگران دلیل آن را کاهش تقاضا می‌دانند. "
        "این روند ممکن است ادامه یابد."
    ),
}
# Paraphrase of DOC1 — same meaning, different words. Should match doc 1001, not 1002.
QUERY = {
    "text": (
        "رسانه‌های اجتماعی نقش بزرگی در زندگی نسل جوان ایفا می‌کنند. "
        "جوانان زمان زیادی را صرف این برنامه‌ها می‌کنند."
    ),
    "top_k": 5,
}


def show(label, resp):
    print(f"\n# {label}  [{resp.status_code}]")
    print(json.dumps(resp.json(), ensure_ascii=False, indent=2))


def main():
    with TestClient(app) as client:
        show("health", client.get("/health"))
        show("index original (1001)", client.post("/v1/documents", json=DOC1))
        show("index unrelated (1002)", client.post("/v1/documents", json=DOC2))
        show("CHECK paraphrase of 1001", client.post("/v1/check", json=QUERY))
        # cleanup
        client.delete("/v1/documents/1001")
        client.delete("/v1/documents/1002")
        show("health after cleanup", client.get("/health"))


if __name__ == "__main__":
    main()
