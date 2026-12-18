"""
central_supplement stage (v0.5.0): the Central Acts the India Code mirror
lists but the v0.1.1 corpus (indian_central_acts) lacks, as
indian_central_acts_supplement.parquet, one row per work; the documents
(enrich/central_supplement_documents.py) and section rows
(enrich/central_supplement_sections.py) are built from the mirror exactly as
the State Act ones are, so their text is machine-extracted too.

- A Central record is a mirror record with metadata whose Type is not STATE.
  Records group into works by (doc_type, Act Year, Act Number), as State ones
  do; work_id is in-central/{doc_type}/{year}/{number}.
- A work is in the supplement only when no corpus Act has its act_id
  A{year}-{number}, nor an act_number of {number} of {year} (central_index:
  the LLP Act, 2008 is A2008-6 but Act 6 of 2009). The supplement and the
  corpus therefore never hold the same Act.
- act_id is the legacy A{year}-{number} form, for joins with Central data
  keyed by it; ministry and department are the mirror's.
- v0.7.0: Central works from outside the mirror (tables[GAZETTE_RECORDS]: the
  Gazette of India copies PRS hosts, and the Constitution) join the supplement
  the same way, as one-document works (doc/1) with source prs or constitution
  (india_code_mirror otherwise). An Act's number, assent date and short title
  are read from its gazette text ("No. 12 of 2025", "received the assent of the
  President on the 4th April, 2025", "This Act may be called the ...", else
  PRS's listing title when that is missing or garbled); where
  the text is too garbled, curated/gazette_act_numbers.csv gives the number,
  and a gazette Act with neither fails the build. A gazette Act is left out
  when the corpus or the mirror already has it (same doc_type, year and number).
  The Constitution is in-central/constitution/1950/1, with no act_id.
- v0.9.0: the Extraordinary Gazettes themselves (source egazette, from
  archive.org's mirror of egazette.gov.in) join the same way, after the PRS
  copies: an Act PRS also has keeps its PRS copy. An eGazette item is an Act
  only when its text prints "The following Act of Parliament received the
  assent of the President ..." and its number parses; other Legislative
  Department notices are left out without failing the build.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Mapping
from pathlib import Path

import pyarrow as pa
from crawlers.mirror import is_state

from table_files import ACTS

from enrich import CURATED_DIR, GAZETTE_RECORDS, MIRROR_RECORDS, MIRROR_TEXTS, V050, Coverage, DerivedTable, Row, Rows, counts
from enrich.acts import act_id_for
from enrich.dates import MONTHS, iso_date
from enrich.state_acts import GAZETTE_SOURCE as STATE_GAZETTE_SOURCE
from enrich.state_acts import INT32, PROVENANCE, STRING, doc_type, grouped_works, work_rows

FILE = "indian_central_acts_supplement.parquet"
# The documents table (enrich/central_supplement_documents.py), built before this one.
DOCUMENTS_FILE = "indian_central_act_supplement_documents.parquet"
CENTRAL = "IN-CENTRAL"
ACT_NUMBER = re.compile(r"(\d+)\s+OF\s+(\d{4})", re.IGNORECASE)
MIRROR_SOURCE = "india_code_mirror"
EGAZETTE_SOURCE = "egazette"
# An Extraordinary Gazette publishing an Act of Parliament prints the publication formula; the Legislative
# Department's other notices (commencement, Hindi translations of Bills) do not.
# OCR can interleave the Hindi page's words ("Act of Parliament (Saka) received") or lose the formula;
# the enacting clause is then the evidence.
PUBLISHED_ACT = re.compile(r"Act\s+of\s+Parliament.{0,60}?received\s+the\s+assent|BE\s+it\s+enacted\s+by\s+Parliament",
                           re.IGNORECASE)
GAZETTE_NUMBERS_CSV = "gazette_act_numbers.csv"
# The Act's number in the gazette header (before "BE it enacted"): "(NO. 12 OF 2023)",
# or "No. 12 of 2025", which the "AS PASSED BY THE HOUSES" overlay of a Bill
# copy can garble into "No. 12Hof 2025"; older headers print "[Act No. 17 of
# 2010]" or "ACT NO. 33 OF 2002", and OCR reads "of" as "or" and "No." as
# "NO .". Never "Bill No. 9-F of 2025" (an -F suffix) or the gazette's issue
# number "No. 12]".
GAZETTE_NUMBERS = [
    re.compile(r"\(\s*NO\s?\.\s*(\d+)\s+O[FR]\s+(\d{4})\s*\)", re.IGNORECASE),
    re.compile(r"(?<!Bill )\bNo\s?\.\s*(\d+)\s*H?\s*o[fr]\s*(\d{4})", re.IGNORECASE),
]
# PRS's list of Acts also holds Ordinances (and Ordinances titled as Bills) and
# Constitution amendment Acts. An Ordinance is temporary law, numbered apart
# from Acts, and one that lasted was re-enacted as an Act; a Constitution
# amendment Act has no Act number and its text is in the Constitution. Neither
# is a supplement work.
ORDINANCE = re.compile(r"Promulgated\s+by\s+the\s+President\s+in\s+the\s+\S+\s+Year", re.IGNORECASE)
ORDINANCE_TITLE = re.compile(r"\bOrdin", re.IGNORECASE)
CONSTITUTION_AMENDMENT = re.compile(
    r"\bConstitution\s*\((?:\d+(?:st|nd|rd|th)?|[A-Za-z-]+(?:\s+(?:and\s+)?[A-Za-z-]+)*)\s+Amendment\)\s*Act",
    re.IGNORECASE)
HEADER_END = re.compile(r"BE\s+it\s+enacted", re.IGNORECASE)
MONTH = r"(January|February|March|April|May|June|July|August|September|October|November|December)"
# The assent date; the Bill number may be overprinted between "on the" and the date.
ASSENT = [re.compile(rf"assent\s+of.{{0,80}}?(\d{{1,2}})(?:st|nd|rd|th)\s+{MONTH},?\s+(\d{{4}})", re.IGNORECASE),
          re.compile(rf"\[\s*(\d{{1,2}})(?:st|nd|rd|th)?\s+{MONTH},?\s+(\d{{4}})\.?\s*\]", re.IGNORECASE)]
SHORT_TITLE = re.compile(r"This\s+Act\s+may\s+be\s+called\s+the\s+(.{5,200}?,\s*\d{4})", re.IGNORECASE | re.DOTALL)
# The Constitution: adopted 26 November 1949, in force 26 January 1950.
CONSTITUTION = {"Act Year": "1950", "Act Number": "1", "Enactment Date": "1949-11-26",
                "Enforcement Date": "1950-01-26"}

SCHEMA = pa.schema([
    ("work_id", STRING), ("act_id", STRING), ("jurisdiction", STRING), ("source", STRING), ("doc_type", STRING),
    ("act_year", INT32), ("act_number", STRING), ("title", STRING), ("long_title", STRING),
    ("ministry", STRING), ("department", STRING), ("enactment_date", STRING), ("enforcement_date", STRING),
    ("document_count", INT32), ("text_status", STRING), ("section_count", INT32), *PROVENANCE,
])


def central_index(acts: Rows) -> dict[str, str]:
    """A{year}-{number} -> act_id of the corpus Act: each Act under its own
    act_id, then under the year of its act_number where that differs (and
    names no other Act)."""
    index = {a["act_id"]: a["act_id"] for a in acts}
    for a in acts:
        if match := ACT_NUMBER.search(a.get("act_number") or ""):
            index.setdefault(act_id_for(match[2], match[1]), a["act_id"])
    return index


def read_gazette_numbers(curated_dir: Path = CURATED_DIR) -> dict[str, tuple[str, str] | None]:
    """sha256 -> (act_year, act_number) from curated/gazette_act_numbers.csv
    (# lines are comments); None for a PDF the file excludes (empty act_number)."""
    path = curated_dir / GAZETTE_NUMBERS_CSV
    if not path.exists():
        return {}
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return {r["sha256"]: (r["act_year"], r["act_number"]) if r["act_number"] else None
            for r in csv.DictReader(lines)}


def gazette_kind(line: Row, text: str) -> str:
    """act, ordinance or constitution_amendment: what a PRS-listed PDF is."""
    if line.get("doc_type") == "constitution":
        return "act"
    if ORDINANCE_TITLE.search(line["title"]) or ORDINANCE.search(" ".join(text[:20000].split())):
        return "ordinance"
    if CONSTITUTION_AMENDMENT.search(line["title"]):
        return "constitution_amendment"
    return "act"


def gazette_metadata(line: Row, text: str, curated: Mapping[str, tuple[str, str] | None]) -> Row | None:
    """The mirror-style metadata of a gazette Act (or the Constitution) from its
    text; None for a PDF the curated file excludes."""
    if line.get("doc_type") == "constitution":
        return {"Short Title": line["title"], "Doc Type": "constitution", "Source": line["source"], **CONSTITUTION}
    flat = " ".join(text.split())
    header = flat[:end.start()] if (end := HEADER_END.search(flat)) else flat[:4000]
    found = next((m for pattern in GAZETTE_NUMBERS if (m := pattern.search(header))), None)
    if line["sha256"] in curated:
        if (numbered := curated[line["sha256"]]) is None:
            return None
        year, number = numbered
    elif found:
        number, year = found[1], found[2]
    elif line["source"] == EGAZETTE_SOURCE:
        return None  # an eGazette item is only an Act when its own text says so
    else:
        raise ValueError(f"gazette Act {line['title']} ({line['sha256']}): no Act number in its text; "
                         f"add it to curated/{GAZETTE_NUMBERS_CSV}")
    assent = next((m for pattern in ASSENT if (m := pattern.search(header))), None)
    enacted = iso_date(assent[3], MONTHS[assent[2].lower()], assent[1]) if assent else None
    if enacted and enacted[:4] != year:  # an Act is numbered in the year of its assent: a misread date
        enacted = None
    title = SHORT_TITLE.search(flat)
    # A poor OCR layer can garble the title ("Wild Life (Protection, Amendment"): then PRS's listing title.
    # A margin note can interleave too ("Act, Short title. 2013").
    garbled = not title or title[1].count("(") != title[1].count(")") or re.search(r"short\s+title", title[1], re.I)
    short = line["title"] if garbled else f"The {title[1]}"
    return {"Short Title": short, "Act Year": year,
            "Act Number": str(int(number)), "Enactment Date": enacted, "Doc Type": "act",
            "Source": line["source"]}


def gazette_record(line: Row, metadata: Row) -> Row:
    """A gazette line as a mirror-shaped record (see enrich/state_acts.py)."""
    return {"id": f"{line['source']}:{line['sha256'][:16]}", "source": line["source"], "metadata": metadata,
            "gcs_link": f"pdfs/{line['sha256']}.pdf", "pdf_url": line["pdf_url"],
            "source_url": line["listing_url"], "other_links": []}


def central_works(tables: Mapping[str, Rows]) -> list[tuple[str, str, Rows]]:
    """(work_id, IN-CENTRAL, records) per Central work missing from the corpus:
    the mirror's, then the gazette ones neither the corpus nor the mirror has."""
    index = central_index(tables[ACTS])
    groups: dict[tuple[str, str, str, str], Rows] = {}
    for r in tables[MIRROR_RECORDS]:
        if not r["metadata"] or is_state(r):
            continue
        m = r["metadata"]
        if act_id_for(m["Act Year"], m["Act Number"]) in index:
            continue
        groups.setdefault((CENTRAL, doc_type(m["Short Title"]), m["Act Year"], m["Act Number"]), []).append(r)
    def same_work(key: tuple[str, str, str, str]) -> tuple[str, int, str]:
        """A work key as its work_id sees it: the mirror zero-pads some numbers ("07")."""
        return key[1], int(key[2]), key[3].lstrip("0") or "0"
    mirror = {same_work(key) for key in groups}
    texts = {t["sha256"]: t.get("text") or "" for t in tables[MIRROR_TEXTS]}
    curated = read_gazette_numbers()
    gazette: dict[tuple[str, str, str, str], Rows] = {}
    # PRS copies first, then the eGazette ones, each in SHA-256 order: an Act both have keeps its PRS copy.
    central = [r for r in tables.get(GAZETTE_RECORDS, []) if r["source"] != STATE_GAZETTE_SOURCE]
    for line in sorted(central, key=lambda r: r["source"] == EGAZETTE_SOURCE):
        text = texts.get(line["sha256"], "")
        if line["source"] == EGAZETTE_SOURCE and not PUBLISHED_ACT.search(" ".join(text[:20000].split())):
            continue
        if gazette_kind(line, text) != "act" or (m := gazette_metadata(line, text, curated)) is None:
            continue
        key = (CENTRAL, m["Doc Type"], m["Act Year"], m["Act Number"])
        if same_work(key) in mirror or (m["Doc Type"] == "act" and act_id_for(m["Act Year"], m["Act Number"]) in index):
            continue
        if any(same_work(k) == same_work(key) for k in gazette):
            continue  # PRS lists some Acts twice (two PDFs): the first by SHA-256 stands for it
        gazette[key] = [gazette_record(line, m)]
    return grouped_works({**groups, **gazette})


def build(tables: Mapping[str, Rows]) -> Rows:
    def fields(code: str, m: Row, enacted: str | None) -> Row:
        return {"act_id": None if m.get("Doc Type") == "constitution" else act_id_for(m["Act Year"], m["Act Number"]),
                "jurisdiction": code, "source": m.get("Source", MIRROR_SOURCE), "ministry": m.get("Ministry")}
    return work_rows(central_works(tables), tables[DOCUMENTS_FILE], fields)


def coverage(rows: Rows) -> Coverage:
    return {"central_supplement": {
        "works": len(rows),
        "works_without_documents": sum(w["document_count"] == 0 for w in rows),
        "source": counts(w["source"] for w in rows),
        "text_status": counts(w["text_status"] for w in rows),
        "by_decade": counts(f"{w['act_year'] // 10 * 10}s" for w in rows),
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="central_supplement_act.schema.json", build=build,
                     coverage=coverage, since=V050)
