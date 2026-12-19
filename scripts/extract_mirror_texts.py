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
  ocr                                only with --ocr, for a PDF whose text layer
                                     has fewer than 200 non-space characters:
                                     {engine, lang, dpi, confidence, used}.
                                     The pages are rasterised (pdftoppm) and
                                     read by tesseract; when the mean word
                                     confidence is at least 70 (used: true),
                                     text is the OCR text, a form feed ending
                                     each page. Otherwise the text layer is
                                     kept and the attempt is recorded, so it
                                     is not retried.
                                     When English OCR is not used, the script
                                     is detected (tesseract --psm 0) and a
                                     Devanagari scan is OCR'd again in hin+eng;
                                     ocr then also has script (null: none
                                     found), and that attempt is not retried.

A PDF that already has a record is skipped, so a re-run resumes; with --ocr, a
record without a usable text layer and no OCR attempt is redone. The run exits
non-zero only if a selected PDF is missing from the cache.

Usage:
  python scripts/extract_mirror_texts.py --select state [--limit N] [--workers 8] [--ocr]
  (--select: state | central | subordinate | all)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from crawlers.mirror import SELECTIONS, cached_pdf, read_records, select_pdfs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PDF_HEADER_WINDOW = 1024  # readers accept %PDF anywhere in the first 1 KiB
INFO_LINE = re.compile(r"([^:]+):\s*(.*)")
MIN_TEXT_CHARS = 200  # fewer non-space characters: no usable text layer (as enrich/state_act_documents.py)
OCR_LANG = "eng"
# A scan English OCR cannot read is retried in the language of the script
# tesseract's orientation and script detection finds on its first pages (with
# English, for bilingual gazettes). Arabic script in these records is Urdu
# (Jammu and Kashmir); Devanagari is read as Hindi, which also covers Marathi
# and Sanskrit letters. A legacy-font PDF (text layer in a non-Unicode font)
# is OCR'd the same way, from its detected script, Latin giving English.
SCRIPT_LANGS = {"Devanagari": "hin+eng", "Bengali": "ben+eng", "Gujarati": "guj+eng", "Gurmukhi": "pan+eng",
                "Kannada": "kan+eng", "Malayalam": "mal+eng", "Oriya": "ori+eng", "Tamil": "tam+eng",
                "Telugu": "tel+eng", "Arabic": "urd+eng"}
LEGACY_FONT_SHARE = 0.5  # as enrich/state_act_documents.py: Latin-1/Extended letters, no Devanagari
SCRIPT_PAGES = 3  # pages tried for script detection (a cover page may be blank)
OCR_DPI = 300
MIN_OCR_CONFIDENCE = 70.0  # mean tesseract word confidence (0-100) for OCR text to be used
MAX_OCR_PAGES = 200  # longer scans are not OCR'd (recorded with confidence null)


def extractor_version() -> str:
    """"pdftotext X.Y.Z", from the first line of `pdftotext -v` (printed on stderr)."""
    run = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True, check=False)
    match = re.search(r"pdftotext version (\S+)", run.stderr + run.stdout)
    if not match:
        raise RuntimeError("pdftotext not found or its version is unreadable")
    return f"pdftotext {match.group(1)}"


def ocr_engine() -> str:
    """"tesseract X.Y.Z", from the first line of `tesseract --version`."""
    run = subprocess.run(["tesseract", "--version"], capture_output=True, text=True, check=False)
    match = re.search(r"tesseract (\S+)", run.stdout + run.stderr)
    if not match:
        raise RuntimeError("tesseract not found or its version is unreadable")
    return f"tesseract {match.group(1)}"


def needs_ocr(record: dict) -> bool:
    """A record of a real PDF whose text layer is too thin to use, with no OCR attempt yet."""
    text = record.get("text")
    return (text is not None and "ocr" not in record
            and sum(not ch.isspace() for ch in text) < MIN_TEXT_CHARS)


def needs_script_ocr(record: dict) -> bool:
    """A record English OCR could not read, whose script has not been detected
    yet, or was detected before its language had an OCR model listed here."""
    ocr = record.get("ocr") or {}
    return (ocr.get("lang") == OCR_LANG and not ocr.get("used") and ocr.get("confidence") is not None
            and ("script" not in ocr or ocr["script"] in SCRIPT_LANGS))


