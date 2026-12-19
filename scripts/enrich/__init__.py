"""
Enrichment stages for the v0.2.0 build (scripts/build_dataset.py).

Each stage module is a pure function over row lists and declares the columns
it adds:

  FIELDS: list[pa.Field]                      appended to the table's v0.1.1 schema
  enrich(...) -> tuple[Rows, Coverage]        enriched rows + manifest coverage

The build merges every stage's Coverage into manifest["coverage"]; stages
must use distinct top-level keys.

Derived tables (v0.3.0) are new output tables rather than new columns. Each
is one stage module that defines a module-level DerivedTable and is listed
once in enrich/registry.py. The registry entry is enough for the build to
write the table and its coverage, and for validate.py to check it against its
JSON schema and recompute that coverage. Invariants specific to one table
(e.g. contiguous section-version intervals, references that must resolve)
are not covered by the registry: they are written in validate.py.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa

Row = dict[str, Any]
Rows = list[Row]
Coverage = dict[str, Any]
# Hand-maintained inputs (CSV/JSON, one source URL per row), reviewed like code.
CURATED_DIR = Path(__file__).resolve().parents[2] / "curated"
# tables[BUILD_INFO] is one row {"export_timestamp", "version"}: the build's
# fixed --timestamp and version, for derived tables that record provenance.
# It is a build input, not an output table.
BUILD_INFO = "build_info"
# The India Code mirror (spec #20), read from --mirror-dir: tables[MIRROR_RECORDS]
# is every metadata record of meta/*.jsonl in file order, tables[MIRROR_TEXTS]
# every text record texts/{sha256}.json in sha256 order. Build inputs, not outputs.
MIRROR_RECORDS = "mirror_records"
MIRROR_TEXTS = "mirror_texts"
# Central Acts and the Constitution from outside the mirror (v0.7.0), read from
# --gazette-dir: tables[GAZETTE_RECORDS] is every ok line of each dir's
# acts.jsonl (source, year, title, pdf_url, listing_url, sha256, ...) in
# sha256 order; their text records join tables[MIRROR_TEXTS].
GAZETTE_RECORDS = "gazette_records"
# The first dataset version with the State Act and subordinate tables (spec #20).
V040 = (0, 4, 0)
# The first with the Central supplement: mirror Central Acts the v0.1.1 corpus lacks.
V050 = (0, 5, 0)
# The first with the text of the subordinate legislation PDFs.
V060 = (0, 6, 0)
# The first with Central Acts after mid-2024 (PRS) and the Constitution.
V070 = (0, 7, 0)
# The first with the Constitution's amendment events and OCR in the other Indic scripts.
V090 = (0, 9, 0)


@dataclass(frozen=True)
class DerivedTable:
    """One derived output table.

    build(tables) is pure: `tables` maps file name -> rows for the enriched
    v0.2.0 tables (table_files.py names) and every derived table listed before
    this one in the registry. Curated inputs are read from CURATED_DIR.
    coverage(rows) gives the table's manifest coverage from its own rows, so
    the validator can recompute it; its keys must not clash with other stages.
    since is the first dataset version that ships the table: the validator
    requires it in the manifest from that version on. partition, when given,
    names a row's part (e.g. its jurisdiction code): a file over the build's
    size limit (spec #20 Size: 50 MB) is written as {stem}/{part}.parquet
    instead, one file per part (table_files.table_files lists them).
    """

    file: str  # output parquet file name, e.g. amendment_events.parquet
    schema: pa.Schema  # arrow schema: the file's columns, in order
    json_schema: str  # file name in schemas/
    build: Callable[[Mapping[str, Rows]], Rows]
    coverage: Callable[[Rows], Coverage]
    since: tuple[int, int, int] = (0, 3, 0)
    partition: Callable[[Row], str] | None = None


GAZETTE_ID = re.compile(r"\b[A-Z]{2}-[A-Z]{2,3}-[A-Z]-\d{8}-\d+\b")  # e.g. CG-DL-E-16082024-256436


def gazette_id(value: str | None) -> str | None:
    """The e-Gazette ID in an archive.org description's Gazette ID field, or
    None: the field also reads "NOT available ( 149052 )" or carries page
    residue ("CG-MH-E-09012020-215233 Download: gvGazette$ctl04$...")."""
    found = GAZETTE_ID.search(value or "")
    return found[0] if found else None


def unique_ids(bases: Iterable[str]) -> list[str]:
    """Each base id in order, with -2, -3, ... appended to repeats, so ids stay
    unique and stable across rebuilds of the same rows."""
    used: set[str] = set()
    ids = []
    for base in bases:
        row_id, n = base, 1
        while row_id in used:
            n += 1
            row_id = f"{base}-{n}"
        used.add(row_id)
        ids.append(row_id)
    return ids


def counts(values: Iterable[str | None]) -> dict[str, int]:
    """Sorted counts; None counts as "none"."""
    return dict(sorted(Counter("none" if v is None else v for v in values).items()))


def group_by(rows: Rows, column: str) -> dict[str, Rows]:
    """The rows grouped by one column's value (e.g. a jurisdiction code), in value order."""
    groups: dict[str, Rows] = {}
    for row in rows:
        groups.setdefault(row[column], []).append(row)
    return dict(sorted(groups.items()))
