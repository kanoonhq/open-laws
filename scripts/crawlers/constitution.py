"""
The Constitution of India (v0.7.0): the Ministry of Law and Justice's English
text "as on 1st May, 2026" (through the Constitution (One Hundred and Sixth
Amendment) Act, 2023), an India Code PDF. legislative.gov.in and India Code
refuse this crawler, so the PDF comes from the Hugging Face dataset
GSMS-B/constitution-of-india-json, which republishes it unchanged, at a pinned
revision, verified against its SHA-256. Only the PDF is used: the text is
extracted here, not taken from that dataset's JSON.

Output in --cache-dir (default .cache/constitution), the layout of
scripts/crawlers/prs.py, so the build reads both the same way:
  http/                 the client's cache and WARC files
  acts.jsonl            one line: source, doc_type, year, title, pdf_url, listing_url, sha256
  texts/{sha256}.json   the text record

Usage:
  python scripts/crawlers/constitution.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract_mirror_texts as extractor  # noqa: E402
from crawlers.client import DEFAULT_USER_AGENT, PoliteClient  # noqa: E402
from crawlers.mirror import fetch_verified  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
HF_DATASET = "GSMS-B/constitution-of-india-json"
HF_REVISION = "89ddd020826d61f5036350c621cdc024d425bef2"
PDF_NAME = "The%20Constitution%20of%20India%20in%20English%202026.pdf"
PDF_URL = f"https://huggingface.co/datasets/{HF_DATASET}/resolve/{HF_REVISION}/{PDF_NAME}"
PDF_SHA256 = "5b1a6b7632eeaee87f50d6e04e97dfbf3bbaa9e0984f30b9ab5e283881291642"
TITLE = "The Constitution of India"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch the Constitution of India PDF.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "constitution")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    args = parser.parse_args(argv)

    client = PoliteClient(args.cache_dir / "http", user_agent=args.user_agent)
    response = fetch_verified(client, PDF_URL, PDF_SHA256)
    texts = args.cache_dir / "texts"
    texts.mkdir(parents=True, exist_ok=True)
    path = texts / f"{PDF_SHA256}.json"
    if not path.exists():
        pdf = PoliteClient.body_path(args.cache_dir / "http", response.sha256)
        extractor.write_json(path, extractor.extract(pdf, PDF_SHA256, extractor.extractor_version()))
    line = {"source": "constitution", "doc_type": "constitution", "year": 1950, "title": TITLE,
            "pdf_url": PDF_URL, "listing_url": f"https://huggingface.co/datasets/{HF_DATASET}/tree/{HF_REVISION}",
            "ok": True, "sha256": PDF_SHA256}
    (args.cache_dir / "acts.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
    print(f"{TITLE}: {PDF_SHA256} ({len(response.body):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
