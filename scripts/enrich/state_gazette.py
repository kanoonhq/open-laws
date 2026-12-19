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
    r"(?P<before>.{0,24})\b(?:Act|Adhiniyam)\s*:?\s*(?:No\s*\.?|Number|Sankhya|Sankhyak)?\s*"
    r"(?P<number>[0-9]{1,3}|[IVXLC]{1,9})\s*(?:of|OF|Of)\s*(?P<year>\d{4})", re.IGNORECASE | re.DOTALL)
# "The following Act of Parliament ... is republished" (not "Parliamentary Affairs Department")
PARLIAMENT = re.compile(r"\b(?:of|by)\s*Parliament\b", re.IGNORECASE)
PARLIAMENT_WINDOW = 400
FOLLOWING = re.compile(r"The\s+following\s+Acts?\b", re.IGNORECASE)
FORMULA_LEAD = 300
NOT_OWN = re.compile(r"(?:Central|Bill|L\.\s*A\.|Parliament|Regulation)\W*$", re.IGNORECASE)
SHORT_TITLE = re.compile(r"(?:This|The)\s+Act\s+may\s+be\s+called\s+the\s+(.{5,250}?(?:Act|Adhiniyam|Code),?\s*\d{4})",
                         re.IGNORECASE | re.DOTALL)
ORDINANCE = re.compile(r"\bOrdinance\s*No\.?\s*[0-9IVXLC]+\s*of\s*\d{4}", re.IGNORECASE)
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
HEADER_CHARS = 12000  # the formula and the number are printed at the head of the gazette
# Indic digits as ASCII ("KARNATAKA ACT No.5೦" is No. 50); OCR reads a Kannada gazette's "No." as "೫೦."
INDIC_DIGITS = {ord(c): str(i) for block in ("०१२३४५६७८९", "೦೧೨೩೪೫೬೭೮೯", "౦౧౨౩౪౫౬౭౮౯", "০১২৩৪৫৬৭৮৯", "૦૧૨૩૪૫૬૭૮૯",
                                              "੦੧੨੩੪੫੬੭੮੯", "୦୧୨୩୪୫୬୭୮୯", "௦௧௨௩௪௫௬௭௮௯", "൦൧൨൩൪൫൬൭൮൯")
                for i, c in enumerate(block)}
KANNADA_NO = re.compile(r"(\bAct\s*)೫೦(\s*)\.", re.IGNORECASE)


def roman(numeral: str) -> int | None:
    values = [ROMAN.get(ch) for ch in numeral.upper()]
    if None in values:
        return None
    total = sum(-v if i + 1 < len(values) and v < values[i + 1] else v for i, v in enumerate(values))
    return total or None


def act_number(raw: str) -> int | None:
    return int(raw) if raw.isdigit() else roman(raw)


def flatten(text: str) -> tuple[str, list[int]]:
    """The text with each whitespace run as one space, Indic digits as ASCII
    and a Kannada gazette's OCR'd "No." repaired, and each character's offset
    in the original text."""
    flat: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text or ""):
        if ch.isspace():
            if flat and flat[-1] != " ":
                flat.append(" ")
                index.append(i)
            continue
        flat.append(ch)
        index.append(i)
    if flat and flat[-1] == " ":
        flat.pop()
        index.pop()
    joined = KANNADA_NO.sub(lambda m: f"{m[1]}No{m[2]}.", "".join(flat)).translate(INDIC_DIGITS)
    return joined, index


def assents(flat: str) -> list[re.Match]:
    """The publication formulas of the gazette's own Acts: an Act of Parliament
    republished for information is not one."""
    return [a for a in ASSENT.finditer(flat)
            if MONTHS.get(a[2].lower()) and not PARLIAMENT.search(flat[max(0, a.start() - PARLIAMENT_WINDOW):a.start()])]


def own_number(text: str, year: str) -> re.Match | None:
    """The Act's own number in text: of its assent year or the next (an Act
    assented to in December is often numbered in the new year), not a Bill's
    or a Central Act's."""
    numbers = [n for n in NUMBER.finditer(text) if not NOT_OWN.search(n["before"]) and act_number(n["number"])]
    return next((n for y in (year, str(int(year) + 1)) for n in numbers if n["year"] == y), None)


