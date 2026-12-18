"""
state_acts stage (spec #20, ticket #22): State and Union territory Acts from
the India Code mirror as indian_state_acts.parquet, one row per work, and the
grouping of mirror records into works that the documents stage
(enrich/state_act_documents.py) and subordinate_legislation share.

- A work is keyed by (Location -> jurisdiction code, doc_type, Act Year, Act
  Number): India Code numbers Acts, Ordinances, Regulations and Rules in
  separate series, so e.g. Ordinance V and Act V of one year are two works.
  doc_type comes from each record's own title; work_id is
  in-{code}/{doc_type}/{year}/{number}. A truncated Act Year ("18" for 2018)
  listed in curated/state_act_years.csv is replaced before grouping.
- v0.9.0: State Acts after the mirror come from the State Gazettes
  (tables[GAZETTE_RECORDS] lines with source state_gazette): each gazette's
  own text gives the Act's number, year, short title and assent date
  (enrich/state_gazette.py); its jurisdiction is the gazette series'
  (curated/state_gazettes.csv). A work the mirror has is not added again.
- A work's fields come from its lowest-numbered DSpace item. A record with no
  PDF yields a work with zero documents, whose text_status is no_document.

Inputs: tables[MIRROR_RECORDS] (the --mirror-dir's metadata), the
jurisdictions table, and curated/state_locations.csv, which maps every mirror
Location to a jurisdiction code (an unmapped Location fails the build).
Records whose metadata.Type is not STATE are not State Acts; listing stubs (no
metadata) have no Type and are skipped.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

import pyarrow as pa
from crawlers.mirror import is_state, mirror_url, pdf_sha256

from enrich import (CURATED_DIR, GAZETTE_RECORDS, MIRROR_RECORDS, MIRROR_TEXTS, V040, Coverage, DerivedTable, Row,
                    Rows, counts, group_by)
from enrich import state_gazette
from enrich import jurisdictions as jurisdictions_stage
from enrich.dates import calendar_date, iso_date

FILE = "indian_state_acts.parquet"
# The documents table (enrich/state_act_documents.py), built before this one.
DOCUMENTS_FILE = "indian_state_act_documents.parquet"
LOCATIONS_CSV = "state_locations.csv"
YEARS_CSV = "state_act_years.csv"
MIRROR_SOURCE = "india_code_mirror"
GAZETTE_SOURCE = "state_gazette"  # tables[GAZETTE_RECORDS] lines of scripts/crawlers/state_gazettes.py
HANDLE_URL = "https://www.indiacode.nic.in/handle/123456789/{item}"
DSPACE_ITEM = re.compile(r"/bitstream/123456789/(\d+)/")
# The last kind word of a title names its doc_type ("... (Regulation) Act" is an Act,
# "... Regulation Rules" are Rules).
KIND_WORD = re.compile(r"\b(act|adhiniyam|ordinance|adhyadesh|regulations?|viniyam|rules?)\b", re.IGNORECASE)
DOC_TYPES = {"ordinance": "ordinance", "adhyadesh": "ordinance", "regulation": "regulation",
             "regulations": "regulation", "viniyam": "regulation", "rule": "rule", "rules": "rule"}
# Best first: a work's text_status is its best document's; no_document when it has none.
TEXT_STATUSES = ("extracted", "legacy_font", "no_text_layer", "extraction_failed", "not_a_pdf", "no_document")

STRING, INT32, BOOL = pa.string(), pa.int32(), pa.bool_()
PROVENANCE = [("source_url", STRING), ("pdf_url", STRING), ("mirror_url", STRING), ("source_sha256", STRING)]
SCHEMA = pa.schema([
    ("work_id", STRING), ("jurisdiction", STRING), ("enacting_jurisdiction", STRING), ("location", STRING),
    ("source", STRING), ("doc_type", STRING), ("act_year", INT32), ("act_number", STRING), ("title", STRING),
    ("long_title", STRING), ("department", STRING), ("enactment_date", STRING), ("enforcement_date", STRING),
    ("document_count", INT32), ("text_status", STRING), ("section_count", INT32), *PROVENANCE,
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


def dspace_item(record: Row) -> int | None:
    """The India Code DSpace item of a mirror record's PDF; None for a record
    from outside the mirror (a gazette record, v0.7.0: it has a source)."""
    if record.get("source"):
        return None
    match = DSPACE_ITEM.search(record["pdf_url"])
    if match is None:
        raise ValueError(f"mirror record {record['id']}: no DSpace item in pdf_url {record['pdf_url']}")
    return int(match[1])


def load_year_fixes(curated_dir: Path = CURATED_DIR) -> dict[str, str]:
    """work_id under the printed (truncated) Act Year -> the Act's year, from curated/state_act_years.csv."""
    _, rows = jurisdictions_stage.read_curated(curated_dir / YEARS_CSV)
    if bad := [r["work_id"] for r in rows if not 1600 <= int(r["act_year"]) <= 2100]:
        raise ValueError(f"{YEARS_CSV}: implausible act_year for {bad}")
    return {r["work_id"]: r["act_year"] for r in rows}


