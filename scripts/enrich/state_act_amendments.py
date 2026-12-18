"""
state_act_amendments stage (v0.9.0): the time layer of State Acts, one row per
(amending State Act, Act it amends or repeals), from the State Acts table.

- An amending Act: its title names an amendment, repeal or validation
  ("The Haryana Municipal (Amendment) Act, 2025", "... (Repeal) Act", "...
  Repealing Act", "... (Validation) Act", "... (Andhra Pradesh Amendment)
  Act" for a State amendment of a Central Act).
- The Acts it changes: each "amend/repeal ... the X Act, YYYY" its long title
  cites (one row each); with none, the Act its title names ("X (Amendment)
  Act" -> X Act), without a year.
- Resolution, by name (case, punctuation, "the" and the year ignored) in the
  amending Act's own jurisdiction: a cited year must match; without one, the
  only work of that name enacted no later than the amending Act. Failing that,
  the Central Acts (indian_central_acts) of that name and year, or the only
  one of that name. Unresolved: amended_work_id and amended_act_id null, the
  citation kept.
- operation: the long title's verb (amend -> amendment, repeal -> repeal),
  else the title's word (Repeal/Repealing -> repeal, Validation ->
  validation, else amendment).
- id: {amending work_id}:am:{n}, n from 1 in citation order.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping

import pyarrow as pa
from table_files import ACTS

from enrich import V090, Coverage, DerivedTable, Row, Rows, counts
from enrich import state_acts as state_acts_stage

FILE = "state_act_amendments.parquet"
STRING, INT32 = pa.string(), pa.int32()
SCHEMA = pa.schema([
    ("id", STRING), ("jurisdiction", STRING), ("amending_work_id", STRING), ("amending_title", STRING),
    ("amending_year", INT32), ("amending_enactment_date", STRING), ("operation", STRING),
    ("amended_citation", STRING), ("amended_year", INT32), ("amended_work_id", STRING), ("amended_act_id", STRING),
    ("resolved_by", STRING),
])

AMENDING = re.compile(r"\((?:[\w ,\-]*\s)?(Amendment|Amending|Repeal|Validation)\)|\bRepealing\b|\bAmendment\s+Act\b",
                      re.IGNORECASE)
CITED = re.compile(r"\b(amend|repeal)\w*\s+(?:further\s+)?(?:certain\s+provisions\s+of\s+)?(?:the\s+)?"
                   r"([^,;.]*?\b(?:act|code|adhiniyam|regulation))\s*,?\s*(\d{4})", re.IGNORECASE)
BASE = re.compile(r"^(?:the\s+)?(.+?)\s*\((?:[\w ,\-]*\s)?(?:amendment|amending|repeal|validation)\)", re.IGNORECASE)
TRAILING_YEAR = re.compile(r",?\s*\d{4}.*$")


# Spellings that changed with renamings or transliteration; a citation may use either.
VARIANTS = [(re.compile(r"\bwakf\b"), "waqf"), (re.compile(r"\borissa\b"), "odisha"),
            (re.compile(r"\bgauhati\b"), "guwahati"), (re.compile(r"\bpondicherry\b"), "puducherry"),
            (re.compile(r"\buttaranchal\b"), "uttarakhand"), (re.compile(r"\bco ?- ?operative\b"), "cooperative")]


def name_key(name: str) -> str:
    text = name.lower().replace("&", " and ")
    for pattern, spelling in VARIANTS:
        text = pattern.sub(spelling, text)
    text = re.sub(r"\bthe\b", " ", text)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    key = " ".join(re.sub(r"\b\d{4}\b", " ", text).split())
    # "Code of Criminal Procedure (Amendment) Act" cites the "Code of Criminal Procedure"
    return re.sub(r"\b(code|regulation|adhiniyam) act$", r"\1", key)


def title_key(title: str | None) -> str:
    return name_key(TRAILING_YEAR.sub("", title or ""))


def title_operation(title: str) -> str:
    lowered = title.lower()
    if "repeal" in lowered:
        return "repeal"
    return "validation" if "(validation)" in lowered else "amendment"


def citations(work: Row) -> list[tuple[str, str, int | None, str]]:
    """(operation, cited name, year or None, how found) of each Act the work changes."""
    cited = [("repeal" if m[1].lower().startswith("repeal") else "amendment", " ".join(m[2].split()), int(m[3]),
              "long_title") for m in CITED.finditer(work["long_title"] or "")]
    if cited:
        return cited
    base = BASE.match(work["title"] or "")
    return [(title_operation(work["title"]), f"{' '.join(base[1].split())} Act", None, "title")] if base else []


def build(tables: Mapping[str, Rows]) -> Rows:
    works = tables[state_acts_stage.FILE]
    state: defaultdict[tuple[str, str], Rows] = defaultdict(list)
    for w in works:
        if not AMENDING.search(w["title"] or ""):
            state[(w["jurisdiction"], title_key(w["title"]))].append(w)
    central: defaultdict[str, Rows] = defaultdict(list)
    for a in tables[ACTS]:
        central[title_key(a["title"])].append(a)

    def resolve(work: Row, name: str, year: int | None) -> tuple[str | None, str | None]:
        key = name_key(name)
        found = [w for w in state.get((work["jurisdiction"], key), [])
                 if (w["act_year"] == year if year else w["act_year"] <= work["act_year"])]
        if len(found) == 1:
            return found[0]["work_id"], None
        if not found:
            acts = central.get(key, [])
            dated = [a for a in acts if year and a["act_id"].startswith(f"A{year}-")]
            if len(dated) == 1 or (not year and len(acts) == 1):
                return None, (dated or acts)[0]["act_id"]
        return None, None

    rows: Rows = []
    for work in sorted(works, key=lambda w: w["work_id"]):
        if not AMENDING.search(work["title"] or ""):
            continue
        for n, (operation, name, year, how) in enumerate(citations(work), start=1):
            work_id, act_id = resolve(work, name, year)
            rows.append({
                "id": f"{work['work_id']}:am:{n}", "jurisdiction": work["jurisdiction"],
                "amending_work_id": work["work_id"], "amending_title": work["title"],
                "amending_year": work["act_year"], "amending_enactment_date": work["enactment_date"],
                "operation": operation, "amended_citation": f"{name}, {year}" if year else name,
                "amended_year": year, "amended_work_id": work_id, "amended_act_id": act_id,
                "resolved_by": how if (work_id or act_id) else None,
            })
    return rows


def coverage(rows: Rows) -> Coverage:
    return {"state_act_amendments": {
        "rows": len(rows),
        "amending_works": len({r["amending_work_id"] for r in rows}),
        "operation": counts(r["operation"] for r in rows),
        "resolved_to_state_work": sum(r["amended_work_id"] is not None for r in rows),
        "resolved_to_central_act": sum(r["amended_act_id"] is not None for r in rows),
        "unresolved": sum(r["amended_work_id"] is None and r["amended_act_id"] is None for r in rows),
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="state_act_amendment.schema.json", build=build,
                     coverage=coverage, since=V090)