def clean_title(raw: str | None) -> str | None:
    short = " ".join(f"The {raw}".split()) if raw else None
    if short and (short.count("(") != short.count(")") or re.search(r"short\s+title", short, re.IGNORECASE)):
        return None  # a margin note or OCR noise interleaved
    return short


def parse(text: str) -> dict:
    """{"kind": "act", number, year, title, enacted} for a gazette publishing
    one enacted Act; else {"kind": "not_an_act" | "multiple" | "no_number"}."""
    flat, _ = flatten(text)
    head = flat[:HEADER_CHARS]
    found = assents(head)
    assent = found[0] if found else None
    if not assent or ORDINANCE.search(head[:assent.start()]):
        return {"kind": "not_an_act"}
    year = assent[3]
    titles = {" ".join(t.split()).rstrip(",. ").lower() for t in SHORT_TITLE.findall(flat)}
    if len(titles) > 1:
        return {"kind": "multiple"}
    number = own_number(head, year)
    if number is None:
        return {"kind": "no_number"}
    title = SHORT_TITLE.search(flat)
    return {"kind": "act", "number": str(act_number(number["number"])), "year": number["year"],
            "title": clean_title(title[1] if title else None),
            "enacted": iso_date(year, MONTHS[assent[2].lower()], assent[1])}


def formula_start(flat: str, assent: re.Match, floor: int) -> int:
    """Where the publication formula of an assent begins ("The following Act
    of ... received the assent"), not before floor."""
    lead = max(floor, assent.start() - FORMULA_LEAD)
    starts = [m.start() for m in FOLLOWING.finditer(flat, lead, assent.start())]
    return starts[-1] if starts else assent.start()


def parse_all(text: str) -> list[dict]:
    """Every enacted Act a gazette publishes, each as parse() gives one plus
    its span (start, end) in text. A gazette of several Acts is cut at each
    Act's header, the last publication formula or own Act number before its
    short title and after the previous Act's; an Act without a number there is
    left out."""
    single = parse(text)
    if single["kind"] == "act":
        return [{**single, "start": 0, "end": len(text or "")}]
    if single["kind"] != "multiple":
        return []
    flat, index = flatten(text)
    formulas = assents(flat)
    if not formulas or ORDINANCE.search(flat[:formulas[0].start()]):
        return []
    titles, seen = [], set()
    for t in SHORT_TITLE.finditer(flat):
        key = " ".join(t[1].split()).rstrip(",. ").lower()
        if key not in seen and t.start() > formulas[0].start():
            seen.add(key)
            titles.append(t)
    heads = []
    for k, title in enumerate(titles):
        floor = titles[k - 1].end() if k else formulas[0].start()
        formula = next((a for a in reversed(formulas) if floor <= a.start() < title.start()), None)
        assent = formula or next((a for a in reversed(formulas) if a.start() < title.start()), None)
        window = flat[floor:title.start()]
        numbers = [n for n in NUMBER.finditer(window) if not NOT_OWN.search(n["before"]) and act_number(n["number"])]
        mine = [n for y in (assent[3], str(int(assent[3]) + 1)) for n in numbers if n["year"] == y]
        start = formula_start(flat, formula, floor) if formula else (floor + min(n.start("number") for n in mine) - 24 if mine else None)
        heads.append((max(start, floor) if start is not None else None, title, assent, mine[0] if mine else None))
    acts = []
    for k, (start, title, assent, number) in enumerate(heads):
        if start is None or number is None:
            continue
        nxt = next((h[0] for h in heads[k + 1:] if h[0] is not None), len(flat))
        acts.append({"kind": "act", "number": str(act_number(number["number"])), "year": number["year"],
                     "title": clean_title(title[1]),
                     "enacted": iso_date(assent[3], MONTHS[assent[2].lower()], assent[1]),
                     "start": index[start] if k else 0, "end": index[nxt] if nxt < len(flat) else len(text)})
    return acts


def act_text(text: str, year: str, number: str) -> str:
    """The part of a gazette's text that is Act number/year, as parse_all
    spans it (the span its document text is cut to: a gazette may publish
    several Acts, or other matter before its one Act); the whole text when
    parse_all does not find it."""
    for act in parse_all(text):
        if (act["year"], act["number"]) == (str(year), str(number).lstrip("0") or "0"):
            return text[act["start"]:act["end"]]
    return text
