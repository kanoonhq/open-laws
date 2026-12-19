"""
Regulators' gazetted instruments (v0.9.0): every Gazette of India item a
regulator in curated/regulators.csv published (regulations, rules,
notifications, orders), from Public Resource's archive.org mirror of
egazette.gov.in (collection gazetteofindia). The Gazette is where a
regulator's regulations take effect, and several regulators' own sites refuse
this crawler (see curated/regulators.csv).

Steps, resumable (the client caches every response):
  1. per regulator, the search API: Central Gazette items whose description
     names it; kept when its Ministry, Department or Office field does (not a
     mere mention in the subject);
  2. each item's metadata, then its original PDF, checked against
     archive.org's SHA-1, then its text record (texts/{sha256}.json). A scan
     takes archive.org's own OCR of the item ({identifier}_djvu.txt) when it
     has one, else OCR here in the detected script, as
     scripts/extract_mirror_texts.py does.

Output in --cache-dir (default .cache/regulators):
  http/               the client's cache and WARC files
  items.jsonl         one line per item: regulator, identifier, date, subject,
                      gazette_id, egazette_url, pdf_url, listing_url, sha256,
                      pages, retrieved_at (or ok false + error)
  texts/{sha256}.json

Usage:
  python scripts/crawlers/regulators.py [--regulator sebi] [--limit N]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract_mirror_texts as extractor  # noqa: E402
from enrich import gazette_id  # noqa: E402
from crawlers.client import DEFAULT_USER_AGENT, MAX_PER_HOST, PoliteClient, RetryExhausted, RobotsDisallowed  # noqa: E402
from crawlers.egazette import EGAZETTE_URL, description_fields, with_ocr  # noqa: E402
from crawlers.mirror import MirrorError  # noqa: E402
from crawlers.state_gazettes import download, original  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
REGULATORS_CSV = ROOT / "curated" / "regulators.csv"
SEARCH_URL = "https://archive.org/advancedsearch.php"
QUERY = 'collection:gazetteofindia AND identifier:in.gazette.central.* AND description:"{query}"'
ROWS = 100000
ISSUER_FIELDS = ("Ministry", "Department", "Office")


def read_regulators(path: Path = REGULATORS_CSV) -> list[dict[str, str]]:
    body = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return list(csv.DictReader(body))


def search_url(query: str) -> str:
    params = [("q", QUERY.format(query=query)), ("fl[]", "identifier"), ("fl[]", "date"),
              ("fl[]", "description"), ("sort[]", "identifier asc"), ("rows", str(ROWS)), ("output", "json")]
    return f"{SEARCH_URL}?{urlencode(params)}"


def issued_by(description: str | list[str], query: str) -> dict[str, str] | None:
    """The item's description fields when its Ministry, Department or Office names the regulator, else None."""
    fields = description_fields(description)
    hit = any(query.lower() in fields.get(f, "").lower() for f in ISSUER_FIELDS)
    return fields if hit else None


def items(search: dict, regulator: dict[str, str]) -> list[dict]:
    out = []
    for doc in search["response"]["docs"]:
        fields = issued_by(doc.get("description") or "", regulator["query"])
        if fields is None:
            continue
        description = doc.get("description") or ""
        original_url = EGAZETTE_URL.search(" ".join(description) if isinstance(description, list) else description)
        subject = fields.get("Subject", "")
        out.append({"regulator": regulator["code"], "identifier": doc["identifier"],
                    "date": str(doc.get("date", ""))[:10],
                    "subject": "" if subject.lower() in ("not available", "not applicable") else subject,
                    "gazette_id": gazette_id(fields.get("Gazette ID")),
                    "egazette_url": original_url[0] if original_url else None})
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch regulators' gazetted instruments from the Gazette mirror.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "regulators")
    parser.add_argument("--regulator", action="append", help="only these codes (default: all)")
    parser.add_argument("--limit", type=int, help="fetch at most this many items per regulator (a trial run)")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    parser.add_argument("--workers", type=int, default=4, help="items fetched at once (see --per-host)")
    parser.add_argument("--per-host", type=int, default=MAX_PER_HOST,
                        help=f"requests at a time to any one host (default {MAX_PER_HOST})")
    args = parser.parse_args(argv)
    regulators = [r for r in read_regulators() if not args.regulator or r["code"] in args.regulator]
    client = PoliteClient(args.cache_dir / "http", user_agent=args.user_agent, max_per_host=args.per_host)
    texts = args.cache_dir / "texts"
    texts.mkdir(parents=True, exist_ok=True)
    pdf_extractor, engine = extractor.extractor_version(), extractor.ocr_engine()
    lines, seen = [], set()

    def fetch(item: dict) -> dict:
        entry = {**item, "listing_url": f"https://archive.org/details/{item['identifier']}"}
        try:
            meta = client.get(f"https://archive.org/metadata/{item['identifier']}")
            if meta.status != 200:
                raise RetryExhausted(f"metadata HTTP {meta.status}")
            metadata = json.loads(meta.body)
            pdf = original(metadata, ".pdf")
            if pdf is None:
                raise RetryExhausted("no original PDF in the item")
            url, body, sha256, retrieved = download(client, item["identifier"], pdf[0])
            if hashlib.sha1(body.read_bytes()).hexdigest() != pdf[1]:
                raise RetryExhausted(f"SHA-1 mismatch: archive.org lists {pdf[1]}")
            path = texts / f"{sha256}.json"
            if not path.exists():
                record = extractor.extract(body, sha256, pdf_extractor)
                if extractor.needs_ocr(record):
                    record = with_ocr(client, item["identifier"], metadata, body, record, engine)
                if extractor.needs_script_ocr(record):
                    record = extractor.with_script_ocr(body, record, engine)
                extractor.write_json(path, record)
        except (RetryExhausted, RobotsDisallowed, MirrorError, ValueError) as exc:
            return {**entry, "ok": False, "error": str(exc)}
        return {**entry, "pdf_url": url, "ok": True, "sha256": sha256, "retrieved_at": retrieved}

    for regulator in regulators:
        page = client.get(search_url(regulator["query"]))
        if page.status != 200:
            print(f"{regulator['code']} search: HTTP {page.status}")
            return 1
        found = [i for i in items(json.loads(page.body), regulator) if i["identifier"] not in seen][:args.limit]
        seen.update(i["identifier"] for i in found)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            lines += pool.map(fetch, found)
        print(f"{regulator['code']}: {len(found)} items")
    (args.cache_dir / "items.jsonl").write_text(
        "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    failed = sum(not line["ok"] for line in lines)
    print(f"{len(lines)} items: {len(lines) - failed} fetched, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
