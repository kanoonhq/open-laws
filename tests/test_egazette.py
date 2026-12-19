"""scripts/crawlers/egazette.py (v0.9.0): picking Acts of Parliament out of the
archive.org mirror of the Extraordinary Gazette of India."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from crawlers import egazette  # noqa: E402

PLAIN = ("Date: 2024-08-16 Ministry: Ministry of Law  and Justice Department: Legislative Department "
         "Subject: The Finance (No. 2) Act, 2024 Office: Legislative Department Gazette Source: URL "
         "Gazette ID: CG-DL-E-16082024-256436")
HTML = ("<p>Date: 2024-08-16<br />Ministry: Ministry of Law  and Justice<br />Department: Legislative "
        "Department<br />Subject: The Finance (No. 2) Act, 2024<br />Office: Legislative Department<br />"
        "Gazette Source: <a href=\"https://egazette.gov.in/WriteReadData/2024/256436.pdf\">URL</a><br />"
        "Gazette ID: CG-DL-E-16082024-256436</p>")


def test_the_description_fields_read_the_same_from_html_and_plain_text() -> None:
    for description in (PLAIN, HTML):
        fields = egazette.description_fields(description)
        assert fields["Subject"] == "The Finance (No. 2) Act, 2024"
        assert fields["Department"] == "Legislative Department"
        assert fields["Gazette ID"] == "CG-DL-E-16082024-256436"


def test_only_acts_are_kept() -> None:
    assert egazette.is_act("THE APPROPRIATION No 4 ACT 2025")
    assert egazette.is_act("This Act may be called the Appropriation Act, 2023.")
    for subject in ("THE SUPREME COURT (NUMBER OF JUDGES) AMENDMENT ORDINANCE, 2026",
                    "The Constitution (Application to Jammu and Kashmir) Order, 2019",
                    "Corrigendum to the Finance Act, 2024", "The Election Rules, 2024", "Delimitation notice"):
        assert not egazette.is_act(subject)
    search = {"response": {"docs": [
        {"identifier": "in.gazette.central.e.2024-08-16.256436", "date": "2024-08-16T00:00:00Z",
         "description": PLAIN},
        {"identifier": "in.gazette.central.e.2026-05-16.272639", "date": "2026-05-16T00:00:00Z",
         "description": PLAIN.replace("The Finance (No. 2) Act, 2024", "THE X AMENDMENT ORDINANCE, 2026")}]}}
    assert egazette.items(search) == [{"identifier": "in.gazette.central.e.2024-08-16.256436",
                                       "date": "2024-08-16", "subject": "The Finance (No. 2) Act, 2024",
                                       "gazette_id": "CG-DL-E-16082024-256436"}]


def test_the_original_pdf_is_preferred_else_the_one_made_from_page_images() -> None:
    metadata = {"files": [{"name": "256436_text.pdf", "source": "derivative", "sha1": "a"},
                          {"name": "256436.pdf", "source": "original", "sha1": "b"},
                          {"name": "256436.xml", "source": "original", "sha1": "c"}]}
    assert egazette.item_pdf(metadata) == ("256436.pdf", "b")
    assert egazette.item_pdf({"files": []}) is None
    scanned = {"files": [{"name": "215637.pdf", "source": "derivative", "sha1": "d"},
                         {"name": "215637_jpg.zip", "source": "original", "sha1": "e"}]}
    assert egazette.item_pdf(scanned) == ("215637.pdf", "d")


def test_act_titles_naming_regulation_are_acts_and_notices_citing_an_act_are_not():
    assert egazette.is_act("The Promotion and Regulation of Online Gaming Act 2025")
    assert egazette.is_act("THE BANKING REGULATION (AMENDMENT) ACT, 2020.")
    assert egazette.is_act("The following Act of Parliament received the assent of the President on the 24th September")
    assert not egazette.is_act("In pursuance of section 67 of the Representation of the People Act")
    assert not egazette.is_act("The translation in Hindi of the following namely The Company Amend. Act 2019")
    assert not egazette.is_act("The Telecommunications Bill, 2023")


def test_a_scan_takes_archive_orgs_ocr_text_and_says_so() -> None:
    import extract_mirror_texts as extractor
    from enrich import state_act_documents as documents

    record = {"sha256": "e" * 64, "text": "", "pages": 3, "extractor": "pdftotext 24.02"}
    ocr = extractor.with_archive_ocr(record, "THE APPROPRIATION ACT, 1961 No. 5 of 1961 " * 20)
    assert documents.ARCHIVE_OCR == extractor.ARCHIVE_OCR
    assert documents.classify_text(ocr)["text_source"] == "archive_org_ocr"
    assert documents.extractor_of(ocr) == "archive.org OCR"
    assert extractor.with_archive_ocr(record, "  ")["ocr"]["used"] is False


def test_a_state_gazette_stored_under_a_broken_name_still_has_a_pdf() -> None:
    from crawlers import state_gazettes

    misnamed = {"files": [{"name": "Leg-No-2-2019.pdf-", "source": "original", "sha1": "f"},
                          {"name": "Leg-No-2-2019_meta.xml", "source": "metadata", "sha1": "g"}]}
    assert state_gazettes.original(misnamed, ".pdf") == ("Leg-No-2-2019.pdf-", "f")
    unknown = {"files": [{"name": "extraordinary-2010.xml", "source": "original", "sha1": "h"},
                         {"name": "extraordinary-2010.unkwn", "source": "original", "sha1": "i"}]}
    assert state_gazettes.original(unknown, ".pdf") == ("extraordinary-2010.unkwn", "i")
    proper = {"files": [{"name": "a.pdf", "source": "original", "sha1": "j"},
                        {"name": "a.pdf-", "source": "original", "sha1": "k"}]}
    assert state_gazettes.original(proper, ".pdf") == ("a.pdf", "j")


def test_a_gazette_id_is_the_e_gazette_id_or_none() -> None:
    from enrich import gazette_id

    assert gazette_id("CG-DL-E-16082024-256436") == "CG-DL-E-16082024-256436"
    assert gazette_id("CG-MH-E-09012020-215233 Download: gvGazette$ctl04$imgbtndownload") == "CG-MH-E-09012020-215233"
    assert gazette_id("NOT available ( 149052 )") is None
    assert gazette_id(None) is None
