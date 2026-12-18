"""
Parsing of amending Acts' operative clauses and of commencement clauses,
shared by the amendment_clauses and work_section_versions stages.

The Acts' texts are OCR or text layers of Gazette prints: words split by stray
spaces ("subst ituted", "sec tion"), quotes and dashes in many forms. Matching
is therefore done on the text squashed to lower case without whitespace, and
spans found there are mapped back to the original characters.

A clause is one section of an amending Act (its section 1, the short title and
commencement, excepted). Its parts:

- target: the first "section N" it names ("In section 5 ...", "For section
  46 ...", "After section 2A ...", "Section 7 of the principal Act shall be
  omitted"), not a "sub-section"; else the Schedule it names ("after the Fifth
  Schedule ..." -> "fifth schedule"); else none (a long title, preamble or
  heading amendment, kept with target_section null).
- operation: substitution, insertion, omission, renumbering (by the clause's
  verb "shall be substituted / inserted or added / omitted or deleted /
  renumbered"), else amendment.
- whole: True when the clause replaces, inserts or omits whole sections ("for
  section 46, the following section shall be substituted", "after section 2A
  ..., the following section(s) shall be inserted", "section 7 ... shall be
  omitted"); the new text (new_text) is then everything after "namely" in the
  clause, and new_section the number it starts with (an insertion's own number,
  e.g. 2B, which may differ from the anchor section).
- cited: "In the X Act, YYYY" (or "of the X Act, YYYY") the clause names; the
  stage resolves it, else uses the principal Act.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from enrich.dates import MONTHS, iso_date

SECTION_NO = r"(\d{1,4}[a-z]{0,3})"
# "section 5", not "sub-section (5)" nor "subsection 5"
# Read from the original text, where a section's letter suffix is upper case ("2A") and "of" follows a space.
TARGET = re.compile(r"(?<![Ss]ub)(?<![Ss]ub-)(?<![Ss]ub\u2013)\b[Ss]\s?e\s?c\s?t\s?[i1l]\s?o\s?n\s*(\d{1,4}(?:\s?[A-Z]{1,3})?)"
                    r"(?![\da-z])")
SCHEDULE = re.compile(r"(?:the|in|to|for|after|before)((?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|"
                      r"tenth|eleventh|twelfth|[ivx]+)?)schedule")
BE = r"shall(?:be|he|bc)"  # OCR reads "be" as "he" or "bc"
VERBS = [("substitution", re.compile(r"substitut")),
         ("omission", re.compile(r"(?:omitted|deleted)")),
         ("renumbering", re.compile(r"(?:re-?numbered|re-?lettered)")),
         ("insertion", re.compile(r"(?:inserted|added)"))]
# Whole sections: "for section 46 [of the principal Act], the following [section] shall be substituted",
# "after section 2A ..., the following [new] section(s) shall be inserted", "section 7 of the principal
# Act shall be omitted".
FOLLOWING = r"[,.;:]?thefollowing(?:n?e?w?sections?(?:and[a-z]+)?)?"
OF_PRINCIPAL = r"(?:oftheprincipalact|ofthesaidact)?"
WHOLE = [("substitution", re.compile(rf"forsections?{SECTION_NO}(?:(?:and|,|to){SECTION_NO})*{OF_PRINCIPAL}{FOLLOWING}"
                                     rf"{BE}substituted")),
         ("insertion", re.compile(rf"(?:after|before)section{SECTION_NO}{OF_PRINCIPAL}{FOLLOWING}{BE}(?:inserted|added)")),
         ("omission", re.compile(rf"^\W*(?:\d+[a-z]?\.)?sections?{SECTION_NO}(?:(?:and|,|to){SECTION_NO})*of(?:the)?"
                                 rf"(?:principalact|saidact)[^;]{{0,40}}?{BE}(?:omitted|deleted)"))]
NAMELY = re.compile(r"namely")
# The Act a clause amends: "In the X Act, YYYY", "In section 5 of the X Act, YYYY", in its opening words
# (CITED_WINDOW characters); not an Act it mentions in passing ("registered under the Companies Act").
CITED = re.compile(r"\bIn\s+(?:[^,;]{0,60}?\s+of\s+)?the\s+([A-Z](?:(?!\bthe\b)[^;:()]){2,150}?"
                   r"(?:Act|Code|Adhiniyam|Regulation))\s*,?\s*(\d{4})")
CITED_WINDOW = 300
PRINCIPAL = re.compile(r"principalact|saidact")
NEW_NUMBER = re.compile(r"(?<![\d(])(\d{1,4}[A-Z]{0,3})\s*\.\s*(?=\S)")
# commencement
COMMENCEMENT_SPAN = 600  # squashed characters around the clause's "into force"
AT_ONCE = re.compile(r"comeintoforce(?:atonce|forthwith|onthedateofitspublication|fromthedateofitspublication|"
                     r"onthedateofpublication|onitspublication)")
MONTH_FIRST = re.compile(r"comeintoforce(?:witheffectfrom|on|from)?(?:the)?([a-z]+?)(\d{1,2})(?:st|nd|rd|th)?,?(\d{4})")
NOTIFIED = re.compile(r"intoforceonsuch(?:date|dates)|bynotification|maybynotification|appointedby|asthe(?:state|central)"
                      r"governmentmay")
DEEMED_OR_ON = re.compile(r"(?:deemedtohavecomeintoforce|shallcomeintoforce|comeintoforce)(?:witheffectfrom|on|from)?"
                          r"(?:the)?(\d{1,2})(?:st|nd|rd|th)?(?:dayof)?([a-z]+?),?(\d{4})")


def squash(text: str) -> tuple[str, list[int]]:
    """The text lower-cased without whitespace, and for each of its characters
    the index of the original character."""
    chars, index = [], []
    for i, c in enumerate(text):
        if not c.isspace():
            chars.append(c.lower())
            index.append(i)
    return "".join(chars), index


@dataclass(frozen=True)
class Clause:
    target_section: str | None
    target_unit: str  # section | schedule | other
    operation: str
    whole: bool
    new_section: str | None
    new_text: str | None
    cited_name: str | None
    cited_year: int | None
    principal: bool


def normal_section(number: str) -> str:
    return "".join(number.split()).upper().lstrip("0") or "0"


def parse_clause(text: str) -> Clause:
    s, index = squash(text)
    found = [op for op, verb in VERBS if verb.search(s)]
    operation = found[0] if len(found) == 1 else "amendment"
    whole_op, whole_m = next(((op, m) for op, pattern in WHOLE if (m := pattern.search(s))), (None, None))
    target_m = TARGET.search(text)
    schedule_m = SCHEDULE.search(s) if not target_m else None
    target = normal_section(whole_m[1]) if whole_m else (normal_section(target_m[1]) if target_m else None)
    unit = "section" if target else ("schedule" if schedule_m else "other")
    if unit == "schedule":
        target = f"{schedule_m[1] or ''} schedule".strip()
    new_section = new_text = None
    if whole_m and whole_op != "omission":
        operation = whole_op
        if (n := NAMELY.search(s, whole_m.end())) and n.end() < len(index):
            new_text = text[index[n.end()]:].lstrip(" :;-—––—\"“'‘").strip() or None
            if new_text and (m := NEW_NUMBER.search(new_text[:300])):
                new_section = normal_section(m[1])
    elif whole_m:
        operation = "omission"
    cited = CITED.search(" ".join(text.split())[:CITED_WINDOW])
    return Clause(target_section=target, target_unit=unit, operation=operation, whole=whole_m is not None,
                  new_section=new_section if whole_op == "insertion" else (target if whole_m else None),
                  new_text=new_text, cited_name=" ".join(cited[1].split()) if cited else None,
                  cited_year=int(cited[2]) if cited else None, principal=bool(PRINCIPAL.search(s)))


def commencement(text: str) -> tuple[str, str | None]:
    """(basis, date) of an Act's commencement clause (in its first sections):
    at_once (date None: the caller uses the Act's assent or publication date),
    date (a stated or deemed date), notified (by later notification),
    no_clause (none: in force from assent, by the General Clauses Acts) or
    unknown (a clause that could not be read)."""
    s, _ = squash(text)
    # The clause follows the short title ("This Act may be called ..."): read only the words from there to
    # the first "into force" and a little after, not definitions that mention notifications.
    start = max(0, s.find("maybecalled"))
    force = s.find("intoforce", start)
    if force < 0 or force - start > COMMENCEMENT_SPAN:
        return "no_clause", None
    s = s[max(start, force - COMMENCEMENT_SPAN // 2):force + COMMENCEMENT_SPAN // 2]
    if (m := DEEMED_OR_ON.search(s)) and m[2] in MONTHS and (d := iso_date(m[3], MONTHS[m[2]], m[1])):
        return "date", d
    if (m := MONTH_FIRST.search(s)) and m[1] in MONTHS and (d := iso_date(m[3], MONTHS[m[1]], m[2])):
        return "date", d
    if AT_ONCE.search(s):
        return "at_once", None
    if NOTIFIED.search(s):
        return "notified", None
    # No commencement clause: by the General Clauses Acts (Central s. 5, and the States' own), the Act
    # comes into force on the day it is assented to.
    return "unknown", None
