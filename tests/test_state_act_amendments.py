"""state_act_amendments (v0.9.0): which State Act amends or repeals which."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from enrich import state_act_amendments as stage  # noqa: E402


def work(work_id: str, title: str, year: int, long_title: str | None = None, code: str = "IN-HR") -> dict:
    return {"work_id": work_id, "jurisdiction": code, "title": title, "act_year": year, "long_title": long_title,
            "enactment_date": f"{year}-01-01"}


WORKS = [
    work("in-hr/act/1973/24", "The Haryana Municipal Act, 1973", 1973),
    work("in-hr/act/1994/16", "The Haryana Municipal Act, 1994", 1994),
    work("in-hr/act/2025/3", "The Haryana Municipal (Amendment) Act, 2025", 2025,
         "An Act further to amend the Haryana Municipal Act, 1973."),
    work("in-hr/act/1990/5", "The Haryana Lotteries (Repeal) Act, 1990", 1990),
    work("in-hr/act/1980/2", "The Haryana Lotteries Act, 1980", 1980),
    work("in-hr/act/2020/9", "The Industrial Disputes (Haryana Amendment) Act, 2020", 2020),
    work("in-hr/act/2021/1", "The Haryana Municipal (Second Amendment) Act, 2021", 2021),
    work("in-hr/act/2022/4", "The Haryana Forgotten (Amendment) Act, 2022", 2022),
]
ACTS = [{"act_id": "A1947-14", "title": "THE INDUSTRIAL DISPUTES ACT, 1947"}]


def rows() -> dict[str, dict]:
    built = stage.build({stage.state_acts_stage.FILE: WORKS, stage.ACTS: ACTS})
    return {r["amending_work_id"]: r for r in built}


def test_a_long_title_citation_resolves_by_name_and_year() -> None:
    r = rows()["in-hr/act/2025/3"]
    assert (r["id"], r["operation"], r["amended_citation"], r["amended_work_id"], r["resolved_by"]) == (
        "in-hr/act/2025/3:am:1", "amendment", "Haryana Municipal Act, 1973", "in-hr/act/1973/24", "long_title")


def test_a_title_resolves_to_the_only_earlier_work_of_its_name() -> None:
    repeal = rows()["in-hr/act/1990/5"]
    assert (repeal["operation"], repeal["amended_work_id"], repeal["resolved_by"]) == (
        "repeal", "in-hr/act/1980/2", "title")
    # Two Haryana Municipal Acts precede 2021: ambiguous, left unresolved with the citation kept.
    ambiguous = rows()["in-hr/act/2021/1"]
    assert (ambiguous["amended_citation"], ambiguous["amended_work_id"], ambiguous["resolved_by"]) == (
        "Haryana Municipal Act", None, None)


def test_a_state_amendment_of_a_central_act_resolves_to_the_central_act() -> None:
    r = rows()["in-hr/act/2020/9"]
    assert (r["amended_work_id"], r["amended_act_id"]) == (None, "A1947-14")
    assert rows()["in-hr/act/2022/4"]["amended_act_id"] is None
