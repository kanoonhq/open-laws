"""The State Act segmenter (enrich/segment.py, ticket #23) on the gazette
layouts seen in the real mirror texts: margin notes on lines of their own,
OCR'd heads, tables of contents, numbered Schedules and lost heads."""

from __future__ import annotations

import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from enrich.segment import segment  # noqa: E402

BODY = "words of the section that run on long enough to be a real section of the Act"


def outline(text: str) -> list[tuple[str, str | None]]:
    return [(s.unit, s.number) for s in segment(text)]


def test_margin_notes_on_their_own_lines_and_an_ocr_head_for_section_1() -> None:
    text = (f"THE APPROPRIATION ACT, 2008\nShort title.\n\nI.\n\nThis Act may be called the Appropriation Act, "
            f"2008, {BODY}.\nIssue of\nRs. 2,825.\n\n2.\n\nFrom and out of the Consolidated Fund, {BODY}.\n"
            f"Appropriation.\n\n3. The sums authorised to be paid, {BODY}.\n")
    assert outline(text) == [("preamble", None), ("section", "1"), ("section", "2"), ("section", "3")]
    assert segment(text)[0].text == "THE APPROPRIATION ACT, 2008 Short title."


def test_a_table_of_contents_stays_in_the_preamble() -> None:
    text = ("THE PORTS ACT\nCONTENTS\n1. Short title.\n2. Definitions.\n3. Fees.\n"
            f"An Act for ports.\n1. Short title.—{BODY}.\n2. Definitions.—{BODY}.\n3. Fees.—{BODY}.\n")
    segments = segment(text)
    assert outline(text) == [("preamble", None), ("section", "1"), ("section", "2"), ("section", "3")]
    assert segments[0].text.endswith("3. Fees. An Act for ports.")
    assert [s.heading for s in segments[1:]] == ["Short title.", "Definitions.", "Fees."]


def test_a_longer_numbered_schedule_does_not_outrun_a_short_act() -> None:
    sections = "".join(f"{n}. Heading {n}.—{BODY}.\n" for n in range(1, 4))
    schedule = "".join(f"{n}. The Borough of Place {n}.\n" for n in range(1, 9))
    text = f"THE BOROUGHS ACT\n{sections}THE SCHEDULE\n{schedule}"
    segments = segment(text)
    # The Schedule's short items form no chain of their own. Its item 4, numbered on from
    # the last section, is indistinguishable from a section 4: a known limit, text kept.
    assert outline(text) == [("preamble", None), *[("section", str(n)) for n in range(1, 5)]]
    assert segments[0].text == "THE BOROUGHS ACT"
    assert segments[-1].text.startswith("4. The Borough of Place 4.")
    assert segments[-1].text.endswith("8. The Borough of Place 8.")


def test_a_head_lost_by_the_ocr_leaves_its_text_in_the_section_before() -> None:
    text = f"1. Short title.—{BODY}.\n2. Definitions.—{BODY}.\nB. Fees.—{BODY}.\n4. Repeal.—{BODY}.\n"
    segments = segment(text)
    assert outline(text) == [("section", "1"), ("section", "2"), ("section", "4")]
    assert "B. Fees.—" in segments[1].text


def test_devanagari_section_numbers() -> None:
    text = f"अधिनियम\n१. संक्षिप्त नाम।—{BODY}।\n२. परिभाषाएं।—{BODY}।\n"
    assert [(s.number, s.heading) for s in segment(text)[1:]] == [("1", "संक्षिप्त नाम।"), ("2", "परिभाषाएं।")]


def test_unreliable_chains_leave_the_document_whole() -> None:
    no_section_1 = f"2. Definitions.—{BODY}.\n3. Fees.—{BODY}.\n"
    one_section = f"1. Short title.—{BODY}.\n"
    # Section 1 starts after most of the text from the first head: under 60% coverage.
    late_chain = f"5. A stray head.\n{BODY * 8}\n1. Short title.—{BODY}.\n2. Fees.—{BODY}.\n"
    for text in (no_section_1, one_section, late_chain, ""):
        assert outline(text) == [("document", None)], text
