"""subordinate_legislation_texts (v0.6.0): the machine-extracted text of the
PDFs subordinate_legislation.parquet lists, one row per PDF with a text record
(tests/fixtures/mirror/texts): the MH notification (a1...) has a text layer,
the MH Rules (a2...) are a scan without one, and the Central items' PDFs
(34..., b1...) have no text record yet, so they have no row."""

from __future__ import annotations

from pathlib import Path

from conftest import BuildOutput, corrupt_output, run_validator

TABLE = "subordinate_legislation_texts.parquet"
ITEMS = "subordinate_legislation.parquet"
NOTIFICATION, RULES = "a1" * 32, "a2" * 32


def texts(output: BuildOutput) -> dict[str, dict]:
    return {t["source_sha256"]: t for t in output.table(TABLE)}


def test_one_row_per_listed_pdf_with_a_text_record(built: BuildOutput) -> None:
    assert sorted(texts(built)) == [NOTIFICATION, RULES]


def test_item_count_is_the_items_that_list_the_pdf(built: BuildOutput) -> None:
    rows = texts(built)
    # The Rules PDF is two items (two titles); the notification one.
    assert (rows[NOTIFICATION]["item_count"], rows[RULES]["item_count"]) == (1, 2)


def test_parent_jurisdictions_are_the_distinct_jurisdictions_of_its_items(built: BuildOutput) -> None:
    rows = texts(built)
    assert (rows[NOTIFICATION]["parent_jurisdictions"], rows[RULES]["parent_jurisdictions"]) == (["IN-MH"], ["IN-MH"])


def test_parent_jurisdictions_disagreeing_with_the_items_fail_validation(built: BuildOutput, tmp_path: Path) -> None:
    bad = corrupt_output(built, tmp_path / "bad", TABLE, lambda rows: [
        {**r, "parent_jurisdictions": ["IN-CENTRAL", "IN-MH"]} if r["source_sha256"] == RULES else r for r in rows])
    result = run_validator(bad.dir)
    assert result.returncode != 0
    assert f"{RULES}: parent_jurisdictions ['IN-CENTRAL', 'IN-MH'] but its items' are ['IN-MH']" in result.stdout


def test_an_extracted_text_is_classified_and_whitespace_normalised(built: BuildOutput) -> None:
    row = texts(built)[NOTIFICATION]
    assert (row["text_source"], row["text_status"], row["language"]) == ("born_digital", "extracted", "en")
    assert row["text"].startswith("GOVERNMENT OF MAHARASHTRA NOTIFICATION In exercise of the powers")
    assert "Services Maintenance Act, 2017," in row["text"]  # the line break and indent are one space
    assert row["text_chars"] == len(row["text"])
    assert row["mirror_url"] == f"https://archive.org/download/india-central-state-acts/pdfs-a1.zip/{NOTIFICATION}.pdf"


def test_a_scan_without_a_text_layer_has_no_text(built: BuildOutput) -> None:
    row = texts(built)[RULES]
    assert (row["text_source"], row["text_status"], row["language"], row["text"], row["text_chars"]) == (
        "none", "no_text_layer", None, None, None)
    assert row["pages"] == 3


def test_every_text_joins_to_its_items(built: BuildOutput) -> None:
    listed = {i["source_sha256"] for i in built.table(ITEMS)}
    assert set(texts(built)) <= listed


def test_coverage_counts_the_texts(built: BuildOutput) -> None:
    assert built.manifest()["coverage"]["subordinate_texts"] == {
        "pdfs": 2, "items_covered": 3, "text_source": {"born_digital": 1, "none": 1},
        "text_status": {"extracted": 1, "no_text_layer": 1}, "language": {"en": 1, "none": 1},
        "shared_across_jurisdictions": 0, "by_parent_jurisdiction": {"IN-MH": 2},
        "text_chars": texts(built)[NOTIFICATION]["text_chars"],
    }


def test_a_text_of_no_subordinate_item_fails_validation(built: BuildOutput, tmp_path: Path) -> None:
    stray = "c7" * 32
    bad = corrupt_output(built, tmp_path / "bad", TABLE, lambda rows: [
        *rows, {**rows[0], "source_sha256": stray,
                "mirror_url": f"https://archive.org/download/india-central-state-acts/pdfs-c7.zip/{stray}.pdf"}])
    result = run_validator(bad.dir)
    assert result.returncode != 0
    assert f"{stray}: not the source_sha256 of a subordinate item" in result.stdout


def test_text_without_extracted_status_fails_validation(built: BuildOutput, tmp_path: Path) -> None:
    bad = corrupt_output(built, tmp_path / "bad", TABLE, lambda rows: [
        {**r, "text_status": "no_text_layer"} if r["source_sha256"] == NOTIFICATION else r for r in rows])
    result = run_validator(bad.dir)
    assert result.returncode != 0
    assert f"{NOTIFICATION}: text_status no_text_layer with text set" in result.stdout
