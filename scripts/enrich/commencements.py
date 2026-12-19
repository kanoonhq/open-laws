"""
commencement_notifications stage (v0.9.0): the dates on which Central Acts,
or some of their provisions, were brought into force by notification in the
Extraordinary Gazette of India, from tables[COMMENCEMENT_NOTICES]
(scripts/crawlers/commencements.py: archive.org's OCR text of each notice).

- One row per appointment: "In exercise of the powers conferred by
  sub-section (2) of section 1 of the X Act, YYYY ..., the Central Government
  hereby appoints the 1st day of July, 2024 as the date on which [the
  provisions of ...] shall come into force [in the State of ...]". A notice
  with several appointments gives several rows; each takes the Act cited
  last before it (else the one the archive.org item's subject cites).
- provisions: the words between "on which" and "shall come into force".
  whole_act: they are "the said Act" or "the provisions of the said Act" (no
  "except"); sections: the section numbers they name (ranges "sections 2 to
  5" expanded); except_sections: those after "except". territory: "in the
  State of Rajasthan" and the like, when the appointment is limited to one.
- Resolution: the Central Act (corpus or supplement) of that name and year
  (amendment_clauses.Resolver), else null.
- Dates: commencement_date is the appointed date (days in words read; "the
  date of publication of this notification" is the gazette's date).
  Unreadable appointments are left out.
- id: {archive.org identifier}:{n}, n from 1 in text order.

covers(row, section) tells whether an appointment brings a section into force.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

import pyarrow as pa

from enrich import V090, Coverage, DerivedTable, Row, Rows, counts, gazette_id
from enrich.dates import MONTHS, iso_date

FILE = "commencement_notifications.parquet"
COMMENCEMENT_NOTICES = "commencement_notices"  # ok lines of notices.jsonl
STRING, INT32, BOOL = pa.string(), pa.int32(), pa.bool_()
SCHEMA = pa.schema([
    ("id", STRING), ("gazette_date", STRING), ("gazette_id", STRING), ("ministry", STRING),
    ("act_citation", STRING), ("act_year", INT32), ("work_id", STRING), ("commencement_date", STRING),
    ("provisions", STRING), ("whole_act", BOOL), ("sections", pa.list_(STRING)),
    ("except_sections", pa.list_(STRING)), ("territory", STRING), ("listing_url", STRING), ("text_url", STRING),
    ("text_sha256", STRING),
])
CITED = re.compile(r"section\s*[1lI]\s*of\s+the\s*([A-Z][^;:]{3,160}?(?:Act|Code|Sanhita|Adhiniyam))\s*,?\s*(\d{4})",
                   re.IGNORECASE)
MONTH = "|".join(MONTHS)
ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
            "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth", "eighteenth",
            "nineteenth", "twentieth", "twenty-first", "twenty-second", "twenty-third", "twenty-fourth",
            "twenty-fifth", "twenty-sixth", "twenty-seventh", "twenty-eighth", "twenty-ninth", "thirtieth",
            "thirty-first"]
DAY_WORD = {w: n for n, w in enumerate(ORDINALS, start=1)}
DAY = r"(\d{1,2}|" + "|".join(sorted((w.replace("-", r"\s*-?\s*") for w in ORDINALS), key=len, reverse=True)) + ")"
# "appoints the 1st day of July, 2024 as the date on which ...", "appoints July 1, 2024 as ...", OCR slips
# ("tshe", "dale") allowed; or "appoints the date of publication of this notification ... as the date".
ON_WHICH = (r"\s*,?\s*as\s+the\s+da[tl]es?\s+on\s+which\s+(.{3,900}?)\s+(?:shall|will)\s+(?:also\s+)?come\s+into\s+"
            r"force(\s+in\s+the\s+(?:State|Union\s+territory|Union\s+Territory)s?\s+of\s+[A-Z][\w &-]{2,60})?")
APPOINTS = re.compile(
    rf"appoints?\s+(?:t\w{{0,2}}he\s+)?(?:{DAY}\s*(?:st|nd|rd|th)?\s*(?:day\s+of\s+)?({MONTH})|({MONTH})\s+(\d{{1,2}}))"
    rf"\s*,?\s*(\d{{4}}){ON_WHICH}", re.IGNORECASE | re.DOTALL)
ON_PUBLICATION = re.compile(rf"appoints?\s+(?:t\w{{0,2}}he\s+)?date\s+of\s+(?:its\s+)?publication\s+of\s+th(?:is|e)\s+"
                            rf"notification(?:\s+in\s+the\s+Official\s+Gazette)?{ON_WHICH}",
                            re.IGNORECASE | re.DOTALL)
WHOLE = re.compile(r"^(?:all\s+)?(?:the\s+)?(?:provi\s?sions\s+of\s+(?:the\s+)?)?said\s+A[ce]?[ct]t?$", re.IGNORECASE)
SECTION_LIST = re.compile(r"\b[Ss]ections?\s+((?:\d{1,4}[A-Z]{0,3}(?:\s*(?:,|and|to|-|–)\s*)?)+)")
RANGE = re.compile(r"(\d{1,4})\s*(?:to|-|–)\s*(\d{1,4})\b")
NUMBER = re.compile(r"\d{1,4}[A-Z]{0,3}")
EXCEPT = re.compile(r"\b(?:except|other\s+than|excluding)\b", re.IGNORECASE)


def section_numbers(text: str) -> list[str]:
    """The section numbers a provisions text names, ranges expanded ("sections 2 to 5, 7 and 9A")."""
    found: list[str] = []
    for m in SECTION_LIST.finditer(text):
        listed = m[1]
        for a, b in RANGE.findall(listed):
            if int(a) < int(b) <= int(a) + 500:
                found += [str(n) for n in range(int(a), int(b) + 1)]
        found += NUMBER.findall(RANGE.sub(" ", listed))
    return list(dict.fromkeys(found))


def ocr_year(year: str, published: str | None, cited_year: str | None = None) -> str:
    """year as printed, or, when it is more than five years from the
    gazette's (OCR read "1962" as "1902", "1954" as "1064"), the one year
    within five years of the gazette's that differs from it in one digit. A
    later year is kept when the Act cited is itself later than the gazette's
    date (archive.org dated the item wrongly)."""
    if not published or not year.isdigit():
        return year
    gazette = int(published[:4])
    if abs(int(year) - gazette) <= 5 or (int(year) > gazette and cited_year and int(cited_year) > gazette + 1):
        return year
    fixes = {y for y in range(gazette - 5, gazette + 6)
             if len(str(y)) == len(year) and sum(a != b for a, b in zip(str(y), year)) == 1}
    return str(fixes.pop()) if len(fixes) == 1 else year


def appointments(text: str, published: str | None = None, subject: str = "") -> list[dict]:
    """The appointments in a notice's text; published (the gazette date) dates one that appoints "the date
    of publication of this notification"."""
    flat = " ".join(text.split())
    out = []
    found = [(m.start(), m, None) for m in APPOINTS.finditer(flat)]
    found += [(m.start(), m, published) for m in ON_PUBLICATION.finditer(flat)] if published else []
    for start, m, on in sorted(found, key=lambda f: f[0]):
        cited = None
        for c in CITED.finditer(flat, 0, start):
            cited = c
        cited = cited or CITED.search(" ".join(subject.split()))  # the item's subject, when OCR lost it
        if on:
            date, provisions_text, territory = on, m[1], m[2]
        else:
            day, month = (m[1], m[2]) if m[1] else (m[4], m[3])
            day = DAY_WORD.get(re.sub(r"[\s-]+", "-", day.lower()), day)
            date = iso_date(ocr_year(m[5], published, cited[2] if cited else None), MONTHS[month.lower()], day)
            provisions_text, territory = m[6], m[7]
        if date is None or date < "1800":  # a year OCR misread past repair
            continue
        provisions = " ".join(provisions_text.split())
        main, excepted = provisions, ""
        if (cut := EXCEPT.search(provisions)):
            main, excepted = provisions[:cut.start()], provisions[cut.end():]
        whole = bool(WHOLE.match(main.strip(" ,"))) and not excepted
        out.append({"act_citation": f"{' '.join(cited[1].split())}, {cited[2]}" if cited else None,
                    "act_name": " ".join(cited[1].split()) if cited else None,
                    "act_year": int(cited[2]) if cited else None, "commencement_date": date,
                    "provisions": provisions, "whole_act": whole,
                    "sections": [] if whole else section_numbers(main),
                    "except_sections": section_numbers(excepted) if excepted else [],
                    "territory": re.sub(r"^in\s+the\s+", "", " ".join(territory.split())) if territory else None})
    return out


