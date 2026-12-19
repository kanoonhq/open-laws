"""amendment_clauses, work_section_versions and central_act_index (v0.9.0): the
time layer of State and Central supplement Acts, from their amending Acts."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from enrich import amendment_clauses as clauses_stage  # noqa: E402
from enrich import central_act_index as index_stage  # noqa: E402
from enrich import state_act_amendments as amendments_stage  # noqa: E402
from enrich import work_section_versions as versions_stage  # noqa: E402
from enrich.clauses import commencement, parse_clause  # noqa: E402


def test_clauses_name_their_section_operation_and_whole_section_text() -> None:
    c = parse_clause('2. In the principal Act, for section 46, the following section shall be substituted, namely :- '
                     '"Qualification for Councillorship. 46. A person shall not be qualified')
    assert (c.target_section, c.operation, c.whole, c.new_section) == ("46", "substitution", True, "46")
    assert c.new_text.startswith("Qualification for Councillorship. 46.")
    c = parse_clause("3. After section 2A of the principal Act. the follow ing section shall be inserted , namely:- "
                     'Promotion of innovation . "2B. Notwithstanding anything')
    assert (c.target_section, c.operation, c.whole, c.new_section) == ("2A", "insertion", True, "2B")
    c = parse_clause("5. Section 7 of the principal Act shall be omitted.")
    assert (c.target_section, c.operation, c.whole) == ("7", "omission", True)
    # OCR splits words; "sub-section" is not a section; several kinds of change make an amendment.
    c = parse_clause("In sub-section (2) of section 12A of the principal Act, for the words \"X\", the words \"Y\" "
                     "shall be subst ituted; and clause (b) shall be omitted")
    assert (c.target_section, c.operation, c.whole) == ("12A", "amendment", False)
    c = parse_clause("4. In section 5 of the Bihar Municipal Act, 2007, for clause (a), the following shall be "
                     "substituted, registered under the Companies Act, 1956")
    assert (c.cited_name, c.cited_year) == ("Bihar Municipal Act", 2007)


def test_commencement_clauses() -> None:
    assert commencement("(2) It shall come into force at once.") == ("at_once", None)
    assert commencement("(2) It shall be deemed to have come into force on the 1st day of April, 2020.") == (
        "date", "2020-04-01")
    assert commencement("(2) It shall be deemed to have come into force on January 8, 1999.") == ("date", "1999-01-08")
    assert commencement("(2) It shall come into force on such date as the State Government may, by notification,"
                        " appoint.") == ("notified", None)
    assert commencement("1. This Act may be called the X (Amendment) Act, 2001.") == ("no_clause", None)


def work(work_id: str, title: str, year: int, date: str, long_title: str | None = None) -> dict:
    return {"work_id": work_id, "jurisdiction": "IN-AS", "title": title, "act_year": year, "long_title": long_title,
            "enactment_date": date}


def section(work_id: str, n: int, number: str | None, text: str) -> dict:
    return {"work_id": work_id, "section_number": number, "heading": None, "full_text": text, "ordinal": n}


PRINCIPAL = "in-as/act/1973/1"
WORKS = [
    work(PRINCIPAL, "The Guwahati Municipal Corporation Act, 1973", 1973, "1973-03-01"),
    work("in-as/act/2004/2", "The Guwahati Municipal Corporation (Amendment) Act, 2003", 2004, "2004-03-05",
         "An Act further to amend the Guwahati Municipal Corporation Act, 1973."),
    work("in-as/act/2010/7", "The Guwahati Municipal Corporation (Amendment) Act, 2010", 2010, "2010-06-01"),
    work("in-as/act/2020/1", "The Guwahati Municipal Corporation (Repeal) Act, 2020", 2020, "2020-02-02"),
]
SECTIONS = [
    section(PRINCIPAL, 0, "1", "1. Short title. This Act may be called the Guwahati Municipal Corporation Act."),
    section(PRINCIPAL, 1, "46", "46. Qualification. A person shall be qualified if ..."),
    section(PRINCIPAL, 2, "47", "47. Disqualification. A person shall be disqualified if ..."),
    section("in-as/act/2004/2", 0, "1", "1. (1) This Act may be called the Guwahati Municipal Corporation "
            "(Amendment) Act, 2003. (2) It shall come into force at once."),
    section("in-as/act/2004/2", 1, "2", '2. In the principal Act, for section 46, the following section shall be '
            'substituted, namely :- "46. Qualification for Councillorship. A person shall not be qualified unless"'),
    section("in-as/act/2010/7", 0, "1", "1. (2) It shall come into force on such date as the State Government may, "
            "by notification, appoint."),
    section("in-as/act/2010/7", 1, "2", '2. In section 46 of the principal Act, for the words "qualified", the words '
            '"eligible" shall be substituted.'),
]


def tables() -> dict:
    t = {clauses_stage.state_acts_stage.FILE: WORKS, clauses_stage.state_act_sections_stage.FILE: SECTIONS}
    t[amendments_stage.FILE] = amendments_stage.build({**t, amendments_stage.ACTS: []})
    t[clauses_stage.FILE] = clauses_stage.build(t)
    return t


def test_clauses_resolve_to_the_principal_act_with_their_commencement() -> None:
    rows = {r["id"]: r for r in tables()[clauses_stage.FILE]}
    first = rows["in-as/act/2004/2:cl:1"]
    assert (first["target_work_id"], first["target_section"], first["operation"], first["whole_section"],
            first["commencement_basis"], first["effective_date"]) == (
        PRINCIPAL, "46", "substitution", True, "at_once", "2004-03-05")
    # The 2010 Act cites no Act in its clause nor long title: its title names the principal Act.
    later = rows["in-as/act/2010/7:cl:1"]
    assert (later["target_work_id"], later["commencement_basis"], later["effective_date"]) == (
        PRINCIPAL, "notified", None)


def test_section_versions_follow_the_amending_acts_without_guessing_wording() -> None:
    t = tables()
    versions = {r["id"]: r for r in versions_stage.build(t)}
    v1, v2, v3, v4 = (versions[f"{PRINCIPAL}:46:v{n}"] for n in (1, 2, 3, 4))
    assert (v1["text_status"], v1["valid_from"], v1["valid_to"]) == ("as_enacted", "1973-03-01", "2004-03-05")
    assert (v2["text_status"], v2["full_text"][:15], v2["valid_from"]) == ("substituted", "46. Qualificati",
                                                                          "2004-03-05")
    # Commencement left to a notification: no valid_from, but not before the Act's enactment.
    assert (v3["text_status"], v3["full_text"], v3["valid_from"], v3["earliest_from"], v3["last_text_version"],
            v3["clauses_since_text"]) == ("amended_not_reconstructed", None, None, "2010-06-01", 2,
                                          ["in-as/act/2010/7:cl:1"])
    assert (v4["status"], v4["valid_from"]) == ("repealed", "2020-02-02")
    untouched = [r for r in versions.values() if r["section_key"] == "47"]
    assert [(r["text_status"], r["valid_to"]) for r in untouched] == [("as_enacted", "2020-02-02"),
                                                                       ("repealed", None)]


def test_central_act_index_lists_missing_numbers() -> None:
    rows = index_stage.build({
        index_stage.ACTS: [{"act_id": "A2025-1", "work_id": "in-central/act/2025/1", "title": "A"}],
        index_stage.central_supplement_stage.FILE: [
            {"doc_type": "act", "act_year": 2025, "act_number": "3", "work_id": "in-central/act/2025/3", "title": "C"}],
    })
    assert [(r["id"], r["status"]) for r in rows] == [("A2025-1", "present"), ("A2025-2", "missing"),
                                                      ("A2025-3", "present")]
    assert index_stage.coverage(rows)["central_act_index"]["missing_by_year"] == {"2025": [2]}


def test_commencement_notifications_are_parsed_and_date_notified_amendments() -> None:
    from enrich import commencements

    text = ("NOTIFICATION New Delhi, the 7th April, 1995 S. O. 344 (E).- In exercise of the powers conferred by "
            "Sub- Section ( 2 ) of Section 1 of the Wild Life ( Protection ) Amendment Act , 1991 (44 of 1991) the "
            "Central Government hereby appoints the twentieth day of April, 1995 as the date on which the provisions"
            " of sections 2 to 4 and 9A of the said Act shall come into force . Also the Central Government appoints"
            " the 1st day of May, 1995 as the date on which all the provisions of the said Act except section 7 shall"
            " come into force in the State of Punjab.")
    first, second = commencements.appointments(text, "1995-04-07")
    assert (first["act_citation"], first["commencement_date"], first["whole_act"], first["sections"]) == (
        "Wild Life ( Protection ) Amendment Act, 1991", "1995-04-20", False, ["2", "3", "4", "9A"])
    assert (second["commencement_date"], second["except_sections"], second["territory"]) == (
        "1995-05-01", ["7"], "State of Punjab")
    assert commencements.covers({**first, "territory": None}, "3") and not commencements.covers(
        {**first, "territory": None}, "7")
    assert not commencements.covers(second, "3")  # limited to one State
    published = commencements.appointments("powers conferred by sub-section (2) of section 1 of the X Act, 1998, the "
                                           "Central Government hereby appoints the date of publication of this "
                                           "Notification in the Official Gazette as the date on which the said Act "
                                           "shall come into force.", "1998-12-31")
    assert [(a["commencement_date"], a["whole_act"]) for a in published] == [("1998-12-31", True)]
    misread = commencements.appointments("powers conferred by sub-section (3) of section 1 of the Tea Act, 1953, the "
                                         "Central Government hereby appoints the 1st day of April, 1054, as the date "
                                         "on which the said Act shall come into force.", "1954-03-18")
    assert [a["commencement_date"] for a in misread] == ["1954-04-01"]  # OCR read 1954 as 1054
    assert commencements.ocr_year("1902", "1962-09-24") == "1962"
    assert commencements.ocr_year("1931", "1951-12-10") == "1951"
    assert commencements.ocr_year("1950", "1951-12-10") == "1950"  # within five years: as printed
    assert commencements.ocr_year("1964", "1954-02-09", "1953") == "1954"
    assert commencements.ocr_year("2013", "2000-03-15", "2012") == "2013"  # a 2013 gazette archive.org dated 2000

    t = tables()
    t[commencements.FILE] = [{"id": "n:1", "work_id": "in-as/act/2010/7", "commencement_date": "2011-01-01",
                              "whole_act": True, "sections": [], "except_sections": [], "territory": None}]
    rows = {r["id"]: r for r in clauses_stage.build(t)}
    later = rows["in-as/act/2010/7:cl:1"]
    assert (later["effective_date"], later["effective_basis"], later["commencement_notification_id"]) == (
        "2011-01-01", "notification", "n:1")
