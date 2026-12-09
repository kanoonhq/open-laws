"""
central_supplement_documents stage (v0.5.0): one row per PDF of a Central
supplement work (enrich/central_supplement.py), as
indian_central_act_supplement_documents.parquet. Built, classified and
segmented exactly as the State Act documents are (enrich/state_act_documents.py),
with the same columns.
"""

from __future__ import annotations

from collections.abc import Mapping

from enrich import V050, Coverage, DerivedTable, Rows
from enrich import state_act_documents as state_documents
from enrich.central_supplement import DOCUMENTS_FILE, central_works

FILE = DOCUMENTS_FILE


def build(tables: Mapping[str, Rows]) -> Rows:
    return state_documents.document_rows(tables, central_works(tables), "Central supplement")


def coverage(rows: Rows) -> Coverage:
    return {"central_supplement_documents": state_documents.document_census(rows)}


TABLE = DerivedTable(file=FILE, schema=state_documents.SCHEMA, json_schema="state_act_document.schema.json",
                     build=build, coverage=coverage, since=V050)
