"""
State Acts read from State Gazette text (v0.9.0): which gazettes publish an
enacted State Act, and that Act's number, year, short title and assent date.
Used by scripts/crawlers/state_gazettes.py (on archive.org's OCR text, to pick
the gazettes worth fetching) and by the state_acts stage (on the text of the
fetched PDF, which decides).

A gazette publishes an enacted Act when it prints the publication formula
("The following Act of the Haryana Legislature received the assent of the
Governor on the 4th April, 2025, and is hereby published", or a Hindi State's
"... as passed by the Legislature and assented to by the Governor on ...") and
the Act's own number ("Haryana Act No. 10 of 2025", "MAHARASHTRA ACT No. XL OF
2025", "Uttar Pradesh Adhiniyam Sankhya 5 of 2025"). A Bill (an assent formula
is never printed for one), an Ordinance and a notification under an Act are
not Acts. The Act's number is the first one of the assent year that is not a
Bill's or a Central Act's; a gazette printing two or more short titles ("This
Act may be called ...") holds several Acts and is left out (multiple).
"""

from __future__ import annotations

import re

from enrich.dates import MONTHS, iso_date

ASSENT = re.compile(
    r"(?:received\s+the\s+assent\s+of\s+the|assented\s+to\s+by\s+the|assent\s+of\s+the)\s+"
    r"(?:Governor|President|Lieutenant\s+Governor|Lt\.?\s*Governor|Administrator)\b"
    r"[^.;]{0,60}?(?:on\s+)?(?:the\s+)?(\d{1,2})\s*(?:st|nd|rd|th)?[\"'\u201c\u201d\u2019`]?\s*(?:day\s+of\s+)?([A-Za-z]+)"
    r"\s*,?\s*(\d{4})",
    re.IGNORECASE)
NUMBER = re.compile(
    r"(?P<before>.{0,24})\b(?:Act|Adhiniyam)\s*(?:No\.?|Number|Sankhya|Sankhyak)?\s*"
    r"(?P<number>[0-9]{1,3}|[IVXLC]{1,9})\s*(?:of|OF|Of)\s*(?P<year>\d{4})", re.IGNORECASE | re.DOTALL)
NOT_OWN = re.compile(r"(?:Central|Bill|L\.\s*A\.|Parliament|Regulation)\W*$", re.IGNORECASE)
SHORT_TITLE = re.compile(r"(?:This|The)\s+Act\s+may\s+be\s+called\s+the\s+(.{5,250}?(?:Act|Adhiniyam|Code),?\s*\d{4})",
                         re.IGNORECASE | re.DOTALL)
ORDINANCE = re.compile(r"\bOrdinance\s*No\.?\s*[0-9IVXLC]+\s*of\s*\d{4}", re.IGNORECASE)
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
HEADER_CHARS = 12000
# Indic digits as ASCII ("KARNATAKA ACT No.5೦" is No. 50); OCR reads a Kannada gazette's "No." as "೫೦."
INDIC_DIGITS = {ord(c): str(i) for block in ("०१२३४५६७८९", "೦೧೨೩೪೫೬೭೮೯", "౦౧౨౩౪౫౬౭౮౯", "০১২৩৪৫৬৭৮৯", "૦૧૨૩૪૫૬૭૮૯",
                                              "੦੧੨੩੪੫੬੭੮੯", "୦୧୨୩୪୫୬୭୮୯", "௦௧௨௩௪௫௬௭௮௯", "൦൧൨൩൪൫൬൭൮൯")
                for i, c in enumerate(block)}
KANNADA_NO = re.compile(r"(\bAct\s*)೫೦\s*\.", re.IGNORECASE)  # the formula and the number are printed at the head of the gazette


def roman(numeral: str) -> int | None:
    values = [ROMAN.get(ch) for ch in numeral.upper()]
    if None in values:
        return None
    total = sum(-v if i + 1 < len(values) and v < values[i + 1] else v for i, v in enumerate(values))
    return total or None


def act_number(raw: str) -> int | None:
    return int(raw) if raw.isdigit() else roman(raw)


def parse(text: str) -> dict:
    """{"kind": "act", number, year, title, enacted} for a gazette publishing
    one enacted Act; else {"kind": "not_an_act" | "multiple" | "no_number"}."""
    flat = KANNADA_NO.sub(r"\1No.", " ".join((text or "").split())).translate(INDIC_DIGITS)
    head = flat[:HEADER_CHARS]
    assent = ASSENT.search(head)
    month = MONTHS.get(assent[2].lower()) if assent else None
    if not assent or month is None or ORDINANCE.search(head[:assent.start()]):
        return {"kind": "not_an_act"}
    year = assent[3]
    titles = {" ".join(t.split()).rstrip(",. ").lower() for t in SHORT_TITLE.findall(flat)}
    if len(titles) > 1:
        return {"kind": "multiple"}
    number = next((n for n in NUMBER.finditer(head)
                   if n["year"] == year and not NOT_OWN.search(n["before"]) and act_number(n["number"])), None)
    if number is None:
        return {"kind": "no_number"}
    title = SHORT_TITLE.search(flat)
    short = " ".join(f"The {title[1]}".split()) if title else None
    if short and (short.count("(") != short.count(")") or re.search(r"short\s+title", short, re.IGNORECASE)):
        short = None  # a margin note or OCR noise interleaved
    return {"kind": "act", "number": str(act_number(number["number"])), "year": year, "title": short,
            "enacted": iso_date(year, month, assent[1])}