def work_id_of(code: str, kind: str, year: str, number: str) -> str:
    return f"in-{code.removeprefix('IN-')}/{kind}/{int(year)}/{number.lstrip('0') or '0'}".lower()


def with_fixed_year(record: Row, code: str, fixes: Mapping[str, str]) -> Row:
    """The record with its Act Year corrected when curated/state_act_years.csv lists its work."""
    m = record["metadata"]
    fixed = fixes.get(work_id_of(code, doc_type(m["Short Title"]), m["Act Year"], m["Act Number"]))
    return {**record, "metadata": {**m, "Act Year": fixed}} if fixed else record


def state_works(tables: Mapping[str, Rows]) -> list[tuple[str, str, Rows]]:
    """(work_id, jurisdiction, records) per work, in work_id order; the records
    are sorted with the work's lowest-numbered DSpace item first and records
    without a PDF last."""
    locations = load_locations(tables[jurisdictions_stage.FILE])
    records = [r for r in tables[MIRROR_RECORDS] if r["metadata"] and is_state(r)]
    if unmapped := sorted({r["metadata"]["Location"] for r in records} - locations.keys()):
        raise ValueError(f"mirror Locations missing from curated/{LOCATIONS_CSV}: {unmapped}")
    fixes = load_year_fixes()
    groups: dict[tuple[str, str, str, str], Rows] = {}
    for r in records:
        r = with_fixed_year(r, locations[r["metadata"]["Location"]][0], fixes)
        m = r["metadata"]
        key = (locations[m["Location"]][0], doc_type(m["Short Title"]), m["Act Year"], m["Act Number"])
        groups.setdefault(key, []).append(r)
    return grouped_works({**groups, **gazette_groups(tables, groups.keys())})


def same_work(key: tuple[str, str, str, str]) -> tuple[str, str, int, str]:
    """A work key as its work_id sees it: the mirror zero-pads some numbers ("07")."""
    return key[0], key[1], int(key[2]), key[3].lstrip("0") or "0"


def gazette_groups(tables: Mapping[str, Rows], mirror_keys: Iterable[tuple[str, str, str, str]]
                   ) -> dict[tuple[str, str, str, str], Rows]:
    """The State Acts of the State Gazettes (v0.9.0) the mirror lacks, one
    record each: the Act parsed from the gazette PDF's own text
    (enrich/state_gazette.py). A gazette of several Acts gives each its own
    record, with text_span its part of the gazette text; a gazette that
    publishes no enacted Act is left out; an Act gazetted twice keeps its
    earliest gazette (then the lowest SHA-256)."""
    lines = sorted((r for r in tables.get(GAZETTE_RECORDS, []) if r["source"] == GAZETTE_SOURCE),
                   key=lambda r: (r["date"], r["sha256"]))
    if not lines:
        return {}
    names = {j["code"]: j["name"] for j in tables[jurisdictions_stage.FILE]}
    texts = {t["sha256"]: t.get("text") or "" for t in tables[MIRROR_TEXTS]}
    seen = {same_work(k) for k in mirror_keys}
    groups: dict[tuple[str, str, str, str], Rows] = {}
    for line in lines:
        text = texts.get(line["sha256"], "")
        for act in state_gazette.parse_all(text):
            key = (line["jurisdiction"], "act", act["year"], act["number"])
            if same_work(key) in seen:
                continue
            seen.add(same_work(key))
            whole = (act["start"], act["end"]) == (0, len(text))
            metadata = {"Short Title": act["title"] or line["title"], "Act Year": act["year"],
                        "Act Number": act["number"], "Enactment Date": act["enacted"],
                        "Location": names[line["jurisdiction"]], "Type": "STATE", "Source": GAZETTE_SOURCE}
            record_id = f"{GAZETTE_SOURCE}:{line['sha256'][:16]}" + ("" if whole else f":{act['start']}")
            groups[key] = [{"id": record_id, "source": GAZETTE_SOURCE, "metadata": metadata,
                            "gcs_link": f"pdfs/{line['sha256']}.pdf", "pdf_url": line["pdf_url"],
                            "source_url": line["listing_url"], "other_links": [],
                            "text_span": None if whole else [act["start"], act["end"]]}]
    return groups


