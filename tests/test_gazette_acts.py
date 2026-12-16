"""Central works from outside the India Code mirror (v0.7.0): Gazette of India
copies of Acts hosted by PRS, and the Constitution of India, built into the
Central supplement tables (tests/fixtures/gazette). The fixture PRS listing has
the Imaginary Levy Act, 2025 (new), the Indian Penal Code (in the corpus) and an
Act whose PDF failed to download."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from conftest import GAZETTE_DIRS, BuildOutput, corrupt_output, load_fixture_rows, run_build, run_validator, \
    write_input_dir

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from enrich.central_supplement import gazette_metadata  # noqa: E402

WORKS = "indian_central_acts_supplement.parquet"
DOCUMENTS = "indian_central_act_supplement_documents.parquet"
SECTIONS = "indian_central_act_supplement_sections.parquet"
LEVY, COI = "in-central/act/2025/7", "in-central/constitution/1950/1"
LEVY_SHA, COI_SHA = "c1" * 32, "c3" * 32


def works(output: BuildOutput) -> dict[str, dict]:
    return {w["work_id"]: w for w in output.table(WORKS)}


def test_a_gazette_act_missing_from_the_corpus_joins_the_supplement(built: BuildOutput) -> None:
    levy = works(built)[LEVY]
    assert (levy["source"], levy["act_id"], levy["act_year"], levy["act_number"]) == ("prs", "A2025-7", 2025, "7")
    # Title from "This Act may be called the ...", assent date from the gazette notice.
    assert (levy["title"], levy["enactment_date"]) == ("The Imaginary Levy Act, 2025", "2025-04-04")
    assert levy["source_url"] == "https://prsindia.org/acts/parliament"
    assert levy["pdf_url"].startswith("https://prsindia.org/files/bills_acts/acts_parliament/2025/")
    assert (levy["mirror_url"], levy["source_sha256"]) == (None, LEVY_SHA)
    assert (levy["text_status"], levy["section_count"]) == ("extracted", 2)


def test_gazette_acts_the_corpus_or_the_mirror_has_are_left_out(built: BuildOutput) -> None:
    sources = {w["work_id"]: w["source"] for w in works(built).values()}
    assert "in-central/act/1860/45" not in sources  # the IPC: in the corpus
    assert sources["in-central/act/1999/99"] == "india_code_mirror"
    assert sorted(w for w, s in sources.items() if s != "india_code_mirror") == [LEVY, COI]


def test_the_constitution_is_a_supplement_work_segmented_into_articles(built: BuildOutput) -> None:
    coi = works(built)[COI]
    assert (coi["source"], coi["doc_type"], coi["act_id"], coi["title"]) == (
        "constitution", "constitution", None, "The Constitution of India")
    assert (coi["enactment_date"], coi["enforcement_date"]) == ("1949-11-26", "1950-01-26")
    rows = sorted((s for s in built.table(SECTIONS) if s["work_id"] == COI), key=lambda s: s["ordinal"])
    assert [s["id"].split("/~")[1] for s in rows] == ["preamble", "sec_1", "sec_2", "sec_2a", "sec_3"]
    assert rows[1]["heading"] == "Name and territory of the Union."


def test_a_gazette_document_has_no_dspace_item_or_mirror_copy(built: BuildOutput) -> None:
    docs = {d["work_id"]: d for d in built.table(DOCUMENTS)}
    levy = docs[LEVY]
    assert (levy["document_id"], levy["dspace_item"], levy["mirror_url"]) == (f"{LEVY}/doc/1", None, None)
    assert (levy["text_status"], levy["segmentation"], levy["section_count"]) == ("extracted", "segmented", 2)


def test_coverage_counts_works_by_source(built: BuildOutput) -> None:
    assert built.manifest()["coverage"]["central_supplement"]["source"] == {
        "constitution": 1, "india_code_mirror": 1, "prs": 1}


def test_a_gazette_act_without_a_readable_number_fails_the_build(tmp_path: Path) -> None:
    prs = tmp_path / "prs"
    shutil.copytree(GAZETTE_DIRS[0], prs)
    record = prs / "texts" / f"{LEVY_SHA}.json"
    text = json.loads(record.read_text(encoding="utf-8"))
    record.write_text(json.dumps({**text, "text": text["text"].replace("No. 7 of 2025", "No. LEVY 7 ofIMAGINARY 2025")}),
                      encoding="utf-8")
    result = run_build(write_input_dir(load_fixture_rows(), tmp_path / "in"), tmp_path / "out", check=False,
                       gazette_dirs=[prs, GAZETTE_DIRS[1]])
    assert result.returncode != 0
    assert "no Act number in its text" in result.stderr


def test_a_gazette_work_with_a_mirror_url_fails_validation(built: BuildOutput, tmp_path: Path) -> None:
    bad = corrupt_output(built, tmp_path / "bad", DOCUMENTS, lambda rows: [
        {**r, "mirror_url": f"https://archive.org/download/india-central-state-acts/pdfs-c1.zip/{LEVY_SHA}.pdf"}
        if r["work_id"] == LEVY else r for r in rows])
    result = run_validator(bad.dir)
    assert result.returncode != 0
    assert f"{LEVY}/doc/1: mirror_url" in result.stdout


def test_a_state_document_without_a_dspace_item_fails_validation(built: BuildOutput, tmp_path: Path) -> None:
    bad = corrupt_output(built, tmp_path / "bad", "indian_state_act_documents.parquet",
                         lambda rows: [{**rows[0], "dspace_item": None}, *rows[1:]])
    result = run_validator(bad.dir)
    assert result.returncode != 0
    assert "do not fit a mirror document" in result.stdout


def test_a_number_garbled_by_the_bill_overlay_still_parses() -> None:
    text = ("The following Act of Parliament received the assent of the President on the Bill No. 54-F of 2024 "
            "4th April, 2025 and is hereby published:— THE BOILERS ACT, 2025 No. 12Hof 2025OF PARLIAMENT) "
            "BE it enacted by Parliament. 1. Short title.—(1) This Act may be called the Boilers Act, 2025.")
    m = gazette_metadata({"sha256": "c5" * 32, "title": "The Boilers Act, 2025", "source": "prs"}, text, {})
    assert (m["Act Year"], m["Act Number"], m["Enactment Date"], m["Short Title"]) == (
        "2025", "12", "2025-04-04", "The Boilers Act, 2025")


def test_ordinances_and_constitution_amendments_are_not_supplement_acts() -> None:
    from enrich.central_supplement import gazette_kind
    act = {"title": "The Imaginary Levy Act, 2025", "source": "prs"}
    assert gazette_kind(act, "THE IMAGINARY LEVY ACT, 2025 No. 7 of 2025 BE it enacted") == "act"
    ordinance = ("THE IMAGINARY LEVY ORDINANCE, 2016 No. 3 of 2016 Promulgated by the President in the "
                 "Sixty-seventh Year of the Republic of India.")
    assert gazette_kind({"title": "Imaginary Levy (Second) Bill, 2016", "source": "prs"}, ordinance) == "ordinance"
    assert gazette_kind({"title": "Imaginary Ordinane 2016", "source": "prs"}, "garbled") == "ordinance"
    for title in ["The Constitution (One Hundred and Sixth Amendment) Act, 2023", "The Constitution (101 Amendment) Act, 2016"]:
        assert gazette_kind({"title": title, "source": "prs"}, "") == "constitution_amendment"
    assert gazette_kind({"title": "The Constitution (Scheduled Castes) Order (Amendment) Act, 2023", "source": "prs"},
                        "") == "act"


def test_older_and_ocr_misread_headers_parse_and_a_misread_assent_year_is_dropped() -> None:
    line = {"sha256": "c6" * 32, "title": "The Imaginary Fees (Amendment) Act, 2010", "source": "prs"}
    text = ("THE IMAGINARY FEES (AMENDMENT) ACT, 2010 No. 28 or 2010 [24th August, 2019.] An Act to amend. "
            "BE it enacted by Parliament. 1. (1) This Act may be called the Imaginary Fees (Amendment) Act, 2010.")
    m = gazette_metadata(line, text, {})
    assert (m["Act Year"], m["Act Number"], m["Enactment Date"]) == ("2010", "28", None)
    m = gazette_metadata(line, "THE PLANTATIONS ACT, 2010 [Act No. 17 of 2010] [18th May, 2010] BE it enacted", {})
    assert (m["Act Year"], m["Act Number"], m["Enactment Date"]) == ("2010", "17", "2010-05-18")
