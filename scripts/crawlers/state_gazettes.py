"""
State Acts from the State Gazettes (v0.9.0): the gazettes that publish enacted
State Acts, from Public Resource's archive.org mirror of the State Gazettes
(collection gazetteofindia), for the Acts after the India Code mirror's
mid-2024 cut-off. The State portals and India Code refuse this crawler or do
not answer it; archive.org's robots.txt allows the search API, item metadata
and downloads.

Steps, resumable (the client caches every response):
  1. the search API: the items of every series in curated/state_gazettes.csv
     dated from --since (or, per State, --since-file; an undated series by
     its description's Year) whose description names a Law, Legislative or
     Parliamentary Affairs department or an Act number (the departments that
     publish Acts), or whose subject or title names an Act;
  2. each candidate's metadata and archive.org's OCR text ({name}_djvu.txt),
     or, for an item without one, the text extracted (or OCR'd) here from its
     PDF (scans/{sha256}.json), classified by enrich/state_gazette.parse_all
     (candidates.jsonl records each);
  3. for each candidate publishing one or more enacted Acts, the original
     PDF, checked against archive.org's SHA-1, and its text record
     (texts/{sha256}.json, with OCR in the detected script as
     scripts/extract_mirror_texts.py does). The build parses the Acts from
     that text, not from archive.org's, one work per Act.

Output in --cache-dir (default .cache/state_gazettes):
  http/              the client's cache and WARC files
  candidates.jsonl   one line per candidate: identifier, series, jurisdiction,
                     date, subject, kind (act, not_an_act, multiple,
                     no_number, no_text, error), acts (how many), number and
                     year (the first) when an act, text_from pdf when read
                     from the PDF
  acts.jsonl         one line per gazette of Acts: jurisdiction, identifier, date, title
                     (the subject), source (state_gazette), pdf_url,
                     listing_url, sha256, retrieved_at (or ok false + error)
  texts/{sha256}.json  the text records of those gazettes
  scans/{sha256}.json  the text records of gazettes read from their PDF

Usage:
  python scripts/crawlers/state_gazettes.py [--since 2024-01-01] [--since-file since.json] [--limit N]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract_mirror_texts as extractor  # noqa: E402
from crawlers.client import DEFAULT_USER_AGENT, MAX_PER_HOST, PoliteClient, RetryExhausted, RobotsDisallowed  # noqa: E402
from crawlers.egazette import description_fields, item_pdf  # noqa: E402
from crawlers.mirror import MirrorError, follow  # noqa: E402
from enrich import state_gazette  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SERIES_CSV = ROOT / "curated" / "state_gazettes.csv"
SEARCH_URL = "https://archive.org/advancedsearch.php"
QUERY = ('collection:gazetteofindia AND {dates}({series}) AND '
         '(description:"Legislative" OR description:"Legislation" OR description:"Law Department" '
         'OR description:"Law and" OR description:"Law," OR description:"Parliamentary Affairs" '
         'OR description:"Act No" OR title:"Act No" OR title:act OR description:"Document Type: Act")')
ROWS = 100000
SERIES_PER_SEARCH = 12


YEAR = re.compile(r"\bYear:\s*(\d{4})")


def read_series(path: Path = SERIES_CSV) -> dict[str, str]:
    return {r["series"]: r["code"] for r in series_rows(path)}


def undated_series(path: Path = SERIES_CSV) -> set[str]:
    """Series whose items carry no date, only a Year in their description."""
    return {r["series"] for r in series_rows(path) if r["dated"] == "no"}


def series_rows(path: Path) -> list[dict]:
    body = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return list(csv.DictReader(body))


def search_urls(since: dict[str, str], series: list[str], undated: set[str] = frozenset()) -> list[str]:
    """One search per first gazette date (since: series -> date), the API refusing one long query; an
    undated series is searched whole and candidates() keeps its items by the description's Year."""
    groups: dict[str | None, list[str]] = {}
    for s in series:
        groups.setdefault(None if s in undated else since[s], []).append(s)
    return [search_url(date, names[i:i + SERIES_PER_SEARCH])
            for date, names in sorted(groups.items(), key=lambda g: g[0] or "")
            for i in range(0, len(names), SERIES_PER_SEARCH)]