def grouped_works(groups: Mapping[tuple[str, str, str, str], Rows]) -> list[tuple[str, str, Rows]]:
    """(work_id, jurisdiction, records) per (jurisdiction, doc_type, Act Year,
    Act Number) group, in work_id order, each group's records sorted with its
    lowest-numbered DSpace item first and records without a PDF last."""
    works = []
    for (code, kind, year, number), group in groups.items():
        group.sort(key=lambda r: (0, dspace_item(r) or 0, pdf_sha256(r["gcs_link"]), r["id"])
                   if pdf_sha256(r.get("gcs_link")) else (1, 0, "", r["id"]))
        works.append((work_id_of(code, kind, year, number), code, group))
    return sorted(works)


def provenance(record: Row) -> Row:
    sha = pdf_sha256(record.get("gcs_link"))
    if record.get("source"):  # a gazette record: its own source page and PDF, no mirror copy
        return {"source_url": record["source_url"], "pdf_url": record["pdf_url"], "mirror_url": None,
                "source_sha256": sha}
    if sha is None:
        return {"source_url": record["source_url"], "pdf_url": None, "mirror_url": None, "source_sha256": None}
    return {"source_url": HANDLE_URL.format(item=dspace_item(record)), "pdf_url": record["pdf_url"],
            "mirror_url": mirror_url(sha), "source_sha256": sha}


def work_rows(works: list[tuple[str, str, Rows]], documents: Rows,
              fields: Callable[[str, Row, str | None], Row]) -> Rows:
    """One row per work: fields(jurisdiction, metadata, enactment date) gives
    its own columns; document_count, text_status and section_count come from
    its documents, the rest from its first record."""
    statuses: dict[str, list[str]] = {}
    section_counts: dict[str, int] = {}
    for d in documents:
        statuses.setdefault(d["work_id"], []).append(d["text_status"])
        # A work's documents are versions of it (re-uploads, consolidations), not parts: its most-segmented one counts.
        section_counts[d["work_id"]] = max(section_counts.get(d["work_id"], 0), d["section_count"])
    rows = []
    for work_id, code, records in works:
        m = records[0]["metadata"]
        enacted = parse_date(m.get("Enactment Date"))
        work_statuses = statuses.get(work_id, [])
        rows.append({
            "work_id": work_id, **fields(code, m, enacted),
            "doc_type": work_id.split("/")[1], "act_year": int(m["Act Year"]),
            "act_number": m["Act Number"], "title": m["Short Title"], "long_title": m.get("Long Title"),
            "department": m.get("Department"), "enactment_date": enacted,
            "enforcement_date": parse_date(m.get("Enforcement Date")),
            "document_count": len(work_statuses),
            "text_status": min(work_statuses, key=TEXT_STATUSES.index, default="no_document"),
            "section_count": section_counts.get(work_id, 0),
            **provenance(records[0]),
        })
    return rows


def build(tables: Mapping[str, Rows]) -> Rows:
    by_code = {j["code"]: j for j in tables[jurisdictions_stage.FILE]}
    locations = load_locations(tables[jurisdictions_stage.FILE])

    def fields(code: str, m: Row, enacted: str | None) -> Row:
        historical = locations[m["Location"]][1] if m["Location"] in locations else None  # a gazette Act: none
        return {"jurisdiction": code,
                "enacting_jurisdiction": enacting_jurisdiction(code, historical, enacted, by_code),
                "location": m["Location"], "source": m.get("Source", MIRROR_SOURCE)}
    return work_rows(state_works(tables), tables[DOCUMENTS_FILE], fields)


def coverage(rows: Rows) -> Coverage:
    return {"state_acts": {
        "works": len(rows),
        "works_without_documents": sum(w["document_count"] == 0 for w in rows),
        "source": counts(w["source"] for w in rows),
        "doc_type": counts(w["doc_type"] for w in rows),
        "text_status": counts(w["text_status"] for w in rows),
        "enacted_by_predecessor": sum(w["enacting_jurisdiction"] not in (None, w["jurisdiction"]) for w in rows),
        "enactment_date_unknown": sum(w["enactment_date"] is None for w in rows),
        "by_jurisdiction": {code: {"works": len(ws), "text_status": counts(w["text_status"] for w in ws)}
                            for code, ws in group_by(rows, "jurisdiction").items()},
    }}


# Listed after the documents table: a work's document_count, text_status and section_count come from
# its documents.
TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="state_act.schema.json", build=build,
                     coverage=coverage, since=V040)
