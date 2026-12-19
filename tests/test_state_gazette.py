"""enrich/state_gazette.py and the state_acts stage's gazette works (v0.9.0):
State Acts read from State Gazette text."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from enrich import GAZETTE_RECORDS, MIRROR_TEXTS, state_gazette  # noqa: E402
from enrich import jurisdictions as jurisdictions_stage  # noqa: E402
from enrich.state_acts import gazette_groups  # noqa: E402

HARYANA = ("HARYANA GOVERNMENT LAW AND LEGISLATIVE DEPARTMENT Notification The 9th April, 2025 No. Leg. 11/2025.- "
           "The following Act of the Legislature of the State of Haryana received the assent of the Governor of "
           "Haryana on the 4th April, 2025, and is hereby published for general information:- HARYANA ACT NO. 10 "
           "OF 2025 THE HARYANA REGISTRATION AND REGULATION OF TRAVEL AGENTS ACT, 2025 AN ACT to provide for ... "
           "under the Motor Vehicles Act, 1988 (Central Act 59 of 1988). Be it enacted by the Legislature of the "
           "State of Haryana ... 1. This Act may be called the Haryana Registration and Regulation of Travel "
           "Agents Act, 2025.")
MAHARASHTRA = ("MAHARASHTRA ACT No. XL OF 2025. (First published, after having received the assent of the Governor "
               "in the Maharashtra Government Gazette, on the 30th July 2025). An Act to amend the Maharashtra "
               "Settlement of Arrears Act, 2023 (Mah. Act No. XI of 2023). 1. This Act may be called the "
               "Maharashtra Settlement of Arrears (Amendment) Act, 2025.")
BILL = ("L. A. BILL No. LXV OF 2026. A BILL further to amend the Maharashtra Land Revenue Code, 1966. BE it enacted "
        "by the Maharashtra Legislature ... 1. This Act may be called the Maharashtra Land Revenue Code (Fourth "
        "Amendment) Act, 2026.")
NOTIFICATION = ("NOTIFICATION In exercise of the powers conferred by sub-section (3) of Section 1 of the Andhra Pradesh "
                "Lokayukta (Amendment) Act, 2024 (Andhra Pradesh Act No. 16 of 2024), the Government hereby appoint "
                "the 3rd December 2024 as the date on which the provisions of the said Act shall come into force.")
TWO_ACTS = ("The following Acts received the assent of the Governor on the 4th April, 2024: Act No. 34 of 2024 ... "
            "1. This Act may be called the Tamil Nadu Land Reforms (Amendment) Act, 2024. Act No. 35 of 2024 ... "
            "1. This Act may be called the Tamil Nadu Panchayats (Amendment) Act, 2024.")


def test_an_enacted_act_gives_its_number_title_and_assent_date() -> None:
    assert state_gazette.parse(HARYANA) == {
        "kind": "act", "number": "10", "year": "2025",
        "title": "The Haryana Registration and Regulation of Travel Agents Act, 2025", "enacted": "2025-04-04"}


def test_roman_numbers_are_read_and_older_acts_cited_are_not_the_act() -> None:
    act = state_gazette.parse(MAHARASHTRA)
    assert (act["kind"], act["number"], act["year"], act["enacted"]) == ("act", "40", "2025", "2025-07-30")


def test_bills_notifications_and_multi_act_gazettes_are_not_one_act() -> None:
    assert state_gazette.parse(BILL)["kind"] == "not_an_act"
    assert state_gazette.parse(NOTIFICATION)["kind"] == "not_an_act"
    assert state_gazette.parse(TWO_ACTS)["kind"] == "multiple"


def test_gazette_acts_join_unless_the_mirror_or_an_earlier_gazette_has_them() -> None:
    def line(sha: str, date: str) -> dict:
        return {"source": "state_gazette", "jurisdiction": "IN-HR", "sha256": sha, "date": date,
                "title": "subject", "pdf_url": f"https://archive.org/download/x/{sha}.pdf",
                "listing_url": "https://archive.org/details/x"}
    tables = {GAZETTE_RECORDS: [line("b" * 64, "2025-04-10"), line("a" * 64, "2025-04-09"),
                                {**line("c" * 64, "2025-01-01"), "source": "prs"}],
              MIRROR_TEXTS: [{"sha256": "a" * 64, "text": HARYANA}, {"sha256": "b" * 64, "text": HARYANA},
                             {"sha256": "c" * 64, "text": HARYANA}],
              jurisdictions_stage.FILE: [{"code": "IN-HR", "name": "Haryana"}]}
    groups = gazette_groups(tables, [])
    assert list(groups) == [("IN-HR", "act", "2025", "10")]
    record = groups[("IN-HR", "act", "2025", "10")][0]
    assert record["gcs_link"] == f"pdfs/{'a' * 64}.pdf"  # the earliest gazette
    assert record["metadata"]["Location"] == "Haryana"
    assert gazette_groups(tables, [("IN-HR", "act", "2025", "010")]) == {}


def test_kannada_ocr_of_the_act_number_and_a_quote_after_the_day() -> None:
    from enrich import state_gazette as sg

    text = ("KARNATAKA ACT ೫೦.5೦ OF 2025 (First Published in the Karnataka Gazette Extra-ordinary on the 9th day of "
            "September, 2025) THE SARVAJNA KSHETRA DEVELOPMENT AUTHORITY (AMENDMENT) ACT, 2025 (Received the assent of"
            " the Governor on the 9\" day of September, 2025) An Act further to amend ... 1. (1) This Act may be called"
            " the Sarvajna Kshetra Development Authority (Amendment) Act, 2025.")
    got = sg.parse(text)
    assert (got["kind"], got["number"], got["year"], got["enacted"]) == ("act", "50", "2025", "2025-09-09")


HARYANA_TWO = ("The following Act of the Legislature of the State of Haryana received the assent of the Governor of "
               "Haryana on the 8th September, 2015 and is hereby published for general information:- HARYANA ACT NO . 13"
               " OF 2015 THE HARYANA LOKAYUKTA (AMENDMENT) ACT, 2015 AN ACT further to amend the Haryana Lokayukta Act,"
               " 2002 (Haryana Act No. 1 of 2003).\n1. This Act may be called the Haryana Lokayukta (Amendment) Act, "
               "2015.\n2. In section 3 of the principal Act, for the word \"five\", the word \"six\" shall be "
               "substituted.\nThe following Act of the Legislature of the State of Haryana received the assent of the "
               "Governor of Haryana on the 21st December, 2015 and is hereby published for general information:- "
               "HARYANA ACT NO. 1 OF 2016 THE HARYANA MUNICIPAL (AMENDMENT) ACT, 2015 AN ACT further to amend.\n1. This "
               "Act may be called the Haryana Municipal (Amendment) Act, 2015.\n2. Section 9 shall be omitted.")
REPUBLISHED = ("LAW DEPARTMENT NOTIFICATION The following Act of Parliament published in the Gazette of India, "
               "Extraordinary is hereby republished for general information. The Bill as passed by the Houses of "
               "Parliament received the assent of the President on the 18th day of September, 2013. THE PROHIBITION OF "
               "EMPLOYMENT AS MANUAL SCAVENGERS ACT, 2013 (No. 25 of 2013) 1. This Act may be called the Prohibition of "
               "Employment as Manual Scavengers Act, 2013.")
SIKKIM = ("LEGISLATIVE AND PARLIAMENTARY AFFAIRS DEPARTMENT NOTIFICATION The following Act of the Sikkim Legislative "
          "Assembly having received the assent of the Governor on 7th day of September, 2005 is hereby published for "
          "general information:- THE SIKKIM GAMES (AMENDMENT) ACT, 2005 (Act: No. 13 of 2005) AN ACT to amend ... 1. "
          "This Act may be called the Sikkim Games (Amendment) Act, 2005.")


def test_a_gazette_of_several_acts_gives_each_act_and_its_own_text() -> None:
    acts = state_gazette.parse_all(HARYANA_TWO)
    assert [(a["number"], a["year"], a["enacted"]) for a in acts] == [("13", "2015", "2015-09-08"),
                                                                      ("1", "2016", "2015-12-21")]
    first, second = (HARYANA_TWO[a["start"]:a["end"]] for a in acts)
    assert "Lokayukta" in first and "Municipal" not in first
    assert second.startswith("The following Act") and "Section 9 shall be omitted" in second
    assert state_gazette.act_text(HARYANA_TWO, "2016", "1") == second
    assert state_gazette.act_text(HARYANA, "2025", "10") == HARYANA  # a gazette of one Act: all of it


def test_the_one_numbered_act_of_a_gazette_is_cut_where_its_document_is() -> None:
    gazette = HARYANA_TWO.replace("HARYANA ACT NO. 1 OF 2016", "")  # the second Act has lost its number
    (act,) = state_gazette.parse_all(gazette)
    assert act["end"] < len(gazette)
    assert state_gazette.act_text(gazette, "2015", "13") == gazette[act["start"]:act["end"]]


def test_republished_acts_of_parliament_are_not_state_acts_but_parliamentary_affairs_is_no_bar() -> None:
    assert state_gazette.parse(REPUBLISHED)["kind"] == "not_an_act"
    assert state_gazette.parse_all(REPUBLISHED) == []
    got = state_gazette.parse(SIKKIM)  # "Act: No. 13" read; the department's name is not a republication
    assert (got["kind"], got["number"], got["year"]) == ("act", "13", "2005")


def test_each_act_of_a_multi_act_gazette_is_a_work_with_its_text_span() -> None:
    line = {"source": "state_gazette", "jurisdiction": "IN-HR", "sha256": "d" * 64, "date": "2016-01-04",
            "title": "subject", "pdf_url": "https://archive.org/download/x/d.pdf",
            "listing_url": "https://archive.org/details/x"}
    tables = {GAZETTE_RECORDS: [line], MIRROR_TEXTS: [{"sha256": "d" * 64, "text": HARYANA_TWO}],
              jurisdictions_stage.FILE: [{"code": "IN-HR", "name": "Haryana"}]}
    groups = gazette_groups(tables, [])
    assert sorted(groups) == [("IN-HR", "act", "2015", "13"), ("IN-HR", "act", "2016", "1")]
    spans = [groups[k][0]["text_span"] for k in sorted(groups)]
    assert spans[0][0] == 0 and spans[0][1] == spans[1][0] and spans[1][1] == len(HARYANA_TWO)
    assert len({groups[k][0]["id"] for k in groups}) == 2
