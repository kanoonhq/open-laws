"""
state_acts stage (spec #20, ticket #22): State and Union territory Acts from
the India Code mirror, as two derived tables.

- indian_state_act_documents.parquet: one row per PDF of a work. Mirror
  records with the same DSpace item (from the pdf_url bitstream path) and the
  same PDF collapse into one document, id {work_id}/doc/{item} (-2, -3, ... for
  further PDFs of one item, in sha256 order). Each document's text record
  (texts/{sha256}.json) gives its text_source, text_status, language and
  whether it is an Art. 348(3) English translation; the text itself is not
  published here.
- indian_state_acts.parquet: one row per work, keyed by (Location ->
  jurisdiction code, Act Year, Act Number); work_id is
  in-{code}/{doc_type}/{year}/{number}. A work's fields come from its
  lowest-numbered DSpace item. A record with no PDF yields a work with zero
  documents, whose text_status is no_document.

Inputs: tables[MIRROR_RECORDS] / tables[MIRROR_TEXTS] (the --mirror-dir), the
jurisdictions table, and curated/state_locations.csv, which maps every mirror
Location to a jurisdiction code (an unmapped Location fails the build).
Records whose metadata.Type is not STATE are not State Acts; listing stubs (no
metadata) have no Type and are skipped.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path

import pyarrow as pa
from crawlers.mirror import is_state, mirror_url, pdf_sha256

from enrich import CURATED_DIR, MIRROR_RECORDS, MIRROR_TEXTS, Coverage, DerivedTable, Row, Rows, unique_ids
from enrich import jurisdictions as jurisdictions_stage
from enrich import segment as segmenter
from enrich.dates import calendar_date, iso_date

WORKS_FILE = "indian_state_acts.parquet"
DOCUMENTS_FILE = "indian_state_act_documents.parquet"
LOCATIONS_CSV = "state_locations.csv"
HANDLE_URL = "https://www.indiacode.nic.in/handle/123456789/{item}"
DSPACE_ITEM = re.compile(r"/bitstream/123456789/(\d+)/")
# The last kind word of a title names its doc_type ("... (Regulation) Act" is an Act).
KIND_WORD = re.compile(r"\b(act|adhiniyam|ordinance|adhyadesh|regulations?|viniyam)\b", re.IGNORECASE)
DOC_TYPES = {"ordinance": "ordinance", "adhyadesh": "ordinance", "regulation": "regulation",
             "regulations": "regulation", "viniyam": "regulation"}
# Producer/creator names of OCR software: the text layer came from OCR.
OCR_SOFTWARE = re.compile(r"omnipage|abbyy|finereader|paper capture|tesseract|readiris|scansoft|ocrmypdf|\bocr\b",
                          re.IGNORECASE)
MIN_TEXT_CHARS = 200  # fewer non-space characters: no usable text layer
LEGACY_FONT_SHARE = 0.5  # more of the letters in Latin-1/Latin Extended, and no Devanagari: a legacy font
LANGUAGE_SHARE = 0.9  # a script with this share of the letters gives the language
ART_348 = re.compile(r"clause\s*\(\s*3\s*\)\s*of\s*article\s*348", re.IGNORECASE)
# Best first: a work's text_status is its best document's.
TEXT_STATUSES = ("extracted", "legacy_font", "no_text_layer", "no_document")

STRING, INT32, BOOL = pa.string(), pa.int32(), pa.bool_()
PROVENANCE = [("source_url", STRING), ("pdf_url", STRING), ("mirror_url", STRING), ("source_sha256", STRING)]
WORKS_SCHEMA = pa.schema([
    ("work_id", STRING), ("jurisdiction", STRING), ("enacting_jurisdiction", STRING), ("location", STRING),
    ("doc_type", STRING), ("act_year", INT32), ("act_number", STRING), ("title", STRING),
    ("long_title", STRING), ("department", STRING), ("enactment_date", STRING), ("enforcement_date", STRING),
    ("document_count", INT32), ("text_status", STRING), ("section_count", INT32), *PROVENANCE,
])
DOCUMENTS_SCHEMA = pa.schema([
    ("document_id", STRING), ("work_id", STRING), ("jurisdiction", STRING), ("dspace_item", INT32),
    ("title", STRING), ("record_count", INT32), ("pages", INT32), ("producer", STRING), ("creator", STRING),
    ("extractor", STRING), ("text_source", STRING), ("text_status", STRING), ("language", STRING),
    ("is_art_348_translation", BOOL), ("segmentation", STRING), ("section_count", INT32), *PROVENANCE,
])


def load_locations(jurisdictions: Rows, curated_dir: Path = CURATED_DIR) -> dict[str, tuple[str, str | None]]:
    """Location -> (code, historical_code) from curated/state_locations.csv;
    raises ValueError when a code is not a jurisdiction or a Location repeats."""
    _, rows = jurisdictions_stage.read_curated(curated_dir / LOCATIONS_CSV)
    codes = {j["code"] for j in jurisdictions}
    errors = [f"{r['location']}: {column} {r[column]} is not a jurisdiction code"
              for r in rows for column in ("code", "historical_code") if r[column] and r[column] not in codes]
    errors += [f"Location {loc} is mapped twice"
               for loc in jurisdictions_stage.repeated_values(r["location"] for r in rows)]
    if errors:
        raise ValueError(f"{LOCATIONS_CSV}: " + "; ".join(errors))
    return {r["location"]: (r["code"], r["historical_code"] or None) for r in rows}


def doc_type(title: str) -> str:
    words = KIND_WORD.findall(title)
    return DOC_TYPES.get(words[-1].lower(), "act") if words else "act"


def parse_date(value: str | None) -> str | None:
    """An ISO date from YYYY-MM-DD or DD-MM-YYYY (also with / or .), else None:
    free text such as "By Notification" or several dates is never guessed."""
    value = (value or "").strip()
    if m := re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", value):
        return calendar_date(value) or iso_date(*m.groups())
    if m := re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", value):
        return iso_date(m[3], m[2], m[1])
    return None


def enacting_jurisdiction(code: str, historical_code: str | None, enacted: str | None,
                          by_code: Mapping[str, Row]) -> str | None:
    """The legislature's jurisdiction: code, unless the Act predates code's
    valid_from; then historical_code if given, else code's only predecessor
    (successor_of), applied again to that unit. None when the date is unknown."""
    if enacted is None:
        return None
    while True:
        unit = by_code[code]
        if unit["valid_from"] is None or enacted >= unit["valid_from"]:
            return code
        predecessor = historical_code or (unit["successor_of"][0] if len(unit["successor_of"]) == 1 else None)
        if predecessor is None:
            return code
        code, historical_code = predecessor, None


def dspace_item(record: Row) -> int:
    match = DSPACE_ITEM.search(record["pdf_url"])
    if match is None:
        raise ValueError(f"mirror record {record['id']}: no DSpace item in pdf_url {record['pdf_url']}")
    return int(match[1])


def state_works(tables: Mapping[str, Rows]) -> list[tuple[str, str, Rows]]:
    """(work_id, jurisdiction, records) per work, in work_id order; the records
    are sorted with the work's lowest-numbered DSpace item first and records
    without a PDF last."""
    locations = load_locations(tables[jurisdictions_stage.FILE])
    records = [r for r in tables[MIRROR_RECORDS] if r["metadata"] and is_state(r)]
    if unmapped := sorted({r["metadata"]["Location"] for r in records} - locations.keys()):
        raise ValueError(f"mirror Locations missing from curated/{LOCATIONS_CSV}: {unmapped}")
    groups: dict[tuple[str, str, str], Rows] = {}
    for r in records:
        m = r["metadata"]
        groups.setdefault((locations[m["Location"]][0], m["Act Year"], m["Act Number"]), []).append(r)
    works = []
    for (code, year, number), group in groups.items():
        group.sort(key=lambda r: (0, dspace_item(r), pdf_sha256(r["gcs_link"]), r["id"])
                   if pdf_sha256(r.get("gcs_link")) else (1, 0, "", r["id"]))
        kind = doc_type(group[0]["metadata"]["Short Title"])
        work_id = f"{code.removeprefix('IN-')}/{kind}/{int(year)}/{number.lstrip('0') or '0'}".lower()
        works.append((f"in-{work_id}", code, group))
    return sorted(works)


def letter_counts(text: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    for ch in text:
        if not ch.isalpha():
            continue
        if ch.isascii():
            counts["latin"] += 1
        elif "À" <= ch <= "ɏ":
            counts["latin_extended"] += 1
        elif "ऀ" <= ch <= "ॿ":
            counts["devanagari"] += 1
        else:
            counts["other"] += 1
    return counts


def classify_text(record: Row | None) -> Row:
    """text_source, text_status, language and is_art_348_translation of a
    document from its text record (None: the PDF has no text record)."""
    text = record.get("text") if record else None
    if record is None:
        return {"text_source": "none", "text_status": "no_document", "language": None,
                "is_art_348_translation": False}
    if not (text or "").strip():
        source = "none"
    elif OCR_SOFTWARE.search(f"{record.get('producer') or ''} {record.get('creator') or ''}"):
        source = "ocr_layer"
    else:
        source = "born_digital"
    counts = letter_counts(text or "")
    letters = sum(counts.values())
    language = None
    if sum(not ch.isspace() for ch in text or "") < MIN_TEXT_CHARS:
        status = "no_text_layer"
    elif not counts["devanagari"] and counts["latin_extended"] > LEGACY_FONT_SHARE * letters:
        status = "legacy_font"
    else:
        status = "extracted"
        latin, devanagari = counts["latin"] + counts["latin_extended"], counts["devanagari"]
        language = ("en" if latin >= LANGUAGE_SHARE * letters
                    else "hi" if devanagari >= LANGUAGE_SHARE * letters else "mixed")
    return {"text_source": source, "text_status": status, "language": language,
            "is_art_348_translation": bool(text and ART_348.search(text))}


def segmentation(text: str | None, text_status: str) -> Row:
    """segmentation (segmented, unsegmented; None without extracted text)
    and section_count of a document: its rows in indian_state_act_sections."""
    if text_status != "extracted":
        return {"segmentation": None, "section_count": 0}
    count = sum(s.unit == "section" for s in segmenter.segment(text or ""))
    return {"segmentation": "segmented" if count else "unsegmented", "section_count": count}


def provenance(record: Row) -> Row:
    sha = pdf_sha256(record.get("gcs_link"))
    if sha is None:
        return {"source_url": record["source_url"], "pdf_url": None, "mirror_url": None, "source_sha256": None}
    return {"source_url": HANDLE_URL.format(item=dspace_item(record)), "pdf_url": record["pdf_url"],
            "mirror_url": mirror_url(sha), "source_sha256": sha}


def build_documents(tables: Mapping[str, Rows]) -> Rows:
    texts = {t["sha256"]: t for t in tables[MIRROR_TEXTS]}
    rows = []
    for work_id, code, records in state_works(tables):
        documents: dict[tuple[int, str], Rows] = {}
        for r in records:
            if sha := pdf_sha256(r.get("gcs_link")):
                documents.setdefault((dspace_item(r), sha), []).append(r)
        ids = unique_ids(f"{work_id}/doc/{item}" for item, _ in documents)
        for document_id, ((item, sha), same) in zip(ids, documents.items(), strict=True):
            text = texts.get(sha)
            classified = classify_text(text)
            rows.append({
                "document_id": document_id, "work_id": work_id, "jurisdiction": code, "dspace_item": item,
                "title": same[0]["metadata"]["Short Title"], "record_count": len(same),
                "pages": text.get("pages") if text else None,
                "producer": text.get("producer") if text else None,
                "creator": text.get("creator") if text else None,
                "extractor": text.get("extractor") if text else None,
                **classified, **segmentation(text and text.get("text"), classified["text_status"]),
                **provenance(same[0]),
            })
    return rows


def build_works(tables: Mapping[str, Rows]) -> Rows:
    by_code = {j["code"]: j for j in tables[jurisdictions_stage.FILE]}
    locations = load_locations(tables[jurisdictions_stage.FILE])
    statuses: dict[str, list[str]] = {}
    section_counts: dict[str, int] = {}
    for d in tables[DOCUMENTS_FILE]:
        statuses.setdefault(d["work_id"], []).append(d["text_status"])
        # A work's documents are versions of it (re-uploads, consolidations), not parts: its most-segmented one counts.
        section_counts[d["work_id"]] = max(section_counts.get(d["work_id"], 0), d["section_count"])
    rows = []
    for work_id, code, records in state_works(tables):
        m = records[0]["metadata"]
        enacted = parse_date(m.get("Enactment Date"))
        work_statuses = statuses.get(work_id, [])
        rows.append({
            "work_id": work_id, "jurisdiction": code,
            "enacting_jurisdiction": enacting_jurisdiction(code, locations[m["Location"]][1], enacted, by_code),
            "location": m["Location"], "doc_type": doc_type(m["Short Title"]), "act_year": int(m["Act Year"]),
            "act_number": m["Act Number"], "title": m["Short Title"], "long_title": m.get("Long Title"),
            "department": m.get("Department"), "enactment_date": enacted,
            "enforcement_date": parse_date(m.get("Enforcement Date")),
            "document_count": len(work_statuses),
            "text_status": min(work_statuses, key=TEXT_STATUSES.index, default="no_document"),
            "section_count": section_counts.get(work_id, 0),
            **provenance(records[0]),
        })
    return rows


def counts(values: Iterable[str | None]) -> dict[str, int]:
    """Sorted counts; None counts as "none"."""
    return dict(sorted(Counter("none" if v is None else v for v in values).items()))


def works_coverage(rows: Rows) -> Coverage:
    by_jurisdiction: dict[str, Rows] = {}
    for w in rows:
        by_jurisdiction.setdefault(w["jurisdiction"], []).append(w)
    return {"state_acts": {
        "works": len(rows),
        "works_without_documents": sum(w["document_count"] == 0 for w in rows),
        "doc_type": counts(w["doc_type"] for w in rows),
        "text_status": counts(w["text_status"] for w in rows),
        "enacted_by_predecessor": sum(w["enacting_jurisdiction"] not in (None, w["jurisdiction"]) for w in rows),
        "enactment_date_unknown": sum(w["enactment_date"] is None for w in rows),
        "by_jurisdiction": {code: {"works": len(ws), "text_status": counts(w["text_status"] for w in ws)}
                            for code, ws in sorted(by_jurisdiction.items())},
    }}


def documents_coverage(rows: Rows) -> Coverage:
    by_jurisdiction: dict[str, Rows] = {}
    for d in rows:
        by_jurisdiction.setdefault(d["jurisdiction"], []).append(d)
    return {"state_act_documents": {
        "documents": len(rows),
        "records_collapsed": sum(d["record_count"] - 1 for d in rows),
        "text_source": counts(d["text_source"] for d in rows),
        "text_status": counts(d["text_status"] for d in rows),
        "language": counts(d["language"] for d in rows),
        "art_348_translations": sum(d["is_art_348_translation"] for d in rows),
        "by_jurisdiction": {code: {"documents": len(ds), "text_status": counts(d["text_status"] for d in ds)}
                            for code, ds in sorted(by_jurisdiction.items())},
    }}


V040 = (0, 4, 0)
DOCUMENTS_TABLE = DerivedTable(file=DOCUMENTS_FILE, schema=DOCUMENTS_SCHEMA,
                               json_schema="state_act_document.schema.json", build=build_documents,
                               coverage=documents_coverage, since=V040)
# Listed after DOCUMENTS_TABLE: a work's document_count and text_status come from its documents.
WORKS_TABLE = DerivedTable(file=WORKS_FILE, schema=WORKS_SCHEMA, json_schema="state_act.schema.json",
                           build=build_works, coverage=works_coverage, since=V040)
