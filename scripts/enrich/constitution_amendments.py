"""
constitution_amendment_events stage (v0.9.0): one row per amending footnote of
the Constitution of India, from the article texts of the Central supplement's
Constitution work (the Legislative Department's diglot edition, up to date to
the One Hundred and Sixth Amendment).

- Footnote: "N. Ins. by the Constitution (Forty-fourth Amendment) Act, 1978,
  s. 4 (w.e.f. 20-6-1979)." as printed inside an article's text; "N. ... by
  s. 5, ibid." cites the Act of the footnote before it in the same article.
- amendment_number: the ordinal of the Amendment Act ("One Hundred and
  First" -> 101); null when the words do not parse.
- operation: from the footnote's verb: Ins./Added/inserted -> insertion,
  Subs./substituted -> substitution, omitted/Rep. -> omission, renumbered ->
  renumbering, else other.
- provisions_affected: [the article's slug] when the article's text carries
  the footnote's marker "N[" (or "N*"), else [] (the footnote was printed on a
  page shared with another article). A further citation inside a footnote
  ('... subs. for "sixty years" by the Constitution (...)') is a row of its
  own with a null footnote_number and no provisions_affected.
- wef_date: the "(w.e.f. D-M-YYYY)" date; is_retrospective: true for "with
  retrospective effect", else null.
- id: constitution:ev:{amendment_number or x}:{article slug}:fn{N}, with -2,
  -3, ... on collision, in text order (host_section "preamble" for the
  Preamble; x for an unparsed number or a citation without a footnote number).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

import pyarrow as pa

from enrich import V090, Coverage, DerivedTable, Row, Rows, counts, unique_ids
from enrich import central_supplement_sections as sections_stage
from enrich.dates import iso_date

FILE = "constitution_amendment_events.parquet"
CONSTITUTION = "in-central/constitution/1950/1"
OPERATIONS = ("substitution", "insertion", "omission", "renumbering", "other")
LAST_AMENDMENT = 106  # the edition is up to date to the One Hundred and Sixth Amendment (2023)
STRING, INT32, STRINGS = pa.string(), pa.int32(), pa.list_(pa.string())
SCHEMA = pa.schema([
    ("id", STRING), ("work_id", STRING), ("host_section", STRING), ("provisions_affected", STRINGS),
    ("operation", STRING), ("amendment_number", INT32), ("amendment_year", INT32),
    ("amending_citation", STRING), ("amending_section", STRING), ("wef_date", STRING),
    ("is_retrospective", pa.bool_()), ("footnote_number", INT32), ("footnote_text", STRING),
])

ACT = r"Constitution\s*\(\s*(?P<ordinal>[A-Za-z][A-Za-z\- ]*?)\s*Amendment\s*\)\s*Act,?\s*(?P<year>\d{4})"
SECTION = r"(?:\s*,\s*s(?:ec)?s?\.\s*(?P<section>\d+[A-Z]?))?"
EFFECT = r"(?:\s*,?\s*\((?P<effect>(?:w\.\s*e\.\s*f\.|with)[^)]*)\))?"
# The footnote number, then at most 200 characters of wording before the Act.
LEAD = r"(?<![\w.\[])(?P<n>\d{1,3})\.\s+(?P<lead>(?:(?!\d{1,3}\.\s)[^\[\]]){0,200}?)"
BY_ACT = r"\bby\s+(?:the\s+)?" + ACT + SECTION + EFFECT
FOOTNOTE = re.compile(LEAD + BY_ACT, re.DOTALL)
# A further citation inside a footnote ('... subs. for "sixty years" by the Constitution (...)'): its
# wording back to the last full stop or bracket.
CITATION = re.compile(r"(?P<lead>[^.\[\]]{0,200}?)" + BY_ACT, re.DOTALL)
IBID = re.compile(LEAD + r"\bby\s+s\.\s*(?P<section>\d+[A-Z]?)\s*,\s*ibid\.?" + EFFECT, re.DOTALL)
WEF = re.compile(r"(\d{1,2})\s*[-.]\s*(\d{1,2})\s*[-.]\s*(\d{4})")

UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
         "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
         "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
         "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
         "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19,
         "twentieth": 20, "thirtieth": 30, "fortieth": 40, "fiftieth": 50, "sixtieth": 60, "seventieth": 70,
         "eightieth": 80, "ninetieth": 90}
TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def ordinal_number(words: str) -> int | None:
    """"One Hundred and Sixth" -> 106, "Forty-fourth" -> 44, "Hundredth" -> 100; None when unparsable."""
    total = 0
    for word in re.split(r"[\s\-]+", words.lower()):
        if word in ("and", ""):
            continue
        if word in ("hundred", "hundredth"):
            total = max(total, 1) * 100
        elif word in UNITS:
            total += UNITS[word]
        elif tens := next((t for t in TENS if word.startswith(t) and word[len(t):] in UNITS), None):
            total += UNITS[tens] + UNITS[word[len(tens):]]  # "Fortyfourth", printed without its hyphen
        else:
            return None
    return total if 1 <= total <= LAST_AMENDMENT else None


def operation(lead: str) -> str:
    text = lead.lower()
    if re.search(r"\bsubs\b|substituted", text):
        return "substitution"
    if re.search(r"\bins\b|inserted|\badded\b", text):
        return "insertion"
    if re.search(r"omitted|\brep\b", text):
        return "omission"
    if re.search(r"re-?\s?numbered|re-?\s?lettered", text):
        return "renumbering"
    return "other"


def wef_date(effect: str | None) -> str | None:
    m = WEF.search(effect or "")
    return iso_date(m[3], m[2], m[1]) if m and re.match(r"w\.\s*e", effect or "", re.IGNORECASE) else None


def footnotes(text: str) -> list[re.Match[str]]:
    """The amending footnotes of one article's text, in text order: numbered
    ones, then any further citation outside them (no footnote number)."""
    found = {m.start(): m for pattern in (FOOTNOTE, IBID) for m in pattern.finditer(text)}
    spans = [(m.start(), m.end()) for m in found.values()]
    for m in CITATION.finditer(text):
        act = m.start("ordinal")
        if not any(start <= act < end for start, end in spans):
            found[m.start()] = m
    return [found[start] for start in sorted(found)]


def has_marker(text: str, n: str, footnote_start: int) -> bool:
    marker = re.compile(rf"(?<![\d.]){n}\s*[\[*]")
    return any(m.start() != footnote_start for m in marker.finditer(text))


def section_events(section: Row) -> Rows:
    text = section["full_text"] or ""
    host = section["slug"] or section["structural_unit"]  # the preamble has no slug
    rows: Rows = []
    previous: Row | None = None
    for m in footnotes(text):
        cited = m.groupdict()
        if cited.get("ordinal"):
            act = {"amendment_number": ordinal_number(cited["ordinal"]), "amendment_year": int(cited["year"]),
                   "amending_citation": " ".join(f"Constitution ({cited['ordinal']} Amendment) Act, "
                                                 f"{cited['year']}".split())}
        elif previous is not None:  # ibid.
            act = {k: previous[k] for k in ("amendment_number", "amendment_year", "amending_citation")}
        else:
            continue
        effect = cited.get("effect")
        number = cited.get("n")
        row = {"work_id": section["work_id"], "host_section": host,
               "provisions_affected": [host] if number and has_marker(text, number, m.start()) else [],
               "operation": operation(m["lead"]), **act, "amending_section": cited.get("section"),
               "wef_date": wef_date(effect),
               "is_retrospective": True if effect and "retrospective" in effect.lower() else None,
               "footnote_number": int(number) if number else None,
               "footnote_text": " ".join(m.group(0).split())}
        rows.append(row)
        previous = row
    return rows


def build(tables: Mapping[str, Rows]) -> Rows:
    sections = sorted((s for s in tables[sections_stage.FILE] if s["work_id"] == CONSTITUTION),
                      key=lambda s: s["ordinal"])
    rows = [row for s in sections for row in section_events(s)]
    bases = [f"constitution:ev:{r['amendment_number'] or 'x'}:{r['host_section']}:fn{r['footnote_number'] or 'x'}"
             for r in rows]
    return [{"id": row_id, **{k: r[k] for k in SCHEMA.names if k != "id"}}
            for row_id, r in zip(unique_ids(bases), rows, strict=True)]


def coverage(rows: Rows) -> Coverage:
    numbers = Counter(r["amendment_number"] for r in rows if r["amendment_number"])
    return {"constitution_amendment_events": {
        "events": len(rows),
        "amendments_cited": len(numbers),
        "amendments_not_cited": [n for n in range(1, LAST_AMENDMENT + 1) if n not in numbers],
        "linked_to_article": sum(bool(r["provisions_affected"]) for r in rows),
        "amendment_number_unparsed": sum(r["amendment_number"] is None for r in rows),
        "operation": counts(r["operation"] for r in rows),
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="constitution_amendment_event.schema.json",
                     build=build, coverage=coverage, since=V090)
