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
"""

from __future__ import annotations

import re
from collections.abc import Mapping

import pyarrow as pa
from crawlers.mirror import is_state

from table_files import ACTS

from enrich import MIRROR_RECORDS, V050, Coverage, DerivedTable, Row, Rows, counts
from enrich.acts import act_id_for
from enrich.state_acts import INT32, PROVENANCE, STRING, doc_type, grouped_works, work_rows

FILE = "indian_central_acts_supplement.parquet"
# The documents table (enrich/central_supplement_documents.py), built before this one.
DOCUMENTS_FILE = "indian_central_act_supplement_documents.parquet"
CENTRAL = "IN-CENTRAL"
ACT_NUMBER = re.compile(r"(\d+)\s+OF\s+(\d{4})", re.IGNORECASE)

SCHEMA = pa.schema([
    ("work_id", STRING), ("act_id", STRING), ("jurisdiction", STRING), ("doc_type", STRING),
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


def central_works(tables: Mapping[str, Rows]) -> list[tuple[str, str, Rows]]:
    """(work_id, IN-CENTRAL, records) per Central work missing from the corpus."""
    index = central_index(tables[ACTS])
    groups: dict[tuple[str, str, str, str], Rows] = {}
    for r in tables[MIRROR_RECORDS]:
        if not r["metadata"] or is_state(r):
            continue
        m = r["metadata"]
        if act_id_for(m["Act Year"], m["Act Number"]) in index:
            continue
        groups.setdefault((CENTRAL, doc_type(m["Short Title"]), m["Act Year"], m["Act Number"]), []).append(r)
    return grouped_works(groups)


def build(tables: Mapping[str, Rows]) -> Rows:
    def fields(code: str, m: Row, enacted: str | None) -> Row:
        return {"act_id": act_id_for(m["Act Year"], m["Act Number"]), "jurisdiction": code,
                "ministry": m.get("Ministry")}
    return work_rows(central_works(tables), tables[DOCUMENTS_FILE], fields)


def coverage(rows: Rows) -> Coverage:
    return {"central_supplement": {
        "works": len(rows),
        "works_without_documents": sum(w["document_count"] == 0 for w in rows),
        "text_status": counts(w["text_status"] for w in rows),
        "by_decade": counts(f"{w['act_year'] // 10 * 10}s" for w in rows),
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="central_supplement_act.schema.json", build=build,
                     coverage=coverage, since=V050)