def is_legacy_font(text: str | None) -> bool:
    """A text layer of at least MIN_TEXT_CHARS whose letters are mostly
    Latin-1/Latin Extended with no Devanagari: glyphs of a non-Unicode font."""
    if text is None or sum(not ch.isspace() for ch in text) < MIN_TEXT_CHARS:
        return False
    letters = [ch for ch in text if ch.isalpha()]
    extended = sum("À" <= ch <= "ɏ" for ch in letters)
    return not any("ऀ" <= ch <= "ॿ" for ch in letters) and extended > LEGACY_FONT_SHARE * len(letters)


def needs_legacy_ocr(record: dict) -> bool:
    """A legacy-font record with no OCR attempt yet."""
    return "ocr" not in record and is_legacy_font(record.get("text"))


def ocr_script(pdf: Path, pages: int) -> str | None:
    """The script tesseract's orientation and script detection (--psm 0) finds
    on the first page where it finds one, of the first SCRIPT_PAGES."""
    with tempfile.TemporaryDirectory() as tmp:
        image = Path(tmp) / "p"
        for page in range(1, min(pages, SCRIPT_PAGES) + 1):
            subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(OCR_DPI), "-gray",
                            "-png", "-singlefile", str(pdf), str(image)], capture_output=True, check=True)
            run = subprocess.run(["tesseract", f"{image}.png", "-", "--psm", "0"],
                                 capture_output=True, text=True, check=False)
            if match := re.search(r"^Script:\s*(\S+)", run.stdout, re.MULTILINE):
                return match.group(1)
    return None


def tsv_text(tsv: str) -> tuple[str, list[float]]:
    """The text of one page from tesseract's TSV output (words joined by spaces,
    lines by newlines, blocks and paragraphs by a blank line) and the
    confidences of its words."""
    lines: dict[tuple[int, ...], list[str]] = {}
    confidences = []
    for row in tsv.splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5" or not cols[11].strip():
            continue
        lines.setdefault(tuple(int(c) for c in cols[2:5]), []).append(cols[11])
        confidences.append(float(cols[10]))
    out, last = [], None
    for key, words in lines.items():
        if last is not None:
            out.append("\n\n" if key[:2] != last[:2] else "\n")
        out.append(" ".join(words))
        last = key
    return "".join(out) + ("\n" if out else ""), confidences


def ocr_pages(pdf: Path, pages: int, lang: str = OCR_LANG) -> tuple[str, float | None]:
    """OCR text of every page (a form feed ending each) and the mean word confidence."""
    texts, confidences = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for page in range(1, pages + 1):
            image = Path(tmp) / f"p{page}"
            subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(OCR_DPI), "-gray",
                            "-png", "-singlefile", str(pdf), str(image)], capture_output=True, check=True)
            run = subprocess.run(["tesseract", f"{image}.png", "-", "-l", lang, "tsv"],
                                 capture_output=True, check=True)
            text, confs = tsv_text(run.stdout.decode("utf-8", errors="replace"))
            texts.append(text + "\f")
            confidences += confs
    return "".join(texts), (round(sum(confidences) / len(confidences), 1) if confidences else None)


def with_ocr(pdf: Path, record: dict, engine: str, lang: str = OCR_LANG, script: str | None = None) -> dict:
    """The record with an OCR attempt in lang: OCR text replaces the text layer
    when its mean word confidence is high enough. A script attempt records the
    detected script."""
    pages = record.get("pages") or 0
    text, confidence = ocr_pages(pdf, pages, lang) if 0 < pages <= MAX_OCR_PAGES else ("", None)
    used = confidence is not None and confidence >= MIN_OCR_CONFIDENCE
    ocr = {"engine": engine, "lang": lang, "dpi": OCR_DPI, "confidence": confidence, "used": used,
           **({"script": script} if script else {})}
    return {**record, "ocr": ocr, **({"text": text} if used else {})}


ARCHIVE_OCR = "archive.org OCR"  # the engine of a record whose text is archive.org's OCR of the item ({name}_djvu.txt)


