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
dropped, duplicated or reworded. Documents without extracted text have no
rows. A file over the build's size limit is partitioned by jurisdiction,
indian_state_act_sections/{code}.parquet.
"""

from __future__ import annotations

from collections.abc import Mapping

import pyarrow as pa

from enrich import MIRROR_TEXTS, Coverage, DerivedTable, Row, Rows
from enrich import segment as segmenter
from enrich import state_acts as state_acts_stage

FILE = "indian_state_act_sections.parquet"
STRING, INT32 = pa.string(), pa.int32()
SCHEMA = pa.schema([
    ("id", STRING), ("work_id", STRING), ("document_id", STRING), ("section_number", STRING), ("slug", STRING),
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
            "document_id": document["document_id"], "section_number": seg.number, "slug": slug,
            "structural_unit": seg.unit, "heading": seg.heading, "full_text": seg.text, "ordinal": ordinal,
            "language": document["language"],
        })
    return rows


def build(tables: Mapping[str, Rows]) -> Rows:
    texts = {t["sha256"]: t["text"] for t in tables[MIRROR_TEXTS]}
    return [row for d in tables[state_acts_stage.DOCUMENTS_FILE] if d["text_status"] == "extracted"
            for row in section_rows(d, texts[d["source_sha256"]])]


def segmented_share(documents: dict[str, bool]) -> Coverage:
    """documents: document_id -> segmented."""
    segmented = sum(documents.values())
    return {"documents": len(documents), "segmented": segmented,
            "segmented_share": round(segmented / len(documents), 4) if documents else 0.0}


def coverage(rows: Rows) -> Coverage:
    """The share of documents with text that are segmented, overall and per
    jurisdiction (the work_id prefix: in-mh/... is IN-MH)."""
    segmented: dict[str, bool] = {}
    for s in rows:
        segmented[s["document_id"]] = segmented.get(s["document_id"], False) or s["structural_unit"] == "section"
    by_jurisdiction: dict[str, dict[str, bool]] = {}
    for document_id, is_segmented in segmented.items():
        by_jurisdiction.setdefault(jurisdiction(document_id), {})[document_id] = is_segmented
    return {"state_act_sections": {
        "rows": len(rows),
        "structural_unit": state_acts_stage.counts(s["structural_unit"] for s in rows),
        **segmented_share(segmented),
        "by_jurisdiction": {code: segmented_share(docs) for code, docs in sorted(by_jurisdiction.items())},
    }}


def jurisdiction(work_or_document_id: str) -> str:
    return work_or_document_id.split("/", 1)[0].upper()


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="state_act_section.schema.json", build=build,
                     coverage=coverage, since=state_acts_stage.V040,
                     partition=lambda row: jurisdiction(row["work_id"]))
