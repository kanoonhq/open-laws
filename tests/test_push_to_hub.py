"""push_to_hub.py (ticket #25): the dataset card uploaded with a release has
a config for every Parquet table in the manifest, and a partitioned table's
config reads all of its parts."""

from __future__ import annotations

import json
import re
import sys

import pytest
from conftest import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from push_to_hub import dataset_card  # noqa: E402

CARD = """---
license: cc0-1.0
configs:
- config_name: acts
  data_files: indian_central_acts.parquet
- config_name: state_sections
  data_files: indian_state_act_sections.parquet
---

# Card
"""


def test_a_whole_table_keeps_its_file() -> None:
    files = ["indian_central_acts.parquet", "indian_state_act_sections.parquet", "manifest.json"]
    assert dataset_card(CARD, files) == CARD


def test_a_partitioned_table_reads_all_its_parts() -> None:
    files = ["indian_central_acts.parquet", "indian_state_act_sections/IN-KL.parquet",
             "indian_state_act_sections/IN-MH.parquet"]
    card = dataset_card(CARD, files)
    assert "  data_files: indian_state_act_sections/*.parquet\n" in card
    assert "  data_files: indian_central_acts.parquet\n" in card


def test_a_table_without_a_config_is_refused() -> None:
    files = ["indian_central_acts.parquet", "indian_state_act_sections.parquet", "subordinate_legislation.parquet"]
    with pytest.raises(ValueError, match="subordinate_legislation.parquet has no dataset-card config"):
        dataset_card(CARD, files)


def test_the_repository_card_has_a_config_for_every_v090_table() -> None:
    readme = (ROOT / "DATASET_CARD.md").read_text(encoding="utf-8")
    files = ["indian_central_acts.parquet", "indian_central_act_sections.parquet", "central_act_footnotes.parquet",
             "criminal_law_mappings.parquet", "indian_act_section_versions.parquet", "amendment_events.parquet",
             "judicial_events.parquet", "jurisdictions.parquet", "state_amendments.parquet",
             "indian_state_acts.parquet", "indian_state_act_documents.parquet",
             "indian_state_act_sections/IN-MH.parquet", "subordinate_legislation.parquet",
             "indian_central_acts_supplement.parquet", "indian_central_act_supplement_documents.parquet",
             "indian_central_act_supplement_sections.parquet", "subordinate_legislation_texts/0.parquet",
             "regulator_instruments.parquet", "commencement_notifications.parquet", "amendment_clauses.parquet",
             "work_section_versions.parquet", "central_act_index.parquet", "constitution_amendment_events.parquet",
             "state_act_amendments.parquet"]
    card = dataset_card(readme, files)
    for config, data_files in [("state_acts", "indian_state_acts.parquet"),
                               ("state_documents", "indian_state_act_documents.parquet"),
                               ("state_sections", "indian_state_act_sections/*.parquet"),
                               ("subordinate", "subordinate_legislation.parquet"),
                               ("central_supplement", "indian_central_acts_supplement.parquet"),
                               ("central_supplement_sections", "indian_central_act_supplement_sections.parquet"),
                               ("subordinate_texts", "subordinate_legislation_texts/*.parquet"),
                               ("regulator_instruments", "regulator_instruments.parquet"),
                               ("commencements", "commencement_notifications.parquet"),
                               ("work_section_versions", "work_section_versions.parquet")]:
        assert f"- config_name: {config}\n  data_files: {data_files}\n" in card


def test_the_card_cites_the_manifest_version() -> None:
    card = (ROOT / "DATASET_CARD.md").read_text(encoding="utf-8")
    version = json.loads((ROOT / "data" / "manifest.json").read_text(encoding="utf-8"))["version"]
    assert f"Version **{version}**" in card
    assert f"version      = {{{version}}}" in card


def test_the_card_links_only_to_files_the_hub_holds() -> None:
    """Only the card, CHANGELOG.md, the manifest and the data go to the Hub, so
    any other link in the card must be absolute."""
    card = (ROOT / "DATASET_CARD.md").read_text(encoding="utf-8")
    relative = [link for link in re.findall(r"\]\(([^)#]+)", card)
                if "://" not in link and not link.startswith("mailto:")]
    assert set(relative) <= {"CHANGELOG.md"}, relative
