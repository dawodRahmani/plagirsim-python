"""Seed several documents into Neon (kept, not deleted), then run a few checks.

Demonstrates the real flow: many docs indexed, then /check against them.
Leaves the documents in place so the /view dashboard has data to show.
"""

import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DOCS = [
    {"id": 1, "lang": "da", "text": (
        "شبکه‌های اجتماعی بر زندگی جوانان تأثیر زیادی دارند. "
        "بسیاری از نوجوانان ساعت‌ها در این پلتفرم‌ها وقت می‌گذرانند. "
        "این موضوع نگرانی والدین را افزایش داده است.")},
    {"id": 2, "lang": "da", "text": (
        "قیمت نفت در بازار جهانی طی روزهای اخیر کاهش یافته است. "
        "کارشناسان اقتصادی دلیل اصلی آن را کاهش تقاضا می‌دانند. "
        "این وضعیت بر اقتصاد کشورهای صادرکننده اثر می‌گذارد.")},
    {"id": 3, "lang": "da", "text": (
        "تغییرات اقلیمی یکی از بزرگ‌ترین چالش‌های قرن حاضر است. "
        "افزایش دمای زمین باعث ذوب شدن یخچال‌های طبیعی می‌شود. "
        "دانشمندان نسبت به عواقب این پدیده هشدار داده‌اند.")},
    {"id": 4, "lang": "da", "text": (
        "آموزش با کیفیت نقش مهمی در توسعه یک کشور دارد. "
        "مدارس باید امکانات کافی برای دانش‌آموزان فراهم کنند. "
        "سرمایه‌گذاری در آموزش، آینده جامعه را تضمین می‌کند.")},
    {"id": 5, "lang": "da", "text": (
        "ورزش منظم برای حفظ سلامت بدن ضروری است. "
        "فعالیت بدنی روزانه خطر بیماری‌های قلبی را کاهش می‌دهد. "
        "پزشکان توصیه می‌کنند که مردم بیشتر پیاده‌روی کنند.")},
]

CHECKS = [
    ("paraphrase of doc 1 (social media)",
     "رسانه‌های اجتماعی نقش بزرگی در زندگی نسل جوان دارند و آنان زمان زیادی را در این برنامه‌ها صرف می‌کنند."),
    ("paraphrase of doc 3 (climate)",
     "گرم شدن کره زمین سبب آب شدن یخچال‌ها می‌شود و این یکی از بزرگترین چالش‌های بشر است."),
    ("unrelated (space travel) — expect nothing",
     "سفر به سیاره مریخ رویای بسیاری از دانشمندان فضایی در جهان است."),
]


def main():
    with TestClient(app) as client:
        print("# indexing", len(DOCS), "documents ...")
        for d in DOCS:
            r = client.post("/v1/documents", json=d).json()
            print(f"  doc {r['id']}: {r['chunks_indexed']} chunk(s)")

        h = client.get("/health").json()
        print(f"\n# documents_indexed = {h['documents_indexed']}  model = {h['model']}")

        for label, text in CHECKS:
            res = client.post("/v1/check", json={"text": text, "threshold": 0.80}).json()
            print(f"\n# CHECK: {label}")
            if not res["matches"]:
                print("  (no matches)")
            for m in res["matches"]:
                print(f"  -> doc #{m['source_doc_id']}  score {m['score']:.3f}")


if __name__ == "__main__":
    main()
