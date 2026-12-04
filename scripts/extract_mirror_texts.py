"""
Open Laws India — Mirror PDF Text Extraction
============================================
Turns each verified PDF in the India Code mirror cache (fetched by
scripts/crawlers/mirror.py) into a text record, so the build reads text records
only and never opens a PDF. poppler's pdfinfo and pdftotext run as subprocesses
in a process pool; the pdftotext version is recorded in every record.

Text record, written to {cache-dir}/texts/{sha256}.json:
  sha256, pages, producer, creator   from pdfinfo (null when absent)
  extractor                          e.g. "pdftotext 26.11.0"
  text                               pdftotext in reading order (no -layout),
                                     a form feed ending each page
  error                              only when extraction failed (text is null)

A PDF that already has a record is skipped, so a re-run resumes. The run exits
non-zero only if a selected PDF is missing from the cache.

Usage:
  python scripts/extract_mirror_texts.py --select state [--limit N] [--workers 8]
  (--select: state | central | subordinate | all)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from crawlers.mirror import SELECTIONS, cached_pdf, read_records, select_pdfs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PDF_HEADER_WINDOW = 1024  # readers accept %PDF anywhere in the first 1 KiB
INFO_LINE = re.compile(r"([^:]+):\s*(.*)")


def extractor_version() -> str:
    """"pdftotext X.Y.Z", from the first line of `pdftotext -v` (printed on stderr)."""
    run = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True, check=False)
    match = re.search(r"pdftotext version (\S+)", run.stderr + run.stdout)
    if not match:
        raise RuntimeError("pdftotext not found or its version is unreadable")
    return f"pdftotext {match.group(1)}"


def pdf_info(pdf: Path) -> dict[str, str]:
    run = subprocess.run(["pdfinfo", "-enc", "UTF-8", str(pdf)], capture_output=True,
                         check=True)
    lines = run.stdout.decode("utf-8", errors="replace").splitlines()
    return {m.group(1): m.group(2).strip() for line in lines if (m := INFO_LINE.match(line))}


def extract(pdf: Path, sha256: str, extractor: str) -> dict:
    """The text record of one PDF; a poppler failure gives text null + error,
    and a body with no %PDF header (the mirror keeps India Code's error page
    under a PDF name for some records) gives text null + not_pdf, unparsed."""
    record: dict = {"sha256": sha256, "pages": None, "producer": None, "creator": None,
                    "extractor": extractor, "text": None}
    head = pdf.read_bytes()[:PDF_HEADER_WINDOW]
    if b"%PDF" not in head:
        return {**record, "not_pdf": True, "error": f"not a PDF: {head[:40]!r}"}
    try:
        info = pdf_info(pdf)
        record["pages"] = int(info["Pages"]) if info.get("Pages") else None
        record["producer"] = info.get("Producer") or None
        record["creator"] = info.get("Creator") or None
        run = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
                             capture_output=True, check=True)
        record["text"] = run.stdout.decode("utf-8", errors="replace")
    except subprocess.CalledProcessError as error:
        stderr = error.stderr.decode("utf-8", errors="replace").strip()
        record["error"] = f"{Path(error.cmd[0]).name} exit {error.returncode}: {stderr}"
    return record


def write_json(path: Path, record: dict) -> None:
    """Write via a temporary file, so an interrupted run leaves no partial record."""
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def extract_one(cache_dir: Path, sha256: str, extractor: str) -> str:
    """Extract one PDF into texts/; returns "extracted", "failed" or "missing"."""
    pdf = cached_pdf(cache_dir, sha256)
    if pdf is None:
        return "missing"
    record = extract(pdf, sha256, extractor)
    write_json(cache_dir / "texts" / f"{sha256}.json", record)
    return "failed" if record["text"] is None else "extracted"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract text records from mirror PDFs.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "mirror")
    parser.add_argument("--select", choices=SELECTIONS, default="state")
    parser.add_argument("--limit", type=int, help="extract at most N PDFs (for a trial run)")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)

    texts = args.cache_dir / "texts"
    texts.mkdir(parents=True, exist_ok=True)
    shas = select_pdfs(read_records(args.cache_dir / "meta"), args.select)
    todo = [sha for sha in shas if not (texts / f"{sha}.json").exists()]
    done = len(shas) - len(todo)
    if args.limit is not None:
        todo = todo[:args.limit]
    extractor = extractor_version()
    counts = {"extracted": 0, "failed": 0, "missing": 0}
    with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for outcome in pool.map(extract_one, [args.cache_dir] * len(todo), todo,
                                [extractor] * len(todo), chunksize=4):
            counts[outcome] += 1
    print(f"{len(shas)} selected, {done} already extracted; "
          f"extracted {counts['extracted']}, failed {counts['failed']}, "
          f"missing from cache {counts['missing']}")
    return 1 if counts["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())
