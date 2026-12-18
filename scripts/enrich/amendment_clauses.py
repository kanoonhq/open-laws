"""
amendment_clauses stage (v0.9.0): the operative clauses of every amending Act
in the dataset, State and Central, one row per clause, with the Act and
section each one changes and the date it took effect.

- Amending Acts: State works (indian_state_acts), Central supplement works
  and Central corpus Acts whose title names an amendment, repeal or
  validation (state_act_amendments.AMENDING).
- Clauses: each section of the Act, in order, except its section 1 (short
  title and commencement) and the text before section 1; parsed by
  enrich.clauses.parse_clause (target section or Schedule, operation, whole
  sections replaced, inserted or omitted and their new text).
- Target Act: the Act the clause cites ("In the X Act, YYYY"), else the
  "principal Act": the Act the previous clause cited, else the one Act the
  amending Act's long title (or title) cites. Resolution by name and year,
  as in state_act_amendments: for a State Act, a work of its own
  jurisdiction, else a Central Act; for a Central Act, a Central Act (corpus
  or supplement). Unresolved: target_work_id null, the citation kept when
  there is one.
- Dates: commencement_basis and commencement_date from the Act's own
  commencement clause (enrich.clauses.commencement, read from its first
  sections). effective_date: the stated date (effective_basis
  commencement_clause), else, at once or with no clause (General Clauses
  Acts), the Act's enactment date (assent). An Act left to a notification
  (or whose clause cannot be read) takes the earliest commencement
  notification bringing the clause's section of the amending Act, or the
  whole Act, into force everywhere (notification;
  commencement_notification_id); else effective_date is null.
- An amending Act none of whose clauses lands on a section of a known Act
  (its text not split into sections, or unreadable) gets one row per Act
  its title or long title cites and that resolves: target_unit act, no
  section, no clause text.
- id: {amending work_id}:cl:{n}, n from 1 in clause order.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping

import pyarrow as pa
from table_files import ACTS, SECTIONS

from enrich import V090, Coverage, DerivedTable, Rows, counts
from enrich import central_supplement as central_supplement_stage
from enrich import commencements
from enrich import central_supplement_sections as central_supplement_sections_stage
from enrich import state_act_amendments as amendments
from enrich import state_act_sections as state_act_sections_stage
from enrich import state_acts as state_acts_stage
from enrich.clauses import commencement, parse_clause

FILE = "amendment_clauses.parquet"
CENTRAL = "IN-CENTRAL"
STRING, INT32, BOOL = pa.string(), pa.int32(), pa.bool_()
SCHEMA = pa.schema([
    ("id", STRING), ("amending_work_id", STRING), ("amending_jurisdiction", STRING), ("amending_title", STRING),
    ("amending_enactment_date", STRING), ("commencement_basis", STRING), ("commencement_date", STRING),
    ("effective_date", STRING), ("effective_basis", STRING), ("commencement_notification_id", STRING),
    ("clause_number", INT32), ("clause_section", STRING),
    ("target_citation", STRING), ("target_work_id", STRING), ("target_jurisdiction", STRING),
    ("target_section", STRING), ("target_unit", STRING), ("operation", STRING), ("whole_section", BOOL),
    ("new_section", STRING), ("new_text", STRING), ("clause_text", STRING),
])
HEAD_SECTIONS = 3
TITLE_YEAR = re.compile(r"(\d{4})\W*$")  # the commencement clause is read from the Act's first sections


def central_works(tables: Mapping[str, Rows]) -> list[dict]:
    """Central Acts as (work_id, title, long_title, year, date) records, corpus first."""
    works = [{"work_id": a["work_id"], "jurisdiction": CENTRAL, "title": a["title"], "long_title": None,
              "act_year": int(a["act_id"][1:5]), "enactment_date": a["assent_date"] or None, "act_id": a["act_id"]}
             for a in tables.get(ACTS, []) if a.get("work_id")]
    works += [{"work_id": a["work_id"], "jurisdiction": CENTRAL, "title": a["title"], "long_title": a["long_title"],
               "act_year": a["act_year"], "enactment_date": a["enactment_date"], "act_id": None}
              for a in tables.get(central_supplement_stage.FILE, [])]
    return works


def sections_by_work(tables: Mapping[str, Rows], corpus_work: dict[str, str]) -> dict[str, Rows]:
    by: defaultdict[str, Rows] = defaultdict(list)
    for r in tables.get(state_act_sections_stage.FILE, []):
        by[r["work_id"]].append(r)
    for r in tables.get(central_supplement_sections_stage.FILE, []):
        by[r["work_id"]].append(r)
    for n, r in enumerate(tables.get(SECTIONS, [])):
        if (work_id := corpus_work.get(r["act_id"])):
            by[work_id].append({**r, "ordinal": n})
    for rows in by.values():
        rows.sort(key=lambda r: r["ordinal"])
    return by


class Resolver:
    """Act names to work_ids, per jurisdiction, by amendments.name_key."""

    def __init__(self, state: Rows, central: list[dict]):
        self.by_name: defaultdict[tuple[str, str], list[dict]] = defaultdict(list)
        for w in [*state, *central]:
            if not amendments.AMENDING.search(w["title"] or ""):
                self.by_name[(w["jurisdiction"], amendments.title_key(w["title"]))].append(w)

    def resolve(self, jurisdiction: str, name: str, year: int | None, before: int) -> dict | None:
        """The work of that name and year (its number's year or its title's: the Protection of Human
        Rights Act, 1993 is Act 10 of 1994); without a year, the latest of that name enacted by `before`
        (the one in force when the amending Act was made). None when not found or ambiguous."""
        key = amendments.name_key(name)
        for scope in dict.fromkeys([jurisdiction, CENTRAL]):
            named = self.by_name.get((scope, key), [])
            if year:
                found = [w for w in named if w["act_year"] == year] or [w for w in named if title_year(w) == year]
                if len(found) == 1:
                    return found[0]
                if found:
                    return None
            elif (earlier := [w for w in named if w["act_year"] <= before]):
                latest = max(w["act_year"] for w in earlier)
                found = [w for w in earlier if w["act_year"] == latest]
                return found[0] if len(found) == 1 else None
        return None


def title_year(work: dict) -> int | None:
    return int(m[1]) if (m := TITLE_YEAR.search(work["title"] or "")) else None


def effective(basis: str, date: str | None, enacted: str | None) -> str | None:
    if basis == "date":
        return date
    return enacted if basis in ("at_once", "no_clause") else None


def build(tables: Mapping[str, Rows]) -> Rows:
    state = tables.get(state_acts_stage.FILE, [])
    central = central_works(tables)
    resolver = Resolver(state, central)
    notified: defaultdict[str, Rows] = defaultdict(list)
    for r in sorted(tables.get(commencements.FILE, []), key=lambda r: (r["commencement_date"], r["id"])):
        if r["work_id"]:
            notified[r["work_id"]].append(r)
    sections = sections_by_work(tables, {a["act_id"]: a["work_id"] for a in tables.get(ACTS, []) if a.get("work_id")})
    rows: Rows = []
    for work in sorted([*state, *central], key=lambda w: w["work_id"]):
        if not amendments.AMENDING.search(work["title"] or ""):
            continue
        own = sections.get(work["work_id"], [])
        head = " ".join(r["full_text"] or "" for r in own[:HEAD_SECTIONS])
        basis, stated = commencement(head)
        date = effective(basis, stated, work["enactment_date"])
        how = None if date is None else ("commencement_clause" if basis == "date" else "assent")
        notices = notified.get(work["work_id"], [])

        def when(section: str | None) -> tuple[str | None, str | None, str | None]:
            """(effective date, basis, notification id) of the clause in `section` of the amending Act."""
            if date is not None or not notices:
                return date, how, None
            hit = next((r for r in notices if commencements.covers(r, section)), None)
            return (hit["commencement_date"], "notification", hit["id"]) if hit else (None, None, None)
        cited = amendments.citations(work)
        principal = None
        if len({(c[1], c[2]) for c in cited}) == 1:
            principal = (cited[0][1], cited[0][2])
        n = 0
        targets = []
        for r in own:
            if r["section_number"] in (None, "1") or not (r["full_text"] or "").strip():
                continue
            clause = parse_clause(r["full_text"])
            if clause.target_unit == "other" and not clause.cited_name:
                continue
            if clause.cited_name:
                principal = (clause.cited_name, clause.cited_year)
            target = (resolver.resolve(work["jurisdiction"], principal[0], principal[1], work["act_year"])
                      if principal else None)
            n += 1
            targets.append(target)
            rows.append({
                "id": f"{work['work_id']}:cl:{n}", "amending_work_id": work["work_id"],
                "amending_jurisdiction": work["jurisdiction"], "amending_title": work["title"],
                "amending_enactment_date": work["enactment_date"], "commencement_basis": basis,
                "commencement_date": stated, **dict(zip(("effective_date", "effective_basis",
                                                         "commencement_notification_id"), when(r["section_number"]))),
                "clause_number": n, "clause_section": r["section_number"],
                "target_citation": (f"{principal[0]}, {principal[1]}" if principal and principal[1] else
                                    principal[0] if principal else None),
                "target_work_id": target["work_id"] if target else None,
                "target_jurisdiction": target["jurisdiction"] if target else None,
                "target_section": clause.target_section, "target_unit": clause.target_unit,
                "operation": clause.operation, "whole_section": clause.whole, "new_section": clause.new_section,
                "new_text": clause.new_text, "clause_text": r["full_text"],
            })
        if any(targets):
            continue
        # No clause placed on a section of a known Act: one act-level row per Act the title cites.
        for name, year in dict.fromkeys((c[1], c[2]) for c in cited):
            if not (target := resolver.resolve(work["jurisdiction"], name, year, work["act_year"])):
                continue
            n += 1
            rows.append({
                "id": f"{work['work_id']}:cl:{n}", "amending_work_id": work["work_id"],
                "amending_jurisdiction": work["jurisdiction"], "amending_title": work["title"],
                "amending_enactment_date": work["enactment_date"], "commencement_basis": basis,
                "commencement_date": stated, **dict(zip(("effective_date", "effective_basis",
                                                         "commencement_notification_id"), when(None))),
                "clause_number": n, "clause_section": None,
                "target_citation": f"{name}, {year}" if year else name, "target_work_id": target["work_id"],
                "target_jurisdiction": target["jurisdiction"], "target_section": None, "target_unit": "act",
                "operation": amendments.title_operation(work["title"]), "whole_section": False,
                "new_section": None, "new_text": None, "clause_text": None,
            })
    return rows


def coverage(rows: Rows) -> Coverage:
    return {"amendment_clauses": {
        "clauses": len(rows),
        "amending_works": len({r["amending_work_id"] for r in rows}),
        "by_amending_jurisdiction": counts("central" if r["amending_jurisdiction"] == CENTRAL else "state"
                                           for r in rows),
        "resolved_target": sum(r["target_work_id"] is not None for r in rows),
        "target_unit": counts(r["target_unit"] for r in rows),
        "operation": counts(r["operation"] for r in rows),
        "whole_section": sum(r["whole_section"] for r in rows),
        "commencement_basis": counts(r["commencement_basis"] for r in rows),
        "effective_date_known": sum(r["effective_date"] is not None for r in rows),
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="amendment_clause.schema.json", build=build,
                     coverage=coverage, since=V090)


def by_target(rows: Rows) -> dict[str, Rows]:
    """Resolved clauses grouped by target work, in effective order (undated last, then id)."""
    grouped: defaultdict[str, Rows] = defaultdict(list)
    for r in rows:
        if r["target_work_id"]:
            grouped[r["target_work_id"]].append(r)
    for clauses in grouped.values():
        clauses.sort(key=lambda r: (r["effective_date"] or r["amending_enactment_date"] or "9999",
                                    r["amending_work_id"], r["clause_number"]))
    return grouped

