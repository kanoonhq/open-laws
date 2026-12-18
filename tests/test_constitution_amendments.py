"""constitution_amendment_events (v0.9.0): amending footnotes parsed from the
Constitution's article texts."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from enrich import constitution_amendments as stage  # noqa: E402

WORK = stage.CONSTITUTION


def article(slug: str | None, text: str, ordinal: int = 1, unit: str = "section") -> dict:
    return {"work_id": WORK, "slug": slug, "structural_unit": unit, "ordinal": ordinal, "full_text": text}


def test_ordinals_parse_with_and_without_hyphens() -> None:
    assert stage.ordinal_number("One Hundred and Sixth") == 106
    assert stage.ordinal_number("Forty-fourth") == 44
    assert stage.ordinal_number("Fortyfourth") == 44
    assert stage.ordinal_number("Hundredth") == 100
    assert stage.ordinal_number("First") == 1
    assert stage.ordinal_number("Two Hundredth") is None  # beyond the edition
    assert stage.ordinal_number("Fiftysecondish") is None


def test_numbered_footnotes_ibid_and_their_markers() -> None:
    text = ("1[31A. Saving of laws.— 2[(1) Notwithstanding ...] "
            "1. Ins. by the Constitution (Forty-fourth Amendment) Act, 1978, s. 4 (w.e.f. 20-6-1979). "
            "2. Subs. by s. 5, ibid. (w.e.f. 20-6-1979). "
            "3. Ins. by the Constitution (First Amendment) Act, 1951, s. 4, (with retrospective effect).")
    rows = stage.build({stage.sections_stage.FILE: [article("31a", text)]})
    assert [(r["id"], r["operation"], r["amendment_number"], r["amending_section"], r["wef_date"],
             r["is_retrospective"], r["provisions_affected"]) for r in rows] == [
        ("constitution:ev:44:31a:fn1", "insertion", 44, "4", "1979-06-20", None, ["31a"]),
        ("constitution:ev:44:31a:fn2", "substitution", 44, "5", "1979-06-20", None, ["31a"]),
        ("constitution:ev:1:31a:fn3", "insertion", 1, "4", None, True, []),  # no 3[ marker in this article
    ]


def test_a_further_citation_inside_a_footnote_is_its_own_row() -> None:
    text = ("1. Subs. by the Constitution (One Hundred and Fourth Amendment) Act, 2019, s. 2, for "
            "“seventy years” (w.e.f. 25-1-2020). The words “seventy years” subs. for “sixty years” by the "
            "Constitution (Ninety-fifth Amendment) Act, 2009, s.2 (w.e.f. 25-1-2010).")
    rows = stage.build({stage.sections_stage.FILE: [article("334", text)]})
    assert [(r["amendment_number"], r["footnote_number"], r["wef_date"]) for r in rows] == [
        (104, 1, None), (95, None, "2010-01-25")]


def test_a_mention_that_is_not_an_amendment_is_skipped_and_the_preamble_has_a_host() -> None:
    mention = "1. Short title.—This Act may be called the Constitution (One Hundredth Amendment) Act, 2015."
    preamble = "1. Subs. by the Constitution (Forty-second Amendment) Act, 1976, s.2, for 1[SOVEREIGN"
    rows = stage.build({stage.sections_stage.FILE: [article("100", mention, 2),
                                                    article(None, preamble, 1, "preamble")]})
    assert [(r["id"], r["provisions_affected"]) for r in rows] == [("constitution:ev:42:preamble:fn1", ["preamble"])]
