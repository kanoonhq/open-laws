"""
state_act_documents stage (spec #20, ticket #22): indian_state_act_documents.parquet,
one row per PDF of a State work (enrich/state_acts.py groups the mirror
records into works).

- Mirror records with the same DSpace item (from the pdf_url bitstream path)
  and the same PDF collapse into one document, id {work_id}/doc/{item} (-2,
  -3, ... for further PDFs of one item, in sha256 order).
- Each document's text record (texts/{sha256}.json) gives its text_source,
  text_status, language and whether it is an Art. 348(3) English translation;
  the text itself is not published here (indian_state_act_sections holds it).
  A PDF without a text record fails the build: extract it first
  (scripts/extract_mirror_texts.py). A text record whose extraction failed
  (text null, with an error) is text_status extraction_failed; one whose file
  is not a PDF at all (not_pdf: India Code's error page, kept by the mirror
  under a PDF name) is text_status not_a_pdf. A scan the extractor OCR'd
  (--ocr: tesseract, used when confident) has text_source tesseract_ocr.
- segmentation, section_count and text_chars (the length of the normalised
  text the segmenter tiles) come from enrich/segment.py, whose memoised result
  the sections stage reuses.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

import pyarrow as pa
from crawlers.mirror import pdf_sha256

from enrich import MIRROR_TEXTS, V040, Coverage, DerivedTable, Row, Rows, counts, group_by, unique_ids
from enrich import segment as segmenter
from enrich.state_acts import BOOL, DOCUMENTS_FILE, INT32, PROVENANCE, STRING, dspace_item, provenance, state_works

ARCHIVE_OCR = "archive.org OCR"  # scripts/extract_mirror_texts.py ARCHIVE_OCR: the Internet Archive's own OCR

FILE = DOCUMENTS_FILE
# Producer/creator names of OCR software: the text layer came from OCR.
OCR_SOFTWARE = re.compile(
    r"omnipage|abbyy|finereader|paper capture|tesseract|readiris|scansoft|ocrmypdf|\bocr\b",
    re.IGNORECASE)
MIN_TEXT_CHARS = 200  # fewer non-space characters: no usable text layer
LEGACY_FONT_SHARE = 0.5  # more of the letters in Latin-1/Latin Extended, and no Devanagari: a legacy font
LANGUAGE_SHARE = 0.9  # a script with this share of the letters gives the language
ART_348 = re.compile(r"clause\s*\(\s*3\s*\)\s*of\s*article\s*348",
                                      re.IGNORECASE)
MISSING_SHOWN = 5  # missing text records named in the build error

SCHEMA = pa.schema([
    ("document_id", STRING), ("work_id", STRING), ("jurisdiction", STRING), ("dspace_item", INT32),
    ("title", STRING), ("record_count", INT32), ("pages", INT32), ("producer", STRING), ("creator", STRING),
    ("extractor", STRING), ("text_source", STRING), ("text_status", STRING), ("language", STRING),
    ("is_art_348_translation", BOOL), ("segmentation", STRING), ("section_count", INT32),
    ("text_chars", INT32), *PROVENANCE,
])


# Unicode blocks of the scripts the mirror's Acts are written in, and the language each gives when it
# has LANGUAGE_SHARE of the letters (Devanagari: Hindi; Bengali script also writes Assamese, labelled bn;
# Arabic script here is Urdu, of Jammu and Kashmir).
SCRIPT_BLOCKS = [("devanagari", "\u0900", "\u097f"), ("bengali", "\u0980", "\u09ff"),
                 ("gurmukhi", "\u0a00", "\u0a7f"), ("gujarati", "\u0a80", "\u0aff"),
                 ("oriya", "\u0b00", "\u0b7f"), ("tamil", "\u0b80", "\u0bff"), ("telugu", "\u0c00", "\u0c7f"),
                 ("kannada", "\u0c80", "\u0cff"), ("malayalam", "\u0d00", "\u0d7f"),
                 ("arabic", "\u0600", "\u06ff"), ("arabic", "\ufb50", "\ufdff"), ("arabic", "\ufe70", "\ufeff")]
SCRIPT_LANGUAGES = {"devanagari": "hi", "bengali": "bn", "gurmukhi": "pa", "gujarati": "gu", "oriya": "or",
                    "tamil": "ta", "telugu": "te", "kannada": "kn", "malayalam": "ml", "arabic": "ur"}
LANGUAGES = ("en", *SCRIPT_LANGUAGES.values(), "mixed")


def script_of(ch: str) -> str:
    if ch.isascii():
        return "latin"
    if "À" <= ch <= "ɏ":
        return "latin_extended"
    return next((name for name, low, high in SCRIPT_BLOCKS if low <= ch <= high), "other")


def letter_counts(text: str) -> Counter[str]:
    return Counter(script_of(ch) for ch in text if ch.isalpha())


def language_of(counts: Counter[str]) -> str:
    """en when Latin letters have LANGUAGE_SHARE of the letters, else the language of the script that
    has, else mixed."""
    letters = sum(counts.values())
    if counts["latin"] + counts["latin_extended"] >= LANGUAGE_SHARE * letters:
        return "en"
    return next((SCRIPT_LANGUAGES[script] for script in SCRIPT_LANGUAGES
                 if counts[script] >= LANGUAGE_SHARE * letters), "mixed")


def classify_text(record: Row) -> Row:
    """text_source, text_status, language and is_art_348_translation of a
    document from its text record."""
    text = record.get("text")
    if text is None:
        status = "not_a_pdf" if record.get("not_pdf") else "extraction_failed"
        return {"text_source": "none", "text_status": status, "language": None,
                "is_art_348_translation": False}
    if not text.strip():
        source = "none"
    elif (record.get("ocr") or {}).get("used"):
        source = "archive_org_ocr" if record["ocr"]["engine"] == ARCHIVE_OCR else "tesseract_ocr"
    elif OCR_SOFTWARE.search(f"{record.get('producer') or ''} {record.get('creator') or ''}"):
        source = "ocr_layer"
    else:
        source = "born_digital"
    counts = letter_counts(text)
    letters = sum(counts.values())
    language = None
    if sum(not ch.isspace() for ch in text) < MIN_TEXT_CHARS:
        status = "no_text_layer"
    elif not counts["devanagari"] and counts["latin_extended"] > LEGACY_FONT_SHARE * letters:
        status = "legacy_font"
    else:
        status = "extracted"
        language = language_of(counts)
    return {"text_source": source, "text_status": status, "language": language,
            "is_art_348_translation": bool(ART_348.search(text))}


def extractor_of(record: Row) -> str | None:
    """The tool that produced the record's text: the OCR engine and language
    when OCR text was used, else the text-layer extractor."""
    ocr = record.get("ocr") or {}
    if ocr.get("used") and ocr["engine"] == ARCHIVE_OCR:
        return ARCHIVE_OCR
    return f"{ocr['engine']} ({ocr['lang']}, {ocr['dpi']} dpi)" if ocr.get("used") else record.get("extractor")


def segmentation(text: str | None, text_status: str) -> Row:
    """segmentation (segmented, unsegmented; None without extracted text),
    section_count (its section rows in indian_state_act_sections) and
    text_chars (the normalised text those rows tile) of a document."""
    if text_status != "extracted":
        return {"segmentation": None, "section_count": 0, "text_chars": None}
    count = sum(s.unit == "section" for s in segmenter.segment(text or ""))
    return {"segmentation": "segmented" if count else "unsegmented", "section_count": count,
            "text_chars": len(segmenter.normalise(text or ""))}


def build(tables: Mapping[str, Rows]) -> Rows:
    return document_rows(tables, state_works(tables), "State Act")


def document_rows(tables: Mapping[str, Rows], works: list[tuple[str, str, Rows]], kind: str) -> Rows:
    """One row per distinct (DSpace item, PDF) of each work; kind names the
    works in the error for PDFs without a text record."""
    texts = {t["sha256"]: t for t in tables[MIRROR_TEXTS]}
    shas = {pdf_sha256(r.get("gcs_link")) for _, _, records in works for r in records} - {None}
    if missing := sorted(shas - texts.keys()):
        raise ValueError(f"{len(missing)} {kind} PDFs have no text record (texts/{{sha256}}.json): "
                         f"{', '.join(missing[:MISSING_SHOWN])}{', ...' if len(missing) > MISSING_SHOWN else ''}; "
                         "extract them with scripts/extract_mirror_texts.py")
    rows = []
    for work_id, code, records in works:
        documents: dict[tuple[int | None, str], Rows] = {}
        for r in records:
            if sha := pdf_sha256(r.get("gcs_link")):
                documents.setdefault((dspace_item(r), sha), []).append(r)
        # A gazette document (no DSpace item) is its work's doc/1.
        ids = unique_ids(f"{work_id}/doc/{1 if item is None else item}" for item, _ in documents)
        for document_id, ((item, sha), same) in zip(ids, documents.items(), strict=True):
            text = texts[sha]
            if span := same[0].get("text_span"):  # one of the Acts of a multi-Act State Gazette
                text = {**text, "text": (text.get("text") or "")[span[0]:span[1]]}
            classified = classify_text(text)
            rows.append({
                "document_id": document_id, "work_id": work_id, "jurisdiction": code, "dspace_item": item,
                "title": same[0]["metadata"]["Short Title"], "record_count": len(same),
                "pages": text.get("pages"), "producer": text.get("producer"), "creator": text.get("creator"),
                "extractor": extractor_of(text),
                **classified, **segmentation(text.get("text"), classified["text_status"]),
                **provenance(same[0]),
            })
    return rows


def coverage(rows: Rows) -> Coverage:
    return {"state_act_documents": document_census(rows)}


def document_census(rows: Rows) -> Coverage:
    return {
        "documents": len(rows),
        "records_collapsed": sum(d["record_count"] - 1 for d in rows),
        "text_source": counts(d["text_source"] for d in rows),
        "text_status": counts(d["text_status"] for d in rows),
        "language": counts(d["language"] for d in rows),
        "art_348_translations": sum(d["is_art_348_translation"] for d in rows),
        "by_jurisdiction": {code: {"documents": len(ds), "text_status": counts(d["text_status"] for d in ds)}
                            for code, ds in group_by(rows, "jurisdiction").items()},
    }


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="state_act_document.schema.json", build=build,
                     coverage=coverage, since=V040)
