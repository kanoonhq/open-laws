"""subordinate_legislation (ticket #24, spec #20): the catalogue of every
other_links entry (rules, notifications, circulars, ...) of the India Code
mirror records (tests/fixtures/mirror), attached to its parent State work or
Central Act, built into subordinate_legislation.parquet."""

from __future__ import annotations

import shutil
from pathlib import Path

from conftest import MIRROR_DIR, BuildOutput, load_fixture_rows, run_build, run_validator, write_input_dir

TABLE = "subordinate_legislation.parquet"
MH = "in-mh/act/2018/18"


def items(output: BuildOutput) -> dict[str, dict]:
    return {i["id"]: i for i in output.table(TABLE)}


def test_one_item_per_distinct_link_of_a_parent(built: BuildOutput) -> None:
    # The MH notification is listed by two batches of one item: one row. The
    # Rules PDF is listed under both PDFs of the work, once more with another
    # title: two rows, the second id suffixed.
    assert sorted(items(built)) == [
        "in-central/act/1860/45~notifications/3434343434343434",
        "in-central/act/1999/99~circulars/b1b1b1b1b1b1b1b1",
        f"{MH}~notifications/a1a1a1a1a1a1a1a1",
        f"{MH}~rules/a2a2a2a2a2a2a2a2",
        f"{MH}~rules/a2a2a2a2a2a2a2a2-2",
    ]


def parent(item: dict) -> tuple:
    return (item["parent_jurisdiction"], item["parent_work_id"], item["parent_act_id"], item["parent_title"])


def test_a_state_parent_is_its_work(built: BuildOutput) -> None:
    item = items(built)[f"{MH}~notifications/a1a1a1a1a1a1a1a1"]
    assert parent(item) == ("IN-MH", MH, None, "The Maharashtra Essential Services Maintenance Act, 2017")


def test_a_central_parent_resolves_on_act_year_and_number(built: BuildOutput) -> None:
    item = items(built)["in-central/act/1860/45~notifications/3434343434343434"]
    assert parent(item) == ("IN-CENTRAL", None, "A1860-45", "The Indian Penal Code, 1860")


def test_an_unresolved_central_parent_keeps_only_its_title(built: BuildOutput) -> None:
    item = items(built)["in-central/act/1999/99~circulars/b1b1b1b1b1b1b1b1"]
    assert parent(item) == ("IN-CENTRAL", None, None, "The Imaginary Fees Act, 1999")


def test_issued_date_is_iso_or_null(built: BuildOutput) -> None:
    dates = {i: r["issued_date"] for i, r in items(built).items()}
    assert dates[f"{MH}~notifications/a1a1a1a1a1a1a1a1"] == "2019-09-03"  # 03-09-2019, day first
    assert dates[f"{MH}~rules/a2a2a2a2a2a2a2a2"] is None  # a bare year: "2005"
    assert dates["in-central/act/1999/99~circulars/b1b1b1b1b1b1b1b1"] is None  # 31-02-2001: no such day


def test_items_with_one_pdf_are_told_apart_by_title(built: BuildOutput) -> None:
    got = {i: r["title"] for i, r in items(built).items() if "~rules/" in i}
    assert got == {
        f"{MH}~rules/a2a2a2a2a2a2a2a2": "The Maharashtra Essential Services Maintenance (Amendment) Rules",
        f"{MH}~rules/a2a2a2a2a2a2a2a2-2": "The Maharashtra Essential Services Maintenance Rules",
    }


def test_provenance_cites_india_code_and_the_mirror(built: BuildOutput) -> None:
    item = items(built)[f"{MH}~notifications/a1a1a1a1a1a1a1a1"]
    assert item["category"] == "Notifications"
    assert item["pdf_url"] == ("https://www.indiacode.nic.in/ViewFileUploaded?"
                               "path=AC_MH_49_1/notificationindividualfile/&file=a1a1.pdf")
    assert item["source_sha256"] == "a1" * 32
    assert item["mirror_url"] == f"https://archive.org/download/india-central-state-acts/pdfs-a1.zip/{'a1' * 32}.pdf"


def test_ids_do_not_depend_on_record_or_link_order(built: BuildOutput, tmp_path: Path) -> None:
    mirror = tmp_path / "mirror"
    shutil.copytree(MIRROR_DIR, mirror)
    for meta in (mirror / "meta").glob("*.jsonl"):
        lines = meta.read_text(encoding="utf-8").splitlines(keepends=True)
        meta.write_text("".join(reversed(lines)), encoding="utf-8")
    input_dir = write_input_dir(load_fixture_rows(), tmp_path / "in")
    run_build(input_dir, tmp_path / "out", mirror_dir=mirror)
    assert BuildOutput(tmp_path / "out").table(TABLE) == built.table(TABLE)


def test_subordinate_table_passes_the_validator(built: BuildOutput) -> None:
    result = run_validator(built.dir)
    assert result.returncode == 0, result.stdout
    assert f"{TABLE} matches subordinate_item.schema.json" in result.stdout


def test_manifest_census_per_category_and_parent_jurisdiction(built: BuildOutput) -> None:
    census = built.manifest()["coverage"]["subordinate_legislation"]
    assert census["items"] == 5
    assert census["category"] == {"Circulars": 1, "Notifications": 2, "Rules": 2}
    assert census["by_parent_jurisdiction"] == {
        "IN-CENTRAL": {"items": 2, "category": {"Circulars": 1, "Notifications": 1}},
        "IN-MH": {"items": 3, "category": {"Notifications": 1, "Rules": 2}},
    }
    assert (census["central_parents"], census["central_parents_resolved"]) == (2, 1)
    assert census["issued_date_unknown"] == 3  # both Rules ("2005") and the 31-02-2001 Circular


def test_a_central_parent_also_resolves_on_the_number_year_of_the_act() -> None:
    # The LLP Act, 2008 is Act 6 of 2009: India Code lists its rules under
    # Act Year 2009, the corpus keys it on its short-title year, A2008-6.
    from enrich.subordinate_legislation import central_index, central_parent

    index = central_index([{"act_id": "A2008-6", "act_number": "ACT NO. 6 OF 2009"},
                           {"act_id": "A1860-45", "act_number": "ACT NO. 45 OF 1860"}])
    assert central_parent({"Act Year": "2009", "Act Number": "6"}, index) == ("in-central/act/2008/6", "A2008-6")
    assert central_parent({"Act Year": "1860", "Act Number": "45"}, index) == ("in-central/act/1860/45", "A1860-45")
    assert central_parent({"Act Year": "1944", "Act Number": "1"}, index) == ("in-central/act/1944/1", None)
