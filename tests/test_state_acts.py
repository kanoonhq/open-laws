"""state_acts (ticket #22, spec #20): State and UT works and their documents,
built from the India Code mirror (tests/fixtures/mirror: hand-made metadata
records and text records) into indian_state_acts.parquet and
indian_state_act_documents.parquet."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from conftest import MIRROR_DIR, ROOT, BuildOutput, load_fixture_rows, run_build, run_validator, write_input_dir

sys.path.insert(0, str(ROOT / "scripts"))
from enrich.state_act_documents import classify_text  # noqa: E402

WORKS = "indian_state_acts.parquet"
DOCUMENTS = "indian_state_act_documents.parquet"


def test_build_fails_without_the_mirror_inputs(tmp_path: Path) -> None:
    input_dir = write_input_dir(load_fixture_rows(), tmp_path / "in")
    result = run_build(input_dir, tmp_path / "out", mirror_dir=tmp_path / "no-mirror", check=False)
    assert result.returncode != 0
    assert "mirror" in result.stderr
    assert not (tmp_path / "out" / "manifest.json").exists()


def works(output: BuildOutput) -> dict[str, dict]:
    return {w["work_id"]: w for w in output.table(WORKS)}


def documents(output: BuildOutput) -> dict[str, dict]:
    return {d["document_id"]: d for d in output.table(DOCUMENTS)}


def test_one_work_per_state_act_and_stubs_and_central_records_are_skipped(built: BuildOutput) -> None:
    assert sorted(works(built)) == [
        "in-ap/act/1960/2",
        "in-dh/regulation/1990/3",
        "in-ga/ordinance/2020/1",
        "in-jk/act/1983/5",
        "in-kl/act/2001/7",
        "in-kl/rule/2001/7",
        "in-mh/act/2018/18",
        "in-mp/act/2011/259",
        "in-up/act/2011/3",
    ]


def test_duplicate_batches_collapse_and_other_pdfs_stay_separate_documents(built: BuildOutput) -> None:
    docs = documents(built)
    mh = [d for d in docs.values() if d["work_id"] == "in-mh/act/2018/18"]
    # 16371 is listed in two batches: one document. 16400 is a second PDF of the work.
    assert sorted(d["document_id"] for d in mh) == [
        "in-mh/act/2018/18/doc/16371", "in-mh/act/2018/18/doc/16400"]
    # The same item under two Location spellings is one work, one document.
    assert [d["document_id"] for d in docs.values() if d["work_id"] == "in-jk/act/1983/5"] == [
        "in-jk/act/1983/5/doc/16494"]
    # One item, two different PDFs (a re-upload): two documents, ids in sha order.
    kl = {d["document_id"]: d["source_sha256"] for d in docs.values() if d["work_id"] == "in-kl/act/2001/7"}
    assert kl == {"in-kl/act/2001/7/doc/13000": "77" * 32, "in-kl/act/2001/7/doc/13000-2": "78" * 32}
    assert {w: r["document_count"] for w, r in works(built).items()} == {
        "in-ap/act/1960/2": 1, "in-dh/regulation/1990/3": 1, "in-ga/ordinance/2020/1": 1,
        "in-jk/act/1983/5": 1, "in-kl/act/2001/7": 2, "in-kl/rule/2001/7": 0, "in-mh/act/2018/18": 2,
        "in-mp/act/2011/259": 0, "in-up/act/2011/3": 1}


def test_a_work_takes_its_fields_from_its_lowest_numbered_dspace_item(built: BuildOutput) -> None:
    mh = works(built)["in-mh/act/2018/18"]
    assert mh["title"] == "The Maharashtra Essential Services Maintenance Act, 2017"
    assert (mh["jurisdiction"], mh["location"], mh["act_year"], mh["act_number"]) == (
        "IN-MH", "Maharashtra", 2018, "18")
    assert (mh["enactment_date"], mh["enforcement_date"]) == ("2018-02-20", "2018-03-19")
    assert mh["source_url"] == "https://www.indiacode.nic.in/handle/123456789/16371"
    assert mh["pdf_url"] == "http://indiacode.nic.in/bitstream/123456789/16371/1/act.pdf"
    assert mh["source_sha256"] == "11" * 32
    assert mh["mirror_url"] == ("https://archive.org/download/india-central-state-acts/"
                                f"pdfs-11.zip/{'11' * 32}.pdf")


def test_a_record_without_a_pdf_is_a_work_with_no_document(built: BuildOutput) -> None:
    mp = works(built)["in-mp/act/2011/259"]
    assert (mp["document_count"], mp["text_status"]) == (0, "no_document")
    assert (mp["pdf_url"], mp["mirror_url"], mp["source_sha256"]) == (None, None, None)
    # No DSpace item to cite: the India Code page the record was listed on.
    assert mp["source_url"].startswith("https://www.indiacode.nic.in/ViewSelectedActDetailsServlet?")


def test_enacting_jurisdiction_follows_the_date_rule(built: BuildOutput) -> None:
    enacting = {w: (r["jurisdiction"], r["enacting_jurisdiction"]) for w, r in works(built).items()}
    # Before 2019-10-31 the State of J&K legislated; before 2014-06-02 undivided AP.
    assert enacting["in-jk/act/1983/5"] == ("IN-JK", "IN-HIST-JK")
    assert enacting["in-ap/act/1960/2"] == ("IN-AP", "IN-HIST-AP")
    # IN-DH has two predecessors: the Location's historical_code decides.
    assert enacting["in-dh/regulation/1990/3"] == ("IN-DH", "IN-HIST-DD")
    assert enacting["in-mh/act/2018/18"] == ("IN-MH", "IN-MH")


def test_dates_are_iso_or_null(built: BuildOutput) -> None:
    up = works(built)["in-up/act/2011/3"]
    # "12-05-2011" is read day first; "By Notification" is not a date.
    assert (up["enactment_date"], up["enforcement_date"]) == ("2011-05-12", None)


def test_text_status_source_language_and_art_348_per_document(built: BuildOutput) -> None:
    got = {d["document_id"]: (d["text_source"], d["text_status"], d["language"], d["is_art_348_translation"])
           for d in built.table(DOCUMENTS)}
    assert got == {
        "in-mh/act/2018/18/doc/16371": ("born_digital", "extracted", "en", False),
        "in-mh/act/2018/18/doc/16400": ("ocr_layer", "extracted", "en", False),  # OmniPage
        "in-jk/act/1983/5/doc/16494": ("born_digital", "extracted", "hi", False),
        "in-ap/act/1960/2/doc/9000": ("born_digital", "legacy_font", None, False),
        "in-dh/regulation/1990/3/doc/12000": ("none", "no_text_layer", None, False),  # empty text
        "in-kl/act/2001/7/doc/13000": ("none", "extraction_failed", None, False),  # text null + error
        "in-kl/act/2001/7/doc/13000-2": ("born_digital", "extracted", "en", False),
        "in-up/act/2011/3/doc/14000": ("ocr_layer", "extracted", "en", True),  # Paper Capture
        "in-ga/ordinance/2020/1/doc/15000": ("none", "no_text_layer", None, False),  # form feeds only
    }
    # A work's text_status is its best document's.
    assert works(built)["in-kl/act/2001/7"]["text_status"] == "extracted"


def test_documents_keep_their_own_title_and_text_record_metadata(built: BuildOutput) -> None:
    doc = documents(built)["in-mh/act/2018/18/doc/16400"]
    assert doc["title"] == "The MAHARASHTRA ESSENTIAL SERVICES MAINTENANCE ACT, 2017 (SINGLE DOCUMENT)"
    assert (doc["pages"], doc["producer"], doc["extractor"]) == (3, "OmniPage CSDK 18", "pdftotext 26.11.0")
    assert documents(built)["in-mh/act/2018/18/doc/16371"]["record_count"] == 2


def test_an_unmapped_location_fails_the_build(tmp_path: Path) -> None:
    mirror = tmp_path / "mirror"
    shutil.copytree(MIRROR_DIR, mirror)
    acts = mirror / "meta" / "acts.jsonl"
    acts.write_text(acts.read_text(encoding="utf-8").replace('"Location": "Goa"', '"Location": "Atlantis"'),
                    encoding="utf-8")
    input_dir = write_input_dir(load_fixture_rows(), tmp_path / "in")
    result = run_build(input_dir, tmp_path / "out", mirror_dir=mirror, check=False)
    assert result.returncode != 0
    assert "Atlantis" in result.stderr


def test_state_tables_pass_the_validator(built: BuildOutput) -> None:
    result = run_validator(built.dir)
    assert result.returncode == 0, result.stdout
    assert f"{WORKS} matches state_act.schema.json" in result.stdout
    assert f"{DOCUMENTS} matches state_act_document.schema.json" in result.stdout


def test_manifest_census_per_jurisdiction(built: BuildOutput) -> None:
    manifest = built.manifest()
    acts, docs = manifest["coverage"]["state_acts"], manifest["coverage"]["state_act_documents"]
    assert (acts["works"], acts["works_without_documents"], acts["enacted_by_predecessor"]) == (9, 2, 3)
    assert acts["by_jurisdiction"]["IN-MP"] == {"works": 1, "text_status": {"no_document": 1}}
    assert (docs["documents"], docs["records_collapsed"], docs["art_348_translations"]) == (9, 2, 1)
    assert docs["text_status"] == {"extracted": 5, "extraction_failed": 1, "legacy_font": 1, "no_text_layer": 2}
    assert docs["by_jurisdiction"]["IN-KL"] == {
        "documents": 2, "text_status": {"extracted": 1, "extraction_failed": 1}}
    assert acts["doc_type"] == {"act": 6, "ordinance": 1, "regulation": 1, "rule": 1}
    # The records no table keeps are counted too.
    assert manifest["mirror"] == {"records": 16, "state_records": 13, "stub_records": 1, "other_records": 2}


def test_a_work_is_keyed_by_doc_type_too(built: BuildOutput) -> None:
    # Kerala Act 7 of 2001 and the Kerala Ports Rules listed as "Act Number 7" of 2001 are two works.
    act, rules = works(built)["in-kl/act/2001/7"], works(built)["in-kl/rule/2001/7"]
    assert (act["title"], act["doc_type"]) == ("The Kerala Ports Act, 2001", "act")
    assert (rules["title"], rules["doc_type"], rules["text_status"]) == (
        "The Kerala Ports Rules, 2001", "rule", "no_document")


def test_a_pdf_without_a_text_record_fails_the_build(tmp_path: Path) -> None:
    mirror = tmp_path / "mirror"
    shutil.copytree(MIRROR_DIR, mirror)
    (mirror / "texts" / f"{'99' * 32}.json").unlink()
    (mirror / "texts" / f"{'88' * 32}.json").unlink()
    input_dir = write_input_dir(load_fixture_rows(), tmp_path / "in")
    result = run_build(input_dir, tmp_path / "out", mirror_dir=mirror, check=False)
    assert result.returncode != 0
    assert "2 State Act PDFs have no text record" in result.stderr
    assert f"{'88' * 32}, {'99' * 32}" in result.stderr
    assert not (tmp_path / "out" / "manifest.json").exists()


def test_a_text_record_of_a_body_that_is_not_a_pdf_is_status_not_a_pdf() -> None:
    assert classify_text({"text": None, "not_pdf": True, "error": "not a PDF: b'<html>'"}) == {
        "text_source": "none", "text_status": "not_a_pdf", "language": None, "is_art_348_translation": False}


def test_a_curated_year_fix_regroups_a_truncated_act_year() -> None:
    from enrich.state_acts import load_year_fixes, with_fixed_year
    fixes = load_year_fixes()
    record = {"id": 1, "metadata": {"Short Title": "The Andhra Pradesh Mutually aided Co-operative Societies "
                                                   "(Amendment) Act,2018.", "Act Year": "18", "Act Number": "20"}}
    assert with_fixed_year(record, "IN-AP", fixes)["metadata"]["Act Year"] == "2018"
    untouched = {"id": 2, "metadata": {**record["metadata"], "Act Number": "21"}}
    assert with_fixed_year(untouched, "IN-AP", fixes) is untouched
