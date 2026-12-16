"""
Central Acts from PRS Legislative Research (v0.7.0): the Gazette of India copies
of Acts of Parliament PRS hosts at prsindia.org/acts/parliament. India Code
(and its 2026 successor indiacode.gov.in, whose robots.txt answers HTTP 500,
which the crawl policy reads as "disallow everything") and legislative.gov.in
refuse this crawler, so Acts made after the India Code mirror (mid-2024) come
from here. PRS's robots.txt allows /acts/ and /files/ with Crawl-delay: 10,
which the client honours.

Steps, both resumable (the client caches every response):
  1. the listing page; every PDF link under /files/bills_acts/acts_parliament/{year}/
     with its title;
  2. the PDFs of the selected years, each then turned into a text record
     (texts/{sha256}.json, as scripts/extract_mirror_texts.py does, OCR'ing a
     PDF without a usable text layer).

Output in --cache-dir (default .cache/prs):
  http/                 the client's cache and WARC files
  acts.jsonl            one line per fetched PDF: year, title, pdf_url, source
                        (prs), listing_url, sha256, retrieved_at (or ok false
                        + error)
  texts/{sha256}.json   text records

Usage:
  python scripts/crawlers/prs.py [--since 2019] [--limit N]
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract_mirror_texts as extractor  # noqa: E402
from crawlers.client import DEFAULT_USER_AGENT, PoliteClient, RetryExhausted, RobotsDisallowed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LISTING_URL = "https://prsindia.org/acts/parliament"
LINK = re.compile(r'<a href="(/files/bills_acts/acts_parliament/(\d{4})/[^"]+\.pdf)" title="([^"]*)"')


def listing(page: str, base: str = LISTING_URL) -> list[dict]:
    """Each distinct Act PDF on the listing page, in page order: year, title, pdf_url."""
    seen: dict[str, dict] = {}
    for href, year, title in LINK.findall(page):
        url = urljoin(base, quote(html.unescape(href), safe="/,()_-.'"))
        seen.setdefault(url, {"year": int(year), "title": html.unescape(title).strip(), "pdf_url": url})
    return list(seen.values())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch Central Act PDFs from PRS Legislative Research.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "prs")
    parser.add_argument("--since", type=int, default=2019, help="first year of Acts to fetch")
    parser.add_argument("--limit", type=int, help="fetch at most this many PDFs (a trial run)")
    parser.add_argument("--listing-url", default=LISTING_URL)
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    parser.add_argument("--no-ocr", action="store_true", help="do not OCR PDFs without a text layer")
    args = parser.parse_args(argv)

    client = PoliteClient(args.cache_dir / "http", user_agent=args.user_agent)
    page = client.get(args.listing_url)
    if page.status != 200:
        print(f"listing {args.listing_url}: HTTP {page.status}")
        return 1
    acts = [a for a in listing(page.body.decode("utf-8", errors="replace"), args.listing_url)
            if a["year"] >= args.since][:args.limit]
    texts = args.cache_dir / "texts"
    texts.mkdir(parents=True, exist_ok=True)
    pdf_extractor = extractor.extractor_version()
    engine = None if args.no_ocr else extractor.ocr_engine()
    failed = 0
    lines = []
    for act in acts:
        entry = {**act, "source": "prs", "listing_url": args.listing_url}
        try:
            response = client.get(act["pdf_url"])
            if response.status != 200:
                raise RetryExhausted(f"HTTP {response.status}")
        except (RetryExhausted, RobotsDisallowed) as exc:
            failed += 1
            lines.append({**entry, "ok": False, "error": str(exc)})
            continue
        lines.append({**entry, "ok": True, "sha256": response.sha256, "retrieved_at": response.retrieved_at})
        path = texts / f"{response.sha256}.json"
        if not path.exists():
            pdf = PoliteClient.body_path(args.cache_dir / "http", response.sha256)
            record = extractor.extract(pdf, response.sha256, pdf_extractor)
            if engine is not None and extractor.needs_ocr(record):
                record = extractor.with_ocr(pdf, record, engine)
            extractor.write_json(path, record)
    (args.cache_dir / "acts.jsonl").write_text(
        "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    print(f"{len(acts)} Acts since {args.since}: {len(acts) - failed} fetched, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
