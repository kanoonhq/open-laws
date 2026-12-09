"""
Section segmentation of a machine-extracted State Act text (spec #20, ticket #23).

The text is whitespace-normalised (every run of whitespace, line breaks and
form feeds included, becomes one space) and cut at section heads; nothing is
rewritten: the segments are consecutive slices of the normalised text that
tile it, apart only by the one space at a cut (a head run into a line, as in
"as follows:1.", is cut without one).

- A section head is a line starting "N." or "NA." (N up to 3 digits; an
  optional amendment-bracket prefix such as "2[" is allowed; "I." or "l." is
  read as the OCR of "1."), or a "1." run into the enacting formula ("... as
  follows:1. (1) This Act ..."), where gazette layouts often put it.
- The chain is the longest run of heads from a "1." in which each head is the
  next section after the previous one, or the previous one with the next
  letter suffix (4 -> 4A -> 4B -> 5). Up to MAX_MISSING_HEADS numbers may be
  skipped (heads the OCR lost; their text stays in the section before), and
  no section may be shorter than MIN_SECTION_CHARS, counting skipped ones (so
  a table of contents or a numbered list in a Schedule does not form the
  chain). A Schedule item numbered on from the last section can still extend
  the chain: Schedule titles are no barrier, since amending Acts quote them and
  gazette reading order can put a Schedule page before later sections. Among chains of
  equal length the earliest wins.
- The chain must start at section 1, have at least MIN_SECTIONS sections and
  cover at least MIN_COVERAGE of the characters from the first head on;
  otherwise the document is unsegmented: one "document" segment.
- Text before section 1 is a "preamble" segment.
- A section's heading is the marginal note on its head line ("1. Short
  title.—(1) ..."), when there is one; it stays in the text too.

segment() is memoised: the documents stage (segmentation, section_count) and
the sections stage (the rows) segment each text once between them.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass

MAX_MISSING_HEADS = 2
MIN_SECTION_CHARS = 50
MIN_SECTIONS = 2
MIN_COVERAGE = 0.6

DIGITS = "0-9०-९"  # ASCII and Devanagari digits
HEAD = re.compile(rf"(?:[{DIGITS}]{{0,2}}\[)?([{DIGITS}]{{1,3}}|[Il](?=\s*\.(?:\s|$)))([A-Z]{{0,2}})\s*\.(?![{DIGITS}])")
ENACTING_FORMULA_HEAD = re.compile(rf"as follows\s*[:;.,]?\s*[-—–]*\s*([1१])()\s*\.(?![{DIGITS}])", re.IGNORECASE)
# A marginal note on the head line: a short phrase ending in "." or "।" (or ":") before a dash.
HEADING = re.compile(r"\s*([^\s(\[—–-][^—–]{0,198}?[.।:])\s*(?:—|–|-{1,2})")


@dataclass(frozen=True)
class Segment:
    unit: str  # "preamble", "section" or "document"
    number: str | None  # the section number, e.g. "4A" (ASCII digits); None for preamble/document
    heading: str | None
    text: str


@dataclass(frozen=True)
class Head:
    offset: int  # in the normalised text
    number: int
    suffix: str
    heading: str | None


def normalise(text: str) -> str:
    return " ".join(text.split())


def find_heads(text: str) -> tuple[list[Head], int]:
    """Candidate section heads in reading order, with offsets into the
    normalised text, and the normalised text's length."""
    heads, offset = [], 0
    for raw in text.splitlines():
        line = normalise(raw)
        if not line:
            continue
        match = HEAD.match(line) or ENACTING_FORMULA_HEAD.search(line)
        if match:
            number = 1 if match[1] in "Il" else int(match[1])
            note = HEADING.match(line, match.end())
            heads.append(Head(offset + match.start(1) if match.re is ENACTING_FORMULA_HEAD else offset,
                              number, match[2], note[1] if note else None))
        offset += len(line) + 1
    return heads, max(offset - 1, 0)


def follows(prev: Head, head: Head) -> bool:
    """head may come next after prev in a chain: the next section, or the
    next letter suffix, after at least MIN_SECTION_CHARS of text per section
    (the missing ones' included)."""
    if not head.suffix:
        sections = head.number - prev.number
        return 0 < sections <= 1 + MAX_MISSING_HEADS and head.offset - prev.offset >= sections * MIN_SECTION_CHARS
    if head.number != prev.number or head.offset - prev.offset < MIN_SECTION_CHARS:
        return False
    a, b = prev.suffix, head.suffix
    return b == a + "A" or (len(a) == len(b) and a[:-1] == b[:-1] and ord(b[-1]) == ord(a[-1]) + 1)


def longest_chain(heads: list[Head]) -> list[Head]:
    """The longest chain from a "1." (earliest on ties)."""
    length = [0] * len(heads)
    back: list[int | None] = [None] * len(heads)
    top = None
    for i, head in enumerate(heads):
        if head.number == 1 and not head.suffix:
            length[i] = 1
        else:
            for j in range(i - 1, -1, -1):  # the nearest predecessor on ties
                if length[j] and length[j] + 1 > length[i] and follows(heads[j], head):
                    length[i], back[i] = length[j] + 1, j
        if length[i] and (top is None or length[i] > length[top]):
            top = i
    chain = []
    while top is not None:
        chain.append(heads[top])
        top = back[top]
    return chain[::-1]


@functools.cache
def segment(text: str) -> tuple[Segment, ...]:
    """The document's segments in reading order: a preamble (if any text
    precedes section 1) and its sections, or one document segment."""
    normalised = normalise(text)
    heads, end = find_heads(text)
    chain = longest_chain(heads)
    if len(chain) < MIN_SECTIONS or (end - chain[0].offset) < MIN_COVERAGE * (end - heads[0].offset):
        return (Segment("document", None, None, normalised),)
    segments = []
    if preamble := normalised[:chain[0].offset].strip():
        segments.append(Segment("preamble", None, None, preamble))
    for head, after in zip(chain, [*chain[1:], None], strict=True):
        body = normalised[head.offset:after.offset if after else len(normalised)].strip()
        segments.append(Segment("section", f"{head.number}{head.suffix}", head.heading, body))
    return tuple(segments)
