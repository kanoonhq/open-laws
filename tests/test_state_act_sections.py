"""state_act_sections (ticket #23, spec #20): each extracted State Act
document's text segmented into sections where the chain of section heads is
reliable, else published whole as one document row
(indian_state_act_sections.parquet), built from tests/fixtures/mirror."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import (MIRROR_DIR, BuildOutput, corrupt_output, load_fixture_rows, run_build, run_validator,
                      write_input_dir)

SECTIONS = "indian_state_act_sections.parquet"
DOCUMENTS = "indian_state_act_documents.parquet"
WORKS = "indian_state_acts.parquet"
MH = "in-mh/act/2018/18/doc/16371"


def rows_of(output: BuildOutput, document_id: str) -> list[dict]:
    rows = [s for s in output.table(SECTIONS) if s["document_id"] == document_id]
    return sorted(rows, key=lambda s: s["ordinal"])


def test_a_clean_act_segments_into_a_preamble_and_sections_with_headings(built: BuildOutput) -> None:
    rows = rows_of(built, MH)
    assert [(s["id"], s["structural_unit"], s["section_number"], s["slug"], s["ordinal"]) for s in rows] == [
        (f"{MH}/~preamble", "preamble", None, None, 1),
        (f"{MH}/~sec_1", "section", "1", "1", 2),
        (f"{MH}/~sec_2", "section", "2", "2", 3),
        (f"{MH}/~sec_3", "section", "3", "3", 4),
    ]
    assert [s["heading"] for s in rows] == [
        None, "Short title, extent and commencement.", "Definitions.", "Power to prohibit strikes."]
    assert rows[0]["full_text"] == (
        "MAHARASHTRA ACT No. XVIII OF 2018 An Act to provide for the maintenance of certain essential "
        "services and the normal life of the community.")
    # The head and its marginal note stay in the text: nothing is cut out or rewritten.
    assert rows[2]["full_text"] == (
        "2. Definitions.—In this Act, unless the context otherwise requires, essential service means any "
        "service declared by the State Government to be an essential service.")
    assert {(s["work_id"], s["language"]) for s in rows} == {("in-mh/act/2018/18", "en")}


def test_letter_suffixed_sections_and_a_head_run_into_the_enacting_formula(built: BuildOutput) -> None:
    doc = "in-kl/act/2001/7/doc/13000-2"
    rows = rows_of(built, doc)
    assert [(s["id"], s["section_number"], s["heading"]) for s in rows] == [
        (f"{doc}/~preamble", None, None),
        (f"{doc}/~sec_1", "1", None),  # its marginal note is on lines of its own
        (f"{doc}/~sec_2", "2", "Definitions."),
        (f"{doc}/~sec_2a", "2A", "Port officers."),
        (f"{doc}/~sec_2b", "2B", "Duties of port officers."),
        (f"{doc}/~sec_3", "3", "Fees."),
    ]
    # Gazette layout: section 1 starts mid-line, after "as follows:—".
    assert rows[0]["full_text"].endswith("Republic of India as follows:—")
    assert rows[1]["full_text"].startswith("1. (1) This Act may be called the Kerala Ports Act, 2001. Short title and")


def test_a_noisy_ocr_act_stays_one_document_row(built: BuildOutput) -> None:
    # "l. Short tit1e" and "2. Definiti0ns" run on in one OCR line: no reliable chain of heads.
    doc = "in-mh/act/2018/18/doc/16400"
    assert [(s["id"], s["structural_unit"], s["section_number"], s["heading"]) for s in rows_of(built, doc)] == [
        (f"{doc}/~document", "document", None, None)]


def test_documents_and_works_carry_their_segmentation_and_section_count(built: BuildOutput) -> None:
    got = {d["document_id"]: (d["segmentation"], d["section_count"]) for d in built.table(DOCUMENTS)}
    assert got == {
        MH: ("segmented", 3),
        "in-mh/act/2018/18/doc/16400": ("unsegmented", 0),
        "in-jk/act/1983/5/doc/16494": ("segmented", 2),  # Devanagari: "1. ...।—"
        "in-ap/act/1960/2/doc/9000": (None, 0),  # legacy_font: no text published
        "in-dh/regulation/1990/3/doc/12000": (None, 0),
        "in-kl/act/2001/7/doc/13000": (None, 0),
        "in-kl/act/2001/7/doc/13000-2": ("segmented", 5),
        "in-up/act/2011/3/doc/14000": ("segmented", 2),
        "in-ga/ordinance/2020/1/doc/15000": (None, 0),
    }
    # A work's section_count is its most-segmented document's: its documents are versions, not parts.
    assert {w["work_id"]: w["section_count"] for w in built.table("indian_state_acts.parquet")} == {
        "in-ap/act/1960/2": 0, "in-dh/regulation/1990/3": 0, "in-ga/ordinance/2020/1": 0,
        "in-jk/act/1983/5": 2, "in-kl/act/2001/7": 5, "in-kl/rule/2001/7": 0, "in-mh/act/2018/18": 3,
        "in-mp/act/2011/259": 0, "in-up/act/2011/3": 2}


def test_documents_record_the_length_of_the_text_their_rows_tile(built: BuildOutput) -> None:
    chars = {d["document_id"]: d["text_chars"] for d in built.table(DOCUMENTS)}
    # MH: a preamble and 3 sections, each cut at a line start: one space dropped at each of 3 cuts.
    assert chars[MH] == sum(len(s["full_text"]) for s in rows_of(built, MH)) + 3
    # KL: section 1 is run into the enacting formula, cut without a space (4 of 5 cuts drop one).
    kl = "in-kl/act/2001/7/doc/13000-2"
    assert chars[kl] == sum(len(s["full_text"]) for s in rows_of(built, kl)) + 4
    # No extracted text: nothing tiled.
    assert chars["in-ap/act/1960/2/doc/9000"] is None
    assert chars["in-kl/act/2001/7/doc/13000"] is None


def test_section_rows_carry_their_documents_jurisdiction(built: BuildOutput) -> None:
    assert {(s["document_id"].split("/doc/")[0], s["jurisdiction"]) for s in built.table(SECTIONS)} == {
        ("in-jk/act/1983/5", "IN-JK"), ("in-kl/act/2001/7", "IN-KL"), ("in-mh/act/2018/18", "IN-MH"),
        ("in-up/act/2011/3", "IN-UP")}


def test_manifest_census_gives_the_segmented_share_per_jurisdiction(built: BuildOutput) -> None:
    census = built.manifest()["coverage"]["state_act_sections"]
    # Sections MH 3 + JK 2 + KL 5 + UP 2, their 4 preambles, and the noisy MH document whole.
    assert census["rows"] == len(built.table(SECTIONS)) == 17
    assert census["structural_unit"] == {"document": 1, "preamble": 4, "section": 12}
    # Documents with extracted text: 5, of which 4 segmented.
    assert (census["documents"], census["segmented"], census["segmented_share"]) == (5, 4, 0.8)
    assert census["by_jurisdiction"] == {
        "IN-JK": {"documents": 1, "segmented": 1, "segmented_share": 1.0},
        "IN-KL": {"documents": 1, "segmented": 1, "segmented_share": 1.0},
        "IN-MH": {"documents": 2, "segmented": 1, "segmented_share": 0.5},
        "IN-UP": {"documents": 1, "segmented": 1, "segmented_share": 1.0},
    }


def test_the_sections_pass_the_validator(built: BuildOutput) -> None:
    result = run_validator(built.dir)
    assert result.returncode == 0, result.stdout
    assert f"{SECTIONS} matches state_act_section.schema.json" in result.stdout


def drop_ordinal(rows: list[dict], document_id: str, ordinal: int) -> list[dict]:
    return [s for s in rows if not (s["document_id"] == document_id and s["ordinal"] == ordinal)]


@pytest.mark.parametrize(("name", "mutate", "message"), [
    (SECTIONS, lambda rows: [*rows, {**rows[0], "id": "in-mh/act/2018/18/doc/1/~document", "ordinal": 1,
                                     "document_id": "in-mh/act/2018/18/doc/1", "structural_unit": "document",
                                     "section_number": None, "slug": None}],
     "in-mh/act/2018/18/doc/1/~document: document_id in-mh/act/2018/18/doc/1 is not a document"),
    (SECTIONS, lambda rows: [s for s in rows if s["document_id"] != "in-mh/act/2018/18/doc/16400"],
     "in-mh/act/2018/18/doc/16400: text_status extracted but 0 section rows"),
    (DOCUMENTS, lambda rows: [{**d, "text_status": "no_text_layer"} if d["document_id"] == MH else d for d in rows],
     f"{MH}: text_status no_text_layer but 4 section rows"),
    (SECTIONS, lambda rows: drop_ordinal(rows, MH, 3),
     f"{MH}: section row ordinals are [1, 2, 4], not 1..3"),
    (DOCUMENTS, lambda rows: [{**d, "section_count": 2} if d["document_id"] == MH else d for d in rows],
     f"{MH}: segmentation segmented, section_count 2 but 3 section rows"),
    (SECTIONS, lambda rows: [{**s, "work_id": "in-kl/act/2001/7"} if s["document_id"] == MH else s for s in rows],
     f"{MH}/~preamble: work_id in-kl/act/2001/7 is not its document's in-mh/act/2018/18"),
    (WORKS, lambda rows: [{**w, "section_count": 9} if w["work_id"] == "in-mh/act/2018/18" else w for w in rows],
     "in-mh/act/2018/18: section_count 9 but its most-segmented document has 3"),
    # Text conservation: a row that lost its last word, or a text_chars the rows do not add up to.
    (SECTIONS, lambda rows: [{**s, "full_text": s["full_text"].rsplit(" ", 1)[0]} if s["id"] == f"{MH}/~sec_2"
                             else s for s in rows],
     f"{MH}: section rows hold "),
    (DOCUMENTS, lambda rows: [{**d, "text_chars": d["text_chars"] + 10} if d["document_id"] == MH else d
                              for d in rows],
     f"{MH}: section rows hold "),
])
def test_the_validator_rejects_inconsistent_sections(built: BuildOutput, tmp_path: Path, name: str,
                                                     mutate: Callable[[list[dict]], list[dict]],
                                                     message: str) -> None:
    result = run_validator(corrupt_output(built, tmp_path / "bad", name, mutate).dir)
    assert result.returncode == 1
    assert message in result.stdout


def test_a_sections_file_over_the_size_limit_is_partitioned_by_jurisdiction(built: BuildOutput,
                                                                             tmp_path: Path) -> None:
    input_dir = write_input_dir(load_fixture_rows(), tmp_path / "in")
    run_build(input_dir, tmp_path / "out", extra_args=["--max-file-bytes", "1"])
    out = BuildOutput(tmp_path / "out")
    files = out.manifest()["files"]
    parts = ["IN-JK", "IN-KL", "IN-MH", "IN-UP"]
    assert SECTIONS not in files and not (out.dir / SECTIONS).exists()
    assert [f for f in files if f.startswith("indian_state_act_sections/")] == [
        f"indian_state_act_sections/{code}.parquet" for code in parts]
    rows = [s for code in parts for s in out.table(f"indian_state_act_sections/{code}.parquet")]
    assert {s["id"] for s in out.table("indian_state_act_sections/IN-KL.parquet")} == {
        s["id"] for s in built.table(SECTIONS) if s["work_id"].startswith("in-kl/")}
    assert rows == built.table(SECTIONS)  # the same rows, in the same order
    # Only a table with a partition key is split: the others stay whole.
    assert DOCUMENTS in files
    result = run_validator(out.dir)
    assert result.returncode == 0, result.stdout
    assert f"{SECTIONS} matches state_act_section.schema.json" in result.stdout


def test_every_extracted_text_appears_exactly_once(built: BuildOutput) -> None:
    texts = {path.stem: json.loads(path.read_text(encoding="utf-8"))["text"]
             for path in (MIRROR_DIR / "texts").glob("*.json")}
    for d in built.table(DOCUMENTS):
        rows = rows_of(built, d["document_id"])
        if d["text_status"] != "extracted":
            assert rows == [], d["document_id"]
            continue
        assert [s["ordinal"] for s in rows] == list(range(1, len(rows) + 1))
        # The rows tile the whitespace-normalised text (every run is one space):
        # consecutive slices of it, apart only by the one space at a cut, if any.
        normalised, at = " ".join(texts[d["source_sha256"]].split()), 0
        for s in rows:
            at += normalised[at] == " " if at else 0
            assert normalised.startswith(s["full_text"], at), s["id"]
            at += len(s["full_text"])
        assert at == len(normalised), d["document_id"]