def with_archive_ocr(record: dict, text: str) -> dict:
    """The record of a scan with archive.org's own OCR of the item as its text,
    used instead of OCR'ing the page images here when archive.org has one."""
    ocr = {"engine": ARCHIVE_OCR, "lang": None, "dpi": None, "confidence": None, "used": bool(text.strip())}
    return {**record, "ocr": ocr, **({"text": text} if ocr["used"] else {})}


def with_script_ocr(pdf: Path, record: dict, engine: str) -> dict:
    """The record of a scan English OCR could not read, retried in its script's
    language; else marked with the script found (null: none), not retried again."""
    script = ocr_script(pdf, record.get("pages") or 0)
    if script in SCRIPT_LANGS:
        return with_ocr(pdf, record, engine, SCRIPT_LANGS[script], script)
    return {**record, "ocr": {**record["ocr"], "script": script}}


def with_legacy_ocr(pdf: Path, record: dict, engine: str) -> dict:
    """The record of a legacy-font PDF, OCR'd in its detected script's language
    (Latin: English); with no OCR model for the script, marked with the script
    found and not OCR'd, keeping its text layer."""
    script = ocr_script(pdf, record.get("pages") or 0)
    lang = SCRIPT_LANGS.get(script or "") or (OCR_LANG if script == "Latin" else None)
    if lang:
        return with_ocr(pdf, record, engine, lang, script)
    return {**record, "ocr": {"engine": engine, "lang": None, "dpi": OCR_DPI, "confidence": None, "used": False,
                              "script": script}}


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


def extract_one(cache_dir: Path, sha256: str, extractor: str, engine: str | None = None) -> str:
    """Extract one PDF into texts/ (OCR'ing a thin text layer when engine is
    given); returns "extracted", "failed" or "missing"."""
    pdf = cached_pdf(cache_dir, sha256)
    if pdf is None:
        return "missing"
    path = cache_dir / "texts" / f"{sha256}.json"
    record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else extract(pdf, sha256, extractor)
    if engine is not None and (needs_ocr(record) or needs_script_ocr(record) or needs_legacy_ocr(record)):
        try:
            record = with_legacy_ocr(pdf, record, engine) if needs_legacy_ocr(record) else record
            record = with_ocr(pdf, record, engine) if needs_ocr(record) else record
            record = with_script_ocr(pdf, record, engine) if needs_script_ocr(record) else record
        except subprocess.CalledProcessError as error:
            record = {**record, "ocr": {"engine": engine, "lang": OCR_LANG, "dpi": OCR_DPI, "confidence": None,
                                        "used": False, "error": f"{Path(error.cmd[0]).name} exit {error.returncode}"}}
    write_json(cache_dir / "texts" / f"{sha256}.json", record)
    return "failed" if record["text"] is None else "extracted"


def needs_any_ocr(path: Path) -> bool:
    record = json.loads(path.read_text(encoding="utf-8"))
    return needs_ocr(record) or needs_script_ocr(record) or needs_legacy_ocr(record)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract text records from mirror PDFs.")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "mirror")
    parser.add_argument("--select", choices=SELECTIONS, default="state")
    parser.add_argument("--limit", type=int, help="extract at most N PDFs (for a trial run)")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--ocr", action="store_true",
                        help="OCR (tesseract: English, then the detected script's language for scans English "
                             "cannot read) PDFs without a usable text layer, and legacy-font PDFs")
    args = parser.parse_args(argv)

    texts = args.cache_dir / "texts"
    texts.mkdir(parents=True, exist_ok=True)
    shas = select_pdfs(read_records(args.cache_dir / "meta"), args.select)
    todo = [sha for sha in shas if not (texts / f"{sha}.json").exists()
            or (args.ocr and needs_any_ocr(texts / f"{sha}.json"))]
    done = len(shas) - len(todo)
    if args.limit is not None:
        todo = todo[:args.limit]
    extractor = extractor_version()
    engine = ocr_engine() if args.ocr else None
    counts = {"extracted": 0, "failed": 0, "missing": 0}
    with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for outcome in pool.map(extract_one, [args.cache_dir] * len(todo), todo,
                                [extractor] * len(todo), [engine] * len(todo), chunksize=4):
            counts[outcome] += 1
    print(f"{len(shas)} selected, {done} already extracted; "
          f"extracted {counts['extracted']}, failed {counts['failed']}, "
          f"missing from cache {counts['missing']}")
    return 1 if counts["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())
