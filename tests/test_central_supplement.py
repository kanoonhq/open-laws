"""The Central supplement (v0.5.0): Central Acts the India Code mirror lists but
the v0.1.1 corpus (indian_central_acts) lacks, built from the mirror like the
State Acts: works, documents (one per PDF) and machine-extracted section rows.
The fixture mirror (tests/fixtures/mirror) has the Indian Penal Code, which is
in the corpus, and the Imaginary Fees Act, 1999, which is not."""

from __future__ import annotations

from pathlib import Path

from conftest import BuildOutput, corrupt_output, run_validator

WORKS = "indian_central_acts_supplement.parquet"
DOCUMENTS = "indian_central_act_supplement_documents.parquet"
SECTIONS = "indian_central_act_supplement_sections.parquet"
FEES = "in-central/act/1999/99"
FEES_DOC = f"{FEES}/doc/2999"
SHA = "b0" * 32


def mirror_rows(output: BuildOutput, name: str) -> list[dict]:
    """The rows of the mirror's supplement work (the fixture gazette works are tested in test_gazette_acts.py)."""
    return [r for r in output.table(name) if r["work_id"] == FEES]


def test_only_central_acts_missing_from_the_corpus_are_supplement_works(built: BuildOutput) -> None:
    assert [w["work_id"] for w in built.table(WORKS) if w["source"] == "india_code_mirror"] == [FEES]


def test_a_supplement_work_keeps_its_mirror_metadata_and_legacy_act_id(built: BuildOutput) -> None:
    [work] = mirror_rows(built, WORKS)
    assert work == {
        "work_id": FEES, "act_id": "A1999-99", "jurisdiction": "IN-CENTRAL", "source": "india_code_mirror",
        "doc_type": "act",
        "act_year": 1999, "act_number": "99", "title": "The Imaginary Fees Act, 1999", "long_title": None,
        "ministry": None, "department": None, "enactment_date": "1999-12-01", "enforcement_date": None,
        "document_count": 1, "text_status": "extracted", "section_count": 2,
        "source_url": "https://www.indiacode.nic.in/handle/123456789/2999",
        "pdf_url": "http://indiacode.nic.in/bitstream/123456789/2999/1/act.pdf",
        "mirror_url": f"https://archive.org/download/india-central-state-acts/pdfs-b0.zip/{SHA}.pdf",
        "source_sha256": SHA,
    }


def test_a_supplement_document_is_classified_and_segmented_like_a_state_one(built: BuildOutput) -> None:
    [doc] = mirror_rows(built, DOCUMENTS)
    assert (doc["document_id"], doc["work_id"], doc["jurisdiction"]) == (FEES_DOC, FEES, "IN-CENTRAL")
    assert (doc["text_source"], doc["text_status"], doc["language"]) == ("born_digital", "extracted", "en")
    assert (doc["segmentation"], doc["section_count"]) == ("segmented", 2)


def test_supplement_sections_are_machine_extracted_rows_of_the_document(built: BuildOutput) -> None:
    rows = sorted(mirror_rows(built, SECTIONS), key=lambda s: s["ordinal"])
    assert [(s["id"], s["structural_unit"]) for s in rows] == [
        (f"{FEES_DOC}/~preamble", "preamble"), (f"{FEES_DOC}/~sec_1", "section"), (f"{FEES_DOC}/~sec_2", "section")]
    assert {(s["work_id"], s["jurisdiction"], s["language"]) for s in rows} == {(FEES, "IN-CENTRAL", "en")}
    assert rows[2]["full_text"].startswith("2. Levy of fees.")


def test_a_central_subordinate_item_attaches_to_its_supplement_work(built: BuildOutput) -> None:
    [item] = [i for i in built.table("subordinate_legislation.parquet") if i["id"].startswith(FEES)]
    assert (item["parent_jurisdiction"], item["parent_work_id"], item["parent_act_id"]) == ("IN-CENTRAL", FEES, None)


def test_manifest_census_of_the_supplement(built: BuildOutput) -> None:
    coverage = built.manifest()["coverage"]
    # The mirror's Imaginary Fees Act, PRS's Imaginary Levy Act and the Constitution.
    assert coverage["central_supplement"]["works"] == 3
    assert coverage["central_supplement_documents"]["text_status"] == {"extracted": 3}
    assert coverage["central_supplement_sections"]["segmented_share"] == 1.0


def test_supplement_tables_pass_the_validator(built: BuildOutput) -> None:
    result = run_validator(built.dir)
    assert result.returncode == 0, result.stdout


def test_a_supplement_work_that_duplicates_a_corpus_act_fails_validation(built: BuildOutput, tmp_path: Path) -> None:
    bad = corrupt_output(built, tmp_path / "bad", WORKS,
                         lambda rows: [{**r, "act_id": "A1860-45"} for r in rows])
    result = run_validator(bad.dir)
    assert result.returncode != 0
    assert "A1860-45" in result.stdout


def test_a_supplement_row_must_be_central(built: BuildOutput, tmp_path: Path) -> None:
    bad = corrupt_output(built, tmp_path / "bad", DOCUMENTS,
                         lambda rows: [{**r, "jurisdiction": "IN-MH"} for r in rows])
    result = run_validator(bad.dir)
    assert result.returncode != 0
    assert "IN-MH" in result.stdout
