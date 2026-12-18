"""
work_section_versions stage (v0.9.0): dated versions of the sections of every
State Act and Central supplement Act that an amending Act in the dataset
changes or repeals (amendment_clauses, state_act_amendments). The Central
corpus Acts have their own, footnote-based, indian_act_section_versions.

Wording is never guessed:

- Base text: the work's sections (indian_state_act_sections,
  indian_central_act_supplement_sections). text_basis as_enacted when no
  section carries an amendment footnote ("Subs. by", "Ins. by", "Omitted by
  ... Act"), else consolidated (a later India Code reprint, amended to an
  unknown date).
- as_enacted works: version 1 of each section is its text, valid from the
  date the work came into force (in_force_from: its commencement clause's
  date; its enactment date when in force at once or without a clause; else
  the earliest commencement notification covering the section; else null,
  with earliest_from the enactment date). Each later amending Act whose clauses name the
  section opens a version: the clause's new text when it substitutes the
  whole section (text_status substituted), status omitted when it omits it,
  else no text (amended_not_reconstructed): read the last version with text
  (last_text_version) together with clauses_since_text, the clauses quoted
  in amendment_clauses. A whole new section an amending Act inserts starts
  its own series (inserted) on that Act's date.
- consolidated works: the amending clauses still open versions (no text);
  the reprint's text is one last version, consolidated, with valid_from null,
  as the reprint's date is not known.
- Dates: valid_from is the amending Act's effective_date (amendment_clauses);
  when that is unknown (commencement by notification, or unread) valid_from
  is null and earliest_from gives the amending Act's enactment date, before
  which the change cannot have taken effect. valid_to is the next version's
  valid_from. A repeal (state_act_amendments) closes every section with a
  repealed version from the repealing Act's enactment date.
- Sections no clause names get their single version too, so the table holds
  every section of the work.
- unplaced_amendments: the work's amending clauses that name no section (a
  Schedule, the long title, or an amending Act whose text could not be split
  into clauses: target_unit act) and that may have taken effect before the
  version's valid_to. The version's text may be affected by them.
- id: {work_id}:{section_key}:v{version_number}; section_key is the section
  number in upper case without punctuation (an inserted section without a
  readable number: after{anchor}-{n}).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping

import pyarrow as pa

from enrich import V090, Coverage, DerivedTable, Row, Rows, counts
from enrich import amendment_clauses as clauses_stage
from enrich import central_supplement as central_supplement_stage
from enrich import central_supplement_sections as central_supplement_sections_stage
from enrich import commencements
from enrich import state_act_amendments as amendments_stage
from enrich import state_act_sections as state_act_sections_stage
from enrich import state_acts as state_acts_stage
from enrich.clauses import commencement

FILE = "work_section_versions.parquet"
STRING, INT32 = pa.string(), pa.int32()
SCHEMA = pa.schema([
    ("id", STRING), ("work_id", STRING), ("jurisdiction", STRING), ("text_basis", STRING),
    ("section_key", STRING), ("section_number", STRING), ("version_number", INT32),
    ("valid_from", STRING), ("valid_to", STRING), ("earliest_from", STRING), ("status", STRING),
    ("text_status", STRING), ("heading", STRING), ("full_text", STRING), ("last_text_version", INT32),
    ("amendment_clause_ids", pa.list_(STRING)), ("clauses_since_text", pa.list_(STRING)),
    ("unplaced_amendments", pa.list_(STRING)),
    ("change_summary", STRING),
])
FOOTNOTE = re.compile(r"\b(?:Subs(?:tituted)?\.?|Ins(?:erted)?\.?|Omitted|Added|Re-?numbered)\s*,?\s+by\s+(?:the\s+)?"
                      r"[A-Z][^.]{3,120}?Act", re.IGNORECASE)


def section_key(number: str | None) -> str:
    return re.sub(r"[^0-9A-Z]", "", re.sub(r"(?i)section", "", number or "").upper())


def works_by_id(tables: Mapping[str, Rows]) -> dict[str, Row]:
    works = {w["work_id"]: w for w in tables.get(state_acts_stage.FILE, [])}
    works.update({w["work_id"]: w for w in tables.get(central_supplement_stage.FILE, [])})
    return works


def sections_of(tables: Mapping[str, Rows], wanted: set[str]) -> dict[str, Rows]:
    by: defaultdict[str, Rows] = defaultdict(list)
    for name in (state_act_sections_stage.FILE, central_supplement_sections_stage.FILE):
        for r in tables.get(name, []):
            if r["work_id"] in wanted and r["section_number"]:
                by[r["work_id"]].append(r)
    for rows in by.values():
        rows.sort(key=lambda r: r["ordinal"])
    return by


def repeals(tables: Mapping[str, Rows], works: dict[str, Row]) -> dict[str, tuple[str | None, str]]:
    """work_id -> (repeal date, repealing title), the earliest repeal."""
    found: dict[str, tuple[str | None, str]] = {}
    for r in sorted(tables.get(amendments_stage.FILE, []), key=lambda r: r["amending_enactment_date"] or "9999"):
        if r["operation"] == "repeal" and r["amended_work_id"] in works and r["amended_work_id"] not in found:
            found[r["amended_work_id"]] = (r["amending_enactment_date"], r["amending_title"])
    return found


def summary(clause: Row) -> str:
    return f"{clause['operation']} by {clause['amending_title']}, s. {clause['clause_section']}"


def unplaced_for(unplaced: Rows, valid_to: str | None) -> list[str]:
    """Clauses of the work not placed on a section that may have taken effect before valid_to."""
    return [c["id"] for c in unplaced
            if valid_to is None or (c["effective_date"] or c["amending_enactment_date"] or "") < valid_to]


def series(base: Row | None, events: Rows, *, work: Row, key: str, basis: str, repeal,
           unplaced: Rows = (), start: str | None = None) -> Rows:
    """The versions of one section: its base text (in force from `start`), then one version per amending Act."""
    versions: Rows = []
    if base is not None:
        versions.append({"section_number": base["section_number"], "valid_from": start,
                         "earliest_from": work["enactment_date"], "status": "in_force",
                         "text_status": "as_enacted" if basis == "as_enacted" else "not_available",
                         "heading": base["heading"], "full_text": base["full_text"] if basis == "as_enacted" else None,
                         "amendment_clause_ids": [], "change_summary": None})
    by_act: dict[str, Rows] = {}
    for c in events:
        by_act.setdefault(c["amending_work_id"], []).append(c)
    for act_clauses in by_act.values():
        first = act_clauses[0]
        whole = [c for c in act_clauses if c["whole_section"]]
        last = whole[-1] if whole else None
        if last and last["operation"] == "omission":
            status, text_status, text = "omitted", "omitted", None
        elif last and last["new_text"] and len(act_clauses) == 1:
            status = "in_force"
            text_status = "inserted" if last["operation"] == "insertion" else "substituted"
            text = last["new_text"]
        else:
            status, text_status, text = "in_force", "amended_not_reconstructed", None
        versions.append({"section_number": (versions[-1]["section_number"] if versions else
                                            first["new_section"] or None),
                         "valid_from": first["effective_date"], "earliest_from": first["amending_enactment_date"],
                         "status": status, "text_status": text_status, "heading": None, "full_text": text,
                         "amendment_clause_ids": [c["id"] for c in act_clauses],
                         "change_summary": "; ".join(summary(c) for c in act_clauses)})
    if base is not None and basis == "consolidated":
        versions.append({"section_number": base["section_number"], "valid_from": None, "earliest_from": None,
                         "status": "in_force", "text_status": "consolidated", "heading": base["heading"],
                         "full_text": base["full_text"], "amendment_clause_ids": [],
                         "change_summary": "India Code reprint, amended to an unknown date"})
    if repeal:
        versions.append({"section_number": versions[-1]["section_number"] if versions else None,
                         "valid_from": repeal[0], "earliest_from": repeal[0], "status": "repealed",
                         "text_status": "repealed", "heading": None, "full_text": None, "amendment_clause_ids": [],
                         "change_summary": f"repealed by {repeal[1]}"})
    rows: Rows = []
    last_text = None
    since: list[str] = []
    for n, v in enumerate(versions, start=1):
        if v["full_text"] is not None:
            last_text, since = n, []
        else:
            since = since + v["amendment_clause_ids"]
        nxt = versions[n]["valid_from"] if n < len(versions) else None
        rows.append({"id": f"{work['work_id']}:{key}:v{n}", "work_id": work["work_id"],
                     "jurisdiction": work["jurisdiction"], "text_basis": basis, "section_key": key,
                     **{k: v[k] for k in ("section_number", "valid_from", "earliest_from", "status", "text_status",
                                          "heading", "full_text", "amendment_clause_ids", "change_summary")},
                     "version_number": n, "valid_to": nxt, "last_text_version": last_text,
                     "clauses_since_text": since if v["full_text"] is None else [],
                     "unplaced_amendments": unplaced_for(unplaced, nxt) if v["status"] != "repealed" else []})
    return rows


def in_force_from(work: Row, basis: str, stated: str | None, notices: Rows):
    """section number -> the date the work's own text came into force: the date its commencement clause
    states; its enactment date when in force at once or without a clause; else the earliest commencement
    notification covering the section (or the whole Act) everywhere; else None."""
    def start(section: str | None) -> str | None:
        if basis == "date":
            return stated
        if basis in ("at_once", "no_clause"):
            return work["enactment_date"]
        number = section_key(section) or None
        hit = next((r for r in notices if commencements.covers(r, number)), None)
        return hit["commencement_date"] if hit else None
    return start


def build(tables: Mapping[str, Rows]) -> Rows:
    works = works_by_id(tables)
    targeted = {w: c for w, c in clauses_stage.by_target(tables.get(clauses_stage.FILE, [])).items() if w in works}
    repealed = repeals(tables, works)
    notified: defaultdict[str, Rows] = defaultdict(list)
    for r in sorted(tables.get(commencements.FILE, []), key=lambda r: (r["commencement_date"], r["id"])):
        if r["work_id"]:
            notified[r["work_id"]].append(r)
    wanted = set(targeted) | set(repealed)
    sections = sections_of(tables, wanted)
    rows: Rows = []
    for work_id in sorted(wanted):
        work, own = works[work_id], sections.get(work_id, [])
        basis = "consolidated" if any(FOOTNOTE.search(r["full_text"] or "") for r in own) else "as_enacted"
        own_basis, own_date = commencement(" ".join(r["full_text"] or "" for r in own[:3]))
        start_of = in_force_from(work, own_basis, own_date, notified.get(work_id, []))
        events: defaultdict[str, Rows] = defaultdict(list)
        inserted: list[tuple[str, Rows]] = []
        unplaced = [c for c in targeted.get(work_id, []) if c["target_unit"] != "section"]
        for c in targeted.get(work_id, []):
            if c["target_unit"] != "section":
                continue
            if c["operation"] == "insertion" and c["whole_section"]:
                new = section_key(c["new_section"]) if c["new_section"] else ""
                if new and new != section_key(c["target_section"]):
                    events[new].append(c)
                else:
                    inserted.append((f"after{section_key(c['target_section'])}", [c]))
            else:
                events[section_key(c["target_section"])].append(c)
        seen: set[str] = set()
        for base in own:
            key = section_key(base["section_number"])
            if not key or key in seen:
                continue
            seen.add(key)
            rows += series(base, events.pop(key, []), work=work, key=key, basis=basis,
                           repeal=repealed.get(work_id),
                           unplaced=unplaced, start=start_of(base["section_number"]))
        for key, evs in sorted(events.items()):  # sections the base text lacks: inserted, or not segmented
            rows += series(None, evs, work=work, key=key, basis=basis, repeal=repealed.get(work_id),
                           unplaced=unplaced)
        for n, (anchor, evs) in enumerate(inserted, start=1):
            rows += series(None, evs, work=work, key=f"{anchor}-{n}", basis=basis, repeal=repealed.get(work_id),
                           unplaced=unplaced)
    return rows


def coverage(rows: Rows) -> Coverage:
    return {"work_section_versions": {
        "versions": len(rows),
        "works": len({r["work_id"] for r in rows}),
        "sections": len({(r["work_id"], r["section_key"]) for r in rows}),
        "text_basis": counts(r["text_basis"] for r in {r["work_id"]: r for r in rows}.values()),
        "text_status": counts(r["text_status"] for r in rows),
        "status": counts(r["status"] for r in rows),
        "valid_from_unknown": sum(r["valid_from"] is None for r in rows),
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="work_section_version.schema.json", build=build,
                     coverage=coverage, since=V090, partition=lambda r: r["jurisdiction"])
