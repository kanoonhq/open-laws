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
