"""The dataset's file names and release constants, shared by build_dataset.py,
validate.py, extract_inputs.py, the enrich stages and the crawler."""

from __future__ import annotations

from collections.abc import Iterable

VERSION = "v0.5.0"  # the dataset (build) version; the crawler's User-Agent uses it too
V011_COMMIT = "7222593"  # the v0.1.1 release commit whose data/ tree is the build input
REPO_URL = "https://github.com/kanoonhq/open-laws"

ACTS = "indian_central_acts.parquet"
SECTIONS = "indian_central_act_sections.parquet"
FOOTNOTES = "central_act_footnotes.parquet"
MAPPINGS = "criminal_law_mappings.parquet"
ARCHIVE = "indian_central_acts_complete.jsonl.gz"
MAX_FILE_BYTES = 50 * 1024 * 1024  # a partitionable table over this is split into parts (spec #20 Size)


def partition_dir(name: str) -> str:
    """indian_state_act_sections.parquet -> indian_state_act_sections: the
    directory of a partitioned table's parts, {dir}/{part}.parquet."""
    return name.removesuffix(".parquet")


def table_files(listed: Iterable[str], name: str) -> list[str]:
    """The files holding table `name` among the listed (manifest) files: the
    file itself, or its parts in part order when it was partitioned."""
    listed = list(listed)
    if name in listed:
        return [name]
    return sorted(f for f in listed if f.startswith(partition_dir(name) + "/"))


def v011_source_url(file: str, row_id: str) -> str:
    """Permalink to one row of a frozen v0.1.1 input table: the provenance of
    rows parsed offline from the corpus (e.g. a section's text)."""
    return f"{REPO_URL}/blob/{V011_COMMIT}/data/{file}#{row_id}"