def search_url(since: str | None, series: list[str]) -> str:
    ids = " OR ".join(f"identifier:in.gazette.{s}.*" for s in series)
    dates = f"date:[{since} TO 9999-12-31] AND " if since else ""
    params = [("q", QUERY.format(dates=dates, series=ids)), ("fl[]", "identifier"), ("fl[]", "date"),
              ("fl[]", "description"), ("fl[]", "title"), ("sort[]", "identifier asc"), ("rows", str(ROWS)),
              ("output", "json")]
    return f"{SEARCH_URL}?{urlencode(params)}"


def candidates(search: dict, series: dict[str, str], since: dict[str, str] | None = None) -> list[dict]:
    out = []
    for doc in search["response"]["docs"]:
        name = doc["identifier"].split(".")[2]
        if name not in series:
            continue
        description = " ".join(doc["description"]) if isinstance(doc.get("description"), list) else (
            doc.get("description") or "")
        fields = description_fields(description)
        date = str(doc.get("date", ""))[:10]
        if not date and (year := YEAR.search(description)):
            if since and year[1] < since[name][:4]:
                continue
            date = year[1]
        out.append({"identifier": doc["identifier"], "series": name, "jurisdiction": series[name],
                    "date": date,
                    "subject": fields.get("Subject") or doc.get("title") or ""})
    return out


MISNAMED_PDF = (".pdf-", ".unkwn")  # originals archive.org stored without a .pdf name


