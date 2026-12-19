"""
Central Acts from the Gazette of India (v0.9.0): the Extraordinary Gazettes
the Legislative Department publishes Acts of Parliament in, from Public
Resource's mirror of egazette.gov.in on archive.org (collection
gazetteofindia). egazette.gov.in does not answer this crawler and
legislative.gov.in refuses it (HTTP 403 to its User-Agent); archive.org's
robots.txt allows the search API, item metadata and downloads.

PRS (scripts/crawlers/prs.py) has no Finance or Appropriation Acts after 2023;
this source has every Act the Legislative Department gazetted. The build keeps
a PRS copy of an Act over this one, so adding it changes no existing row.

Steps, resumable (the client caches every response):
  1. the search API: every item of the collection whose identifier is a
     Central Extraordinary Gazette (in.gazette.central.e.*), whose description
     names the Legislative Department, dated from --since; kept when its
     Subject names an Act (not an Ordinance, Bill, Order, Rules, Regulations,
     notification or corrigendum);
  2. each kept item's metadata (its PDF's name and SHA-1), then the PDF,
     checked against that SHA-1, then turned into a text record
     (texts/{sha256}.json) as scripts/extract_mirror_texts.py does.

Output in --cache-dir (default .cache/egazette), the layout of
scripts/crawlers/prs.py:
  http/                 the client's cache and WARC files
  acts.jsonl            one line per kept item: year, title (the Subject),
                        pdf_url, source (egazette), listing_url (the item
                        page), gazette_id, egazette_url, date, sha256,
                        retrieved_at (or ok false + error)
  texts/{sha256}.json   text records

Usage:
  python scripts/crawlers/egazette.py [--since 2019-01-01] [--limit N]
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract_mirror_texts as extractor  # noqa: E402
from enrich import gazette_id  # noqa: E402
from crawlers.client import DEFAULT_USER_AGENT, MAX_PER_HOST, PoliteClient, RetryExhausted, RobotsDisallowed  # noqa: E402
from crawlers.mirror import MirrorError, follow  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SEARCH_URL = "https://archive.org/advancedsearch.php"
# Extraordinary Gazettes of India: in.gazette.central.e.* (eGazette, 2016 on) and in.gazette.e.* (the older
# scans, 1950-2017, whose descriptions name the Ministry of Law but no department).
QUERY = ('collection:gazetteofindia AND (identifier:in.gazette.central.e.* OR identifier:in.gazette.e.*) '
         'AND (description:"Legislative Department" OR description:"Ministry of Law") '
         'AND date:[{since} TO 9999-12-31]')
ROWS = 10000
FIELD = re.compile(r"(Date|Ministry|Department|Subject|Office|Gazette ID):\s*(.*?)\s*"
                   r"(?=(?:Date|Ministry|Department|Subject|Office|Gazette Source|Gazette ID):|$)")
EGAZETTE_URL = re.compile(r"https?://(?:www\.)?egazette\.gov\.in/\S+?\.pdf", re.IGNORECASE)
# A subject naming an Act by its title and year ("The X Act, 2025", "... Act 2025 No. 28 of 2025") or
# the publication formula. Not the word "Regulation" alone: it is in Act titles ("Banking Regulation
# (Amendment) Act"); notices citing an Act ("In exercise of the powers conferred by ... Act") lack the year.
ACT = re.compile(r"\bAct\b[\s,.]*(?:\d{4}|\(No\.)|following\s+Act\s+of\s+Parliament", re.IGNORECASE)
NOT_AN_ACT = re.compile(r"ordinance|\bbill\b|corrigend|translation|authoritative\s+text|notification|\border\b|"
                        r"\brules\b|in\s+exercise|in\s+pursuance|powers\s+conferred|whereas|declaration",
                        re.IGNORECASE)


def search_url(since: str) -> str:
    params = [("q", QUERY.format(since=since)), ("fl[]", "identifier"), ("fl[]", "date"),
              ("fl[]", "description"), ("sort[]", "identifier asc"), ("rows", str(ROWS)), ("output", "json")]
    return f"{SEARCH_URL}?{urlencode(params)}"


def description_fields(description: str | list[str]) -> dict[str, str]:
    """Date, Ministry, Department, Subject, Office and Gazette ID of an item's
    description (HTML or the search API's plain text)."""
    text = " ".join(description) if isinstance(description, list) else description
    plain = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())
    return {k: v for k, v in FIELD.findall(plain)}


def is_act(subject: str) -> bool:
    return bool(ACT.search(subject)) and not NOT_AN_ACT.search(subject)


def items(search: dict) -> list[dict]:
    """The Acts among the search results, in identifier order: identifier, date, subject, gazette_id."""
    out = []
    for doc in search["response"]["docs"]:
        fields = description_fields(doc.get("description") or "")
        subject = fields.get("Subject", "")
        if is_act(subject):
            out.append({"identifier": doc["identifier"], "date": str(doc.get("date", ""))[:10],
                        "subject": subject, "gazette_id": gazette_id(fields.get("Gazette ID"))})
    return out


