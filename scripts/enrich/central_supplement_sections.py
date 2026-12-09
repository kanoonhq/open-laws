"""
central_supplement_sections stage (v0.5.0): the machine-extracted text of
every Central supplement document with extracted text, as
indian_central_act_supplement_sections.parquet: segmented and tiled exactly as
the State Act section rows are (enrich/state_act_sections.py), with the same
columns.
"""

from __future__ import annotations

from collections.abc import Mapping

from enrich import V050, Coverage, DerivedTable, Rows
from enrich import state_act_sections as state_sections
from enrich.central_supplement import DOCUMENTS_FILE

FILE = "indian_central_act_supplement_sections.parquet"


def build(tables: Mapping[str, Rows]) -> Rows:
    return state_sections.document_sections(tables, tables[DOCUMENTS_FILE])


def coverage(rows: Rows) -> Coverage:
    return {"central_supplement_sections": state_sections.section_census(rows)}


TABLE = DerivedTable(file=FILE, schema=state_sections.SCHEMA, json_schema="state_act_section.schema.json",
                     build=build, coverage=coverage, since=V050)
