"""regulator_instruments (v0.9.0): regulators' gazetted instruments, built
from tests/fixtures/regulators."""

from __future__ import annotations

from conftest import BuildOutput

FILE = "regulator_instruments.parquet"


def test_each_fetched_item_is_a_row_with_its_own_title_and_kind(built: BuildOutput) -> None:
    rows = {r["id"]: r for r in built.table(FILE)}
    assert sorted(rows) == ["fssai:cg-dl-e-03112026-271000", "sebi:cg-mh-e-10122024-258700"]
    sebi = rows["sebi:cg-mh-e-10122024-258700"]
    assert sebi["title"] == ("The Securities and Exchange Board of India (Listing Obligations and Disclosure "
                             "Requirements) (Amendment) Regulations, 2024")
    assert (sebi["instrument_type"], sebi["regulator_name"], sebi["text_status"], sebi["language"]) == (
        "regulations", "Securities and Exchange Board of India", "extracted", "en")
    assert sebi["statute"] == "Securities and Exchange Board of India Act, 1992"
    assert rows["fssai:cg-dl-e-03112026-271000"]["instrument_type"] == "draft"


def test_coverage_counts_the_rows(built: BuildOutput) -> None:
    cov = built.manifest()["coverage"]["regulator_instruments"]
    assert cov["items"] == 2
    assert cov["by_regulator"] == {"fssai": 1, "sebi": 1}
