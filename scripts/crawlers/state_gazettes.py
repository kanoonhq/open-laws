"""
State Acts from the State Gazettes (v0.9.0): the gazettes that publish enacted
State Acts, from Public Resource's archive.org mirror of the State Gazettes
(collection gazetteofindia), for the Acts after the India Code mirror's
mid-2024 cut-off. The State portals and India Code refuse this crawler or do
not answer it; archive.org's robots.txt allows the search API, item metadata
and downloads.

Steps, resumable (the client caches every response):
  1. the search API: the items of every series in curated/state_gazettes.csv
     dated from --since whose description names a Law, Legislative or
     Parliamentary Affairs department or an Act number (the departments that
     publish Acts), or whose subject or title names an Act;
  2. each candidate's metadata and archive.org's OCR text ({name}_djvu.txt),
     classified by enrich/state_gazette.py (candidates.jsonl records each);
  3. for each candidate classified as an Act, the original PDF, checked
     against archive.org's SHA-1, and its text record (texts/{sha256}.json,
     with OCR in the detected script as scripts/extract_mirror_texts.py does).
     The build parses the Act from that text, not from archive.org's.

Output in --cache-dir (default .cache/state_gazettes):
  http/              the client's cache and WARC files
  candidates.jsonl   one line per candidate: identifier, series, jurisdiction,
                     date, subject, kind (act, not_an_act, multiple,
                     no_number, no_text), number and year when an act
  acts.jsonl         one line per Act: jurisdiction, identifier, date, title
                     (the subject), source (state_gazette), pdf_url,
                     listing_url, sha256, retrieved_at (or ok false + error)
  texts/{sha256}.json

Usage:
  python scripts/crawlers/state_gazettes.py [--since 2024-01-01] [--limit N]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import quote, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract_mirror_texts as extractor  # noqa: E402
from crawlers.client import DEFAULT_USER_AGENT, PoliteClient, RetryExhausted, RobotsDisallowed  # noqa: E402
from crawlers.egazette import description_fields, item_pdf  # noqa: E402
from crawlers.mirror import MirrorError, follow  # noqa: E402
from enrich import state_gazette  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SERIES_CSV = ROOT / "curated" / "state_gazettes.csv"
SEARCH_URL = "https://archive.org/advancedsearch.php"
QUERY = ('collection:gazetteofindia AND date:[{since} TO 9999-12-31] AND ({series}) AND '
         '(description:"Legislative" OR description:"Legislation" OR description:"Law Department" '
         'OR description:"Law and" OR description:"Law," OR description:"Parliamentary Affairs" '
         'OR description:"Act No" OR title:"Act No" OR title:act OR description:"Document Type: Act")')
ROWS = 100000


def read_series(path: Path = SERIES_CSV) -> dict[str, str]:
    body = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return {r["series"]: r["code"] for r in csv.DictReader(body)}


def search_url(since: str, series: list[str]) -> str:
    ids = " OR ".join(f"identifier:in.gazette.{s}.*" for s in series)
    params = [("q", QUERY.format(since=since, series=ids)), ("fl[]", "identifier"), ("fl[]", "date"),
              ("fl[]", "description"), ("fl[]", "title"), ("sort[]", "identifier asc"), ("rows", str(ROWS)),
              ("output", "json")]
    return f"{SEARCH_URL}?{urlencode(params)}"


def candidates(search: dict, series: dict[str, str]) -> list[dict]:
    out = []
    for doc in search["response"]["docs"]:
        name = doc["identifier"].split(".")[2]
        if name not in series:
            continue
        fields = description_fields(doc.get("description") or "")
        out.append({"identifier": doc["identifier"], "series": name, "jurisdiction": series[name],
                    "date": str(doc.get("date", ""))[:10],
                    "subject": fields.get("Subject") or doc.get("title") or ""})
    return out


def original(metadata: dict, suffix: str) -> tuple[str, str] | None:
    """(name, SHA-1) of the item's file ending in suffix: for .pdf, the
    original, else the PDF archive.org made from page images (crawlers/egazette.item_pdf)."""
    if suffix == ".pdf":
        return item_pdf(metadata)
    files = [f for f in metadata.get("files", []) if f.get("name", "").lower().endswith(suffix)]
    return (files[0]["name"], files[0].get("sha1", "")) if files else None


def download(client: PoliteClient, identifier: str, name: str) -> tuple[str, Path, str, str]:
    """(url, body path, SHA-256, retrieved_at) of one file of an item."""
    url = f"https://archive.org/download/{identifier}/{quote(name)}"
    response = follow(client, url)  # archive.org redirects to a datanode
    if response.status != 200:
        raise RetryExhausted(f"{name}: HTTP {response.status}")
    return url, PoliteClient.body_path(client.cache_dir, response.sha256), response.sha256, response.retrieved_at


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch State Acts from the State Gazette mirror.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "state_gazettes")
    parser.add_argument("--since", default="2024-01-01", help="first gazette date (YYYY-MM-DD)")
    parser.add_argument("--limit", type=int, help="classify at most this many candidates (a trial run)")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    args = parser.parse_args(argv)
    series = read_series()
    client = PoliteClient(args.cache_dir / "http", user_agent=args.user_agent)
    page = client.get(search_url(args.since, sorted(series)))
    if page.status != 200:
        print(f"search: HTTP {page.status}")
        return 1
    found = candidates(json.loads(page.body), series)[:args.limit]
    texts = args.cache_dir / "texts"
    texts.mkdir(parents=True, exist_ok=True)
    pdf_extractor, engine = extractor.extractor_version(), extractor.ocr_engine()
    classified, acts, failed = [], [], 0
    for item in found:
        try:
            meta = client.get(f"https://archive.org/metadata/{item['identifier']}")
            metadata = json.loads(meta.body) if meta.status == 200 else {}
            djvu = original(metadata, "_djvu.txt")
            if djvu is None:
                classified.append({**item, "kind": "no_text"})
                continue
            _, body, _, _ = download(client, item["identifier"], djvu[0])
            verdict = state_gazette.parse(body.read_text(encoding="utf-8", errors="replace"))
            classified.append({**item, **{k: verdict[k] for k in ("kind", "number", "year") if k in verdict}})
            if verdict["kind"] != "act":
                continue
            entry = {"jurisdiction": item["jurisdiction"], "identifier": item["identifier"], "date": item["date"],
                     "title": item["subject"], "source": "state_gazette",
                     "listing_url": f"https://archive.org/details/{item['identifier']}"}
            pdf = original(metadata, ".pdf")
            if pdf is None:
                raise RetryExhausted("no original PDF in the item")
            url, body, sha256, retrieved = download(client, item["identifier"], pdf[0])
            if hashlib.sha1(body.read_bytes()).hexdigest() != pdf[1]:
                raise RetryExhausted(f"SHA-1 mismatch: archive.org lists {pdf[1]}")
        except (RetryExhausted, RobotsDisallowed, MirrorError, ValueError) as exc:
            if classified and classified[-1]["identifier"] == item["identifier"] and classified[-1]["kind"] == "act":
                failed += 1
                acts.append({**entry, "ok": False, "error": str(exc)})
            else:
                classified.append({**item, "kind": "no_text", "error": str(exc)})
            continue
        acts.append({**entry, "pdf_url": url, "ok": True, "sha256": sha256, "retrieved_at": retrieved})
        path = texts / f"{sha256}.json"
        if not path.exists():
            record = extractor.extract(body, sha256, pdf_extractor)
            if extractor.needs_ocr(record):
                record = extractor.with_ocr(body, record, engine)
            if extractor.needs_script_ocr(record):
                record = extractor.with_script_ocr(body, record, engine)
            extractor.write_json(path, record)
    for name, lines in (("candidates.jsonl", classified), ("acts.jsonl", acts)):
        (args.cache_dir / name).write_text(
            "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    kinds: dict[str, int] = {}
    for c in classified:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    print(f"{len(found)} candidates since {args.since}: {kinds}; {len(acts) - failed} Acts fetched, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
