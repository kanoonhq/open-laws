"""
Open Laws India — India Code Mirror Fetcher
===========================================
India Code (indiacode.nic.in) refuses this project's crawler, so the State Act
corpus is procured from a public mirror of it: the Hugging Face dataset
RUDXLABS/india-central-state-acts (metadata index, crawled from India Code in
mid-2024) and its PDFs on the Internet Archive item india-central-state-acts
(Public Domain Mark), stored as {sha256}.pdf inside 256 zip shards.

This script fetches, under the PROCUREMENT_PLAN §6 politeness policy:
  1. the three metadata files at a pinned dataset revision, and
  2. the PDFs a selection needs, one file at a time from inside the zips.
Every PDF is checked against the SHA-256 its mirror name promises. archive.org
answers with a redirect to a datanode; each hop goes through the same polite
client, so each host keeps its own pacing and robots.txt.

Layout of --cache-dir (default .cache/mirror):
  http/                  the PoliteClient cache + WARC archive (see record.py)
  meta/{file}.jsonl      the metadata files, as fetched
  pdfs.jsonl             one line per fetched PDF: sha256, ok, size, url

Usage:
  python scripts/crawlers/mirror.py --select state [--limit N] [--workers 8]
  (--select: state | central | subordinate | all)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import threading
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from crawlers.client import (  # noqa: E402
    DEFAULT_USER_AGENT,
    Clock,
    PoliteClient,
    Response,
    RetryExhausted,
    Rng,
    RobotsDisallowed,
)

ROOT = Path(__file__).resolve().parents[2]
HF_DATASET = "RUDXLABS/india-central-state-acts"
HF_REVISION = "a2d267184d66fc260a712e4c4eea1aa40f0af5b2"  # pinned: the 2026-07-30 revision
HF_BASE = f"https://huggingface.co/datasets/{HF_DATASET}/resolve/{HF_REVISION}/"
META_FILES = ("metadata/acts.jsonl", "metadata/acts_new.jsonl", "metadata/central_acts.jsonl")
HTTP_DIR = "http"  # the PoliteClient cache under --cache-dir
IA_ITEM = "india-central-state-acts"
IA_BASE = f"https://archive.org/download/{IA_ITEM}/"
MAX_REDIRECTS = 5
SELECTIONS = ("state", "central", "subordinate", "all")
PDF_NAME = re.compile(r"pdfs/([0-9a-f]{64})\.pdf")


class MirrorError(Exception):
    """A mirror file could not be fetched or failed its checksum."""


def mirror_url(sha256: str, ia_base: str = IA_BASE) -> str:
    """The archive.org URL of one PDF inside its zip shard (sharded by hash prefix)."""
    return f"{ia_base}pdfs-{sha256[:2]}.zip/{sha256}.pdf"


def pdf_sha256(gcs_link: str | None) -> str | None:
    match = PDF_NAME.fullmatch(gcs_link or "")
    return match.group(1) if match else None


def is_state(record: dict) -> bool:
    return (record["metadata"].get("Type") or "").upper() == "STATE"


def read_records(meta_dir: Path) -> Iterator[dict]:
    for name in META_FILES:
        with open(meta_dir / Path(name).name, encoding="utf-8") as lines:
            for line in lines:
                yield json.loads(line)


def select_pdfs(records: Iterable[dict], selection: str) -> list[str]:
    """SHA-256s of the PDFs a selection needs, de-duplicated, in a stable order:
    state = State Act PDFs; central = the other main-document PDFs;
    subordinate = rules, notifications and the like linked from any Act."""
    chosen: dict[str, None] = {}
    for record in records:
        main = pdf_sha256(record.get("gcs_link"))
        if main and (selection == "all" or (selection == "state") == is_state(record)
                     and selection in ("state", "central")):
            chosen[main] = None
        if selection in ("subordinate", "all"):
            for link in record["other_links"]:
                if sha := pdf_sha256(link.get("gcs_link")):
                    chosen[sha] = None
    return sorted(chosen)


def by_shard_round_robin(shas: list[str]) -> list[str]:
    """One PDF from each zip shard in turn: shards live on different archive.org
    datanodes, so parallel fetches spread over hosts instead of queueing on
    one (each host still gets at most 2 connections)."""
    shards: dict[str, list[str]] = {}
    for sha in shas:
        shards.setdefault(sha[:2], []).append(sha)
    queues = [shards[prefix] for prefix in sorted(shards)]
    return [queue[i] for i in range(max(map(len, queues), default=0))
            for queue in queues if i < len(queue)]


def follow(client: PoliteClient, url: str) -> Response:
    """GET url, following up to MAX_REDIRECTS redirects, each through the client."""
    for _ in range(MAX_REDIRECTS + 1):
        response = client.get(url)
        if response.status not in (301, 302, 303, 307, 308):
            return response
        location = dict((k.lower(), v) for k, v in response.headers).get("location")
        if not location:
            raise MirrorError(f"{url}: HTTP {response.status} without a Location")
        url = urljoin(url, location)
    raise MirrorError(f"{url}: more than {MAX_REDIRECTS} redirects")


def fetch_verified(client: PoliteClient, url: str, sha256: str | None = None) -> Response:
    response = follow(client, url)
    if response.status != 200:
        raise MirrorError(f"{url}: HTTP {response.status}")
    if sha256 is not None and response.sha256 != sha256:
        raise MirrorError(f"{url}: body sha256 {response.sha256} != {sha256}")
    return response


def fetch_metadata(client: PoliteClient, meta_dir: Path, hf_base: str = HF_BASE) -> None:
    meta_dir.mkdir(parents=True, exist_ok=True)
    for name in META_FILES:
        response = fetch_verified(client, hf_base + name)
        (meta_dir / Path(name).name).write_bytes(response.body)


def main(argv: list[str] | None = None, clock: Clock | None = None, rng: Rng | None = None,
         hf_base: str = HF_BASE, ia_base: str = IA_BASE) -> int:
    parser = argparse.ArgumentParser(description="Fetch the India Code mirror (metadata + PDFs).")
    parser.add_argument("--select", choices=SELECTIONS, default="state")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "mirror")
    parser.add_argument("--limit", type=int, help="fetch at most this many PDFs (a trial run)")
    parser.add_argument("--workers", type=int, default=8,
                        help="parallel fetches; each host still gets at most 2")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT,
                        help="must contain the project repo URL; a browser User-Agent is refused")
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    try:
        client = PoliteClient(args.cache_dir / HTTP_DIR, user_agent=args.user_agent,
                              clock=clock, rng=rng)
    except ValueError as exc:
        parser.error(str(exc))
    meta_dir = args.cache_dir / "meta"
    fetch_metadata(client, meta_dir, hf_base)
    wanted = by_shard_round_robin(select_pdfs(read_records(meta_dir), args.select))[:args.limit]

    log_lock = threading.Lock()
    log_path = args.cache_dir / "pdfs.jsonl"

    def fetch(sha: str) -> bool:
        try:
            response = fetch_verified(client, mirror_url(sha, ia_base), sha)
            entry = {"sha256": sha, "ok": True, "size": len(response.body),
                     "cached": response.from_cache}
        except (MirrorError, RetryExhausted, RobotsDisallowed, ValueError) as exc:
            entry = {"sha256": sha, "ok": False, "error": str(exc)}
        with log_lock, open(log_path, "a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
        return entry["ok"]

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(fetch, wanted))
    failed = results.count(False)
    print(f"{len(wanted)} PDFs ({args.select}): {len(wanted) - failed} ok, {failed} failed.")
    return 1 if failed else 0


def cached_pdf(cache_dir: Path, sha256: str) -> Path | None:
    """The cached body of a verified PDF (bodies are named by their SHA-256)."""
    path = PoliteClient.body_path(cache_dir / HTTP_DIR, sha256)
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
        return path
    return None


if __name__ == "__main__":
    sys.exit(main())