def original(metadata: dict, suffix: str) -> tuple[str, str] | None:
    """(name, SHA-1) of the item's file ending in suffix: for .pdf, the
    original, else the PDF archive.org made from page images (crawlers/egazette.item_pdf),
    else an original stored under a broken name (MISNAMED_PDF; may not be a PDF)."""
    if suffix == ".pdf":
        return item_pdf(metadata) or next(
            ((f["name"], f.get("sha1", "")) for f in metadata.get("files", [])
             if f.get("source") == "original" and f.get("name", "").lower().endswith(MISNAMED_PDF)), None)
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
    parser.add_argument("--since-file", type=Path,
                        help="JSON {jurisdiction code: first gazette date}, overriding --since per State "
                             "(e.g. the end of each State's India Code mirror coverage)")
    parser.add_argument("--limit", type=int, help="classify at most this many candidates (a trial run)")
    parser.add_argument("--workers", type=int, default=4, help="candidates processed at once (the client "
                        "still sends at most 2 requests at a time to any one host)")
    parser.add_argument("--per-host", type=int, default=MAX_PER_HOST,
                        help=f"requests at a time to any one host (default {MAX_PER_HOST})")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    args = parser.parse_args(argv)
    series = read_series()
    by_code = json.loads(args.since_file.read_text(encoding="utf-8")) if args.since_file else {}
    since = {s: by_code.get(code, args.since) for s, code in series.items()}
    client = PoliteClient(args.cache_dir / "http", user_agent=args.user_agent, max_per_host=args.per_host)
    found = []
    for url in search_urls(since, sorted(series), undated_series()):
        page = client.get(url)
        if page.status != 200:
            print(f"search: HTTP {page.status}")
            return 1
        found += candidates(json.loads(page.body), series, since)
    found = sorted({c["identifier"]: c for c in found}.values(), key=lambda c: c["identifier"])[:args.limit]
    texts = args.cache_dir / "texts"
    texts.mkdir(parents=True, exist_ok=True)
    pdf_extractor, engine = extractor.extractor_version(), extractor.ocr_engine()

    scans = args.cache_dir / "scans"  # text records of gazettes archive.org has no OCR text for
    scans.mkdir(parents=True, exist_ok=True)

    def text_record(body: Path, sha256: str, ocr_text: str | None = None) -> dict:
        """The PDF's text record; a scan gets archive.org's OCR text when the
        item has one (ocr_text), else OCR here in the detected script."""
        record = extractor.extract(body, sha256, pdf_extractor)
        if extractor.needs_ocr(record) and ocr_text and ocr_text.strip():
            return extractor.with_archive_ocr(record, ocr_text)
        if extractor.needs_ocr(record):
            record = extractor.with_ocr(body, record, engine)
        if extractor.needs_script_ocr(record):
            record = extractor.with_script_ocr(body, record, engine)
        return record

    def fetch_pdf(item: dict, pdf: tuple[str, str] | None) -> tuple[str, Path, str, str]:
        if pdf is None:
            raise RetryExhausted("no original PDF in the item")
        fetched = download(client, item["identifier"], pdf[0])
        if pdf[1] and hashlib.sha1(fetched[1].read_bytes()).hexdigest() != pdf[1]:
            raise RetryExhausted(f"SHA-1 mismatch: archive.org lists {pdf[1]}")
        return fetched

    def verdict(text: str) -> dict:
        found = state_gazette.parse_all(text)
        if not found:
            return {"kind": state_gazette.parse(text)["kind"]}
        return {"kind": "act", "acts": len(found), "number": found[0]["number"], "year": found[0]["year"]}

    def process(item: dict) -> tuple[dict, dict | None]:
        """(candidate line, Act line or None) of one candidate: a gazette is
        read from archive.org's OCR text, or, when the item has none, from its
        PDF (extracted, or OCR'd, here); its PDF is kept when it publishes an
        enacted Act (enrich/state_gazette.parse_all)."""
        entry = line = None
        try:
            meta = client.get(f"https://archive.org/metadata/{item['identifier']}")
            if meta.status != 200:
                raise RetryExhausted(f"metadata HTTP {meta.status}")
            metadata = json.loads(meta.body)
            djvu, pdf = original(metadata, "_djvu.txt"), original(metadata, ".pdf")
            if djvu is None and pdf is None:
                return {**item, "kind": "no_text"}, None
            record = ocr_text = None
            if djvu is not None:
                try:
                    _, body, _, _ = download(client, item["identifier"], djvu[0])
                except RetryExhausted:
                    if pdf is None:
                        raise
                    djvu = None  # archive.org fails to serve its OCR text: read the PDF instead
                else:
                    ocr_text = body.read_text(encoding="utf-8", errors="replace")
                    line = {**item, **verdict(ocr_text)}
            if djvu is None:
                url, body, sha256, retrieved = fetch_pdf(item, pdf)
                with body.open("rb") as head:
                    if b"%PDF-" not in head.read(1024):  # some carry blank lines before the header
                        return {**item, "kind": "no_text", "note": f"{pdf[0]} is not a PDF"}, None
                scan = scans / f"{sha256}.json"
                record = json.loads(scan.read_text(encoding="utf-8")) if scan.exists() else text_record(body, sha256)
                if not scan.exists():
                    extractor.write_json(scan, record)
                line = {**item, "text_from": "pdf", **verdict(record.get("text") or "")}
            if line["kind"] != "act":
                return line, None
            entry = {"jurisdiction": item["jurisdiction"], "identifier": item["identifier"], "date": item["date"],
                     "title": item["subject"], "source": "state_gazette",
                     "listing_url": f"https://archive.org/details/{item['identifier']}"}
            if record is None:
                url, body, sha256, retrieved = fetch_pdf(item, pdf)
        except (RetryExhausted, RobotsDisallowed, MirrorError, ValueError) as exc:
            if entry is not None:
                return line, {**entry, "ok": False, "error": str(exc)}
            return {**(line or item), "kind": "error", "error": str(exc)}, None
        path = texts / f"{sha256}.json"
        if not path.exists():
            extractor.write_json(path, record or text_record(body, sha256, ocr_text))
        return line, {**entry, "pdf_url": url, "ok": True, "sha256": sha256, "retrieved_at": retrieved}

    classified, acts = [], []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for line, act in pool.map(process, found):
            classified.append(line)
            if act is not None:
                acts.append(act)
    failed = sum(not a["ok"] for a in acts) + sum(c["kind"] == "error" for c in classified)
    for name, lines in (("candidates.jsonl", classified), ("acts.jsonl", acts)):
        (args.cache_dir / name).write_text(
            "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    kinds: dict[str, int] = {}
    for c in classified:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    print(f"{len(found)} candidates since {args.since}: {kinds}; {sum(a["ok"] for a in acts)} gazettes of Acts fetched, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
