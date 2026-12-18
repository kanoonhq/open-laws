"""
state_act_sections stage (spec #20, ticket #23): the text of every extracted
State Act document (indian_state_act_documents.parquet, text_status
extracted) as rows of indian_state_act_sections.parquet, segmented by
enrich/segment.py:

- a segmented document gives a preamble row (when text precedes section 1)
  and one row per section, id {document_id}/~sec_{slug};
- an unsegmented one gives a single document row, id {document_id}/~document.

Each document's rows, in ordinal order, tile its whitespace-normalised text
(consecutive slices, apart only by the one space at a cut): nothing is
dropped, duplicated or reworded (the documents table's text_chars is that
text's length). Documents without extracted text have no rows. The segmenter
is memoised, so the documents stage's segmentation of a text is reused here. A file over the build's size limit is partitioned by jurisdiction,
indian_state_act_sections/{code}.parquet.
"""

from __future__ import annotations

from collections.abc import Mapping

import pyarrow as pa

from enrich import MIRROR_TEXTS, V040, Coverage, DerivedTable, Row, Rows, counts, group_by
from enrich import segment as segmenter
from enrich import state_gazette
from enrich import state_acts as state_acts_stage

FILE = "indian_state_act_sections.parquet"
STRING, INT32 = pa.string(), pa.int32()
SCHEMA = pa.schema([
    ("id", STRING), ("work_id", STRING), ("document_id", STRING), ("jurisdiction", STRING), ("section_number", STRING), ("slug", STRING),
    ("structural_unit", STRING), ("heading", STRING), ("full_text", STRING), ("ordinal", INT32),
    ("language", STRING),
])


def section_rows(document: Row, text: str) -> Rows:
    rows = []
    for ordinal, seg in enumerate(segmenter.segment(text), start=1):
        slug = seg.number.lower() if seg.number else None
        suffix = f"sec_{slug}" if slug else seg.unit
        rows.append({
            "id": f"{document['document_id']}/~{suffix}", "work_id": document["work_id"],
            "document_id": document["document_id"], "jurisdiction": document["jurisdiction"],
            "section_number": seg.number, "slug": slug,
            "structural_unit": seg.unit, "heading": seg.heading, "full_text": seg.text, "ordinal": ordinal,
            "language": document["language"],
        })
    return rows


def build(tables: Mapping[str, Rows]) -> Rows:
    return document_sections(tables, tables[state_acts_stage.DOCUMENTS_FILE])


def document_sections(tables: Mapping[str, Rows], documents: Rows) -> Rows:
    """The section rows of every document with extracted text."""
    texts = {t["sha256"]: t["text"] for t in tables[MIRROR_TEXTS]}
    return [row for d in documents if d["text_status"] == "extracted"
            for row in section_rows(d, document_text(d, texts[d["source_sha256"]]))]


def document_text(document: Row, text: str) -> str:
    """A State Gazette document's own Act's part of the gazette text (several
    Acts may share one gazette); any other document's whole text."""
    if document["dspace_item"] is not None or document["jurisdiction"] == "IN-CENTRAL":  # India Code or Central
        return text
    _, _, year, number = document["work_id"].split("/")[:4]
    return state_gazette.act_text(text, year, number)


def segmented_share(documents: dict[str, bool]) -> Coverage:
    """documents: document_id -> segmented."""
    segmented = sum(documents.values())
    return {"documents": len(documents), "segmented": segmented,
            "segmented_share": round(segmented / len(documents), 4) if documents else 0.0}


def coverage(rows: Rows) -> Coverage:
    return {"state_act_sections": section_census(rows)}


def section_census(rows: Rows) -> Coverage:
    """The share of documents with text that are segmented, overall and per jurisdiction."""
    def segmented(rows: Rows) -> dict[str, bool]:
        documents: dict[str, bool] = {}
        for s in rows:
            documents[s["document_id"]] = documents.get(s["document_id"], False) or s["structural_unit"] == "section"
        return documents
    return {
        "rows": len(rows),
        "structural_unit": counts(s["structural_unit"] for s in rows),
        **segmented_share(segmented(rows)),
        "by_jurisdiction": {code: segmented_share(segmented(ss))
                            for code, ss in group_by(rows, "jurisdiction").items()},
    }


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="state_act_section.schema.json", build=build,
                     coverage=coverage, since=V040,
                     partition=lambda row: row["jurisdiction"])