def build(tables: Mapping[str, Rows]) -> Rows:
    from enrich import amendment_clauses as clauses_stage  # its Resolver; no cycle at import time

    resolver = clauses_stage.Resolver([], clauses_stage.central_works(tables))
    rows: Rows = []
    for notice in sorted(tables.get(COMMENCEMENT_NOTICES, []), key=lambda n: n["identifier"]):
        for n, a in enumerate(appointments(notice["text"], notice["date"] or None, notice.get("subject") or ""), start=1):
            work = (resolver.resolve(clauses_stage.CENTRAL, a["act_name"], a["act_year"], a["act_year"])
                    if a["act_name"] else None)
            rows.append({"id": f"{notice['identifier']}:{n}", "gazette_date": notice["date"] or None,
                         "gazette_id": gazette_id(notice.get("gazette_id")), "ministry": notice.get("ministry"),
                         "act_citation": a["act_citation"], "act_year": a["act_year"],
                         "work_id": work["work_id"] if work else None,
                         **{k: a[k] for k in ("commencement_date", "provisions", "whole_act", "sections",
                                              "except_sections", "territory")},
                         "listing_url": notice["listing_url"], "text_url": notice["text_url"],
                         "text_sha256": notice["text_sha256"]})
    return rows


def covers(row: Row, section: str | None) -> bool:
    """Whether the appointment brings `section` (None: the Act as a whole) into force everywhere."""
    if row["territory"]:
        return False
    if row["whole_act"]:
        return True
    if section is None:
        return False
    if row["except_sections"]:
        return section not in row["except_sections"] and not row["sections"]
    return section in row["sections"]


def coverage(rows: Rows) -> Coverage:
    return {"commencement_notifications": {
        "appointments": len(rows),
        "notices": len({r["id"].rsplit(":", 1)[0] for r in rows}),
        "resolved": sum(r["work_id"] is not None for r in rows),
        "acts": len({r["work_id"] for r in rows if r["work_id"]}),
        "whole_act": sum(r["whole_act"] for r in rows),
        "territorial": sum(r["territory"] is not None for r in rows),
        "by_decade": counts(f"{r['commencement_date'][:3]}0s" for r in rows),
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="commencement_notification.schema.json", build=build,
                     coverage=coverage, since=V090)
