"""
Commencement notifications (v0.9.0): the Extraordinary Gazette of India
notices by which the Central Government brings an Act, or some of its
provisions, into force ("In exercise of the powers conferred by sub-section
(2) of section 1 of the X Act, YYYY, the Central Government hereby appoints
the 1st day of July, 2024 as the date on which ... shall come into force"),
from Public Resource's archive.org mirror (collection gazetteofindia).

Steps, resumable (the client caches every response):
  1. the search API: items of the Extraordinary series (in.gazette.central.e.*,
     in.gazette.e.*) whose description says "into force" or cites section 1
     of an Act; kept when the subject does (crawlers/commencements.NOTICE);
  2. each item's metadata and archive.org's OCR text ({name}_djvu.txt); the
     text's first TEXT_CHARS characters are kept (a notice is short; a
     gazette carrying several keeps its first ones).

Output in --cache-dir (default .cache/commencements):
  http/           the client's cache and WARC files
  notices.jsonl   one line per item: identifier, date, gazette_id, ministry,
                  subject, listing_url, text_url, text_sha256, text,
                  retrieved_at (or ok false + error)

Usage:
  python scripts/crawlers/commencements.py [--limit N] [--workers 4]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from enrich import gazette_id  # noqa: E402
from crawlers.client import DEFAULT_USER_AGENT, MAX_PER_HOST, PoliteClient, RetryExhausted, RobotsDisallowed  # noqa: E402
from crawlers.egazette import description_fields  # noqa: E402
from crawlers.mirror import MirrorError  # noqa: E402
from crawlers.state_gazettes import download, original  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SEARCH_URL = "https://archive.org/advancedsearch.php"
QUERY = ('collection:gazetteofindia AND (identifier:in.gazette.central.e.* OR identifier:in.gazette.e.*) AND '
         '(description:"into force" OR description:"of section 1 of" OR description:"section 1 of the")')
ROWS = 100000
NOTICE = re.compile(r"(?:come|comes|came|coming)\s+into\s+force|section\s*1\s+of|"
                    r"sub-?\s?section\s*\(?\s*[23]\s*\)?\s*of\s+section\s*1", re.IGNORECASE)
TEXT_CHARS = 20000


def search_url() -> str:
    params = [("q", QUERY), ("fl[]", "identifier"), ("fl[]", "date"), ("fl[]", "description"),
              ("sort[]", "identifier asc"), ("rows", str(ROWS)), ("output", "json")]
    return f"{SEARCH_URL}?{urlencode(params)}"


def notices(search: dict) -> list[dict]:
    out = []
    for doc in search["response"]["docs"]:
        fields = description_fields(doc.get("description") or "")
        subject = fields.get("Subject", "")
        if NOTICE.search(subject):
            out.append({"identifier": doc["identifier"], "date": str(doc.get("date", ""))[:10],
                        "gazette_id": gazette_id(fields.get("Gazette ID")), "ministry": fields.get("Ministry"),
                        "subject": subject})
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch commencement notifications from the Gazette of India mirror.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "commencements")
    parser.add_argument("--limit", type=int, help="fetch at most this many notices (a trial run)")
    parser.add_argument("--workers", type=int, default=4, help="items fetched at once (see --per-host)")
    parser.add_argument("--per-host", type=int, default=MAX_PER_HOST,
                        help=f"requests at a time to any one host (default {MAX_PER_HOST})")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    args = parser.parse_args(argv)
    client = PoliteClient(args.cache_dir / "http", user_agent=args.user_agent, max_per_host=args.per_host)
    page = client.get(search_url())
    if page.status != 200:
        print(f"search: HTTP {page.status}")
        return 1
    found = notices(json.loads(page.body))[:args.limit]

    def fetch(item: dict) -> dict:
        entry = {**item, "listing_url": f"https://archive.org/details/{item['identifier']}"}
        try:
            meta = client.get(f"https://archive.org/metadata/{item['identifier']}")
            if meta.status != 200:
                raise RetryExhausted(f"metadata HTTP {meta.status}")
            djvu = original(json.loads(meta.body), "_djvu.txt")
            if djvu is None:
                raise RetryExhausted("no OCR text in the item")
            url, body, sha256, retrieved = download(client, item["identifier"], djvu[0])
        except (RetryExhausted, RobotsDisallowed, MirrorError, ValueError) as exc:
            return {**entry, "ok": False, "error": str(exc)}
        text = body.read_text(encoding="utf-8", errors="replace")[:TEXT_CHARS]
        return {**entry, "ok": True, "text_url": url, "text_sha256": sha256, "text": text,
                "retrieved_at": retrieved}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        lines = list(pool.map(fetch, found))
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    (args.cache_dir / "notices.jsonl").write_text(
        "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    failed = sum(not line["ok"] for line in lines)
    print(f"{len(lines)} notices: {len(lines) - failed} fetched, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