def item_pdf(metadata: dict) -> tuple[str, str] | None:
    """(file name, SHA-1) of the item's PDF: the original (the gazette as
    egazette.gov.in served it), else, for an item whose original is page
    images (older gazettes), the PDF archive.org made from them."""
    pdfs = [f for f in metadata.get("files", []) if f.get("name", "").lower().endswith(".pdf")
            and not f["name"].lower().endswith("_text.pdf")]
    pdfs.sort(key=lambda f: f.get("source") != "original")
    return (pdfs[0]["name"], pdfs[0]["sha1"]) if pdfs else None


def archive_ocr(metadata: dict) -> str | None:
    """The name of the item's OCR text, archive.org's ({name}_djvu.txt), if any."""
    return next((f["name"] for f in metadata.get("files", []) if f.get("name", "").endswith("_djvu.txt")), None)


def with_ocr(client: PoliteClient, identifier: str, metadata: dict, body: Path, record: dict,
             engine: str | None) -> dict:
    """The record of a scan (no usable text layer) with OCR text: archive.org's
    own OCR of the item when it has one (fast; text_source archive_org_ocr),
    else this project's (tesseract; none with --no-ocr)."""
    if name := archive_ocr(metadata):
        response = follow(client, f"https://archive.org/download/{identifier}/{quote(name)}")
        if response.status != 200:
            raise RetryExhausted(f"{name}: HTTP {response.status}")
        return extractor.with_archive_ocr(record, response.body.decode("utf-8", errors="replace"))
    return extractor.with_ocr(body, record, engine) if engine is not None else record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch Acts of Parliament from the Gazette of India mirror.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "egazette")
    parser.add_argument("--since", default="2019-01-01", help="first gazette date (YYYY-MM-DD)")
    parser.add_argument("--limit", type=int, help="fetch at most this many PDFs (a trial run)")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    parser.add_argument("--no-ocr", action="store_true", help="do not OCR PDFs without a text layer")
    parser.add_argument("--workers", type=int, default=4, help="items fetched at once (see --per-host)")
    parser.add_argument("--per-host", type=int, default=MAX_PER_HOST,
                        help=f"requests at a time to any one host (default {MAX_PER_HOST})")
    args = parser.parse_args(argv)
    client = PoliteClient(args.cache_dir / "http", user_agent=args.user_agent, max_per_host=args.per_host)
    page = client.get(search_url(args.since))
    if page.status != 200:
        print(f"search: HTTP {page.status}")
        return 1
    acts = items(json.loads(page.body))[:args.limit]
    texts = args.cache_dir / "texts"
    texts.mkdir(parents=True, exist_ok=True)
    pdf_extractor = extractor.extractor_version()
    engine = None if args.no_ocr else extractor.ocr_engine()

    def fetch(act: dict) -> dict:
        page_url = f"https://archive.org/details/{act['identifier']}"
        entry = {"year": int(act["date"][:4]), "title": act["subject"], "source": "egazette",
                 "listing_url": page_url, "gazette_id": act["gazette_id"], "date": act["date"]}
        try:
            meta = client.get(f"https://archive.org/metadata/{act['identifier']}")
            if meta.status != 200:
                raise RetryExhausted(f"metadata HTTP {meta.status}")
            metadata = json.loads(meta.body)
            found = item_pdf(metadata)
            if found is None:
                raise RetryExhausted("no original PDF in the item")
            name, sha1 = found
            pdf_url = f"https://archive.org/download/{act['identifier']}/{quote(name)}"
            description = metadata.get("metadata", {}).get("description") or ""
            original = EGAZETTE_URL.search(" ".join(description) if isinstance(description, list) else description)
            entry = {**entry, "pdf_url": pdf_url, "egazette_url": original[0] if original else None}
            response = follow(client, pdf_url)  # archive.org redirects to a datanode
            if response.status != 200:
                raise RetryExhausted(f"HTTP {response.status}")
            body = PoliteClient.body_path(args.cache_dir / "http", response.sha256)
            if hashlib.sha1(body.read_bytes()).hexdigest() != sha1:
                raise RetryExhausted(f"SHA-1 mismatch: archive.org lists {sha1}")
        except (RetryExhausted, RobotsDisallowed, MirrorError, ValueError) as exc:
            return {**entry, "ok": False, "error": str(exc)}
        path = texts / f"{response.sha256}.json"
        if not path.exists():
            record = extractor.extract(body, response.sha256, pdf_extractor)
            if extractor.needs_ocr(record):
                try:
                    record = with_ocr(client, act["identifier"], metadata, body, record, engine)
                except (RetryExhausted, RobotsDisallowed, MirrorError) as exc:
                    return {**entry, "ok": False, "error": f"OCR text: {exc}"}
            extractor.write_json(path, record)
        return {**entry, "ok": True, "sha256": response.sha256, "retrieved_at": response.retrieved_at}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        lines = list(pool.map(fetch, acts))
    failed = sum(not line["ok"] for line in lines)
    (args.cache_dir / "acts.jsonl").write_text(
        "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    print(f"{len(acts)} gazetted Acts since {args.since}: {len(acts) - failed} fetched, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
