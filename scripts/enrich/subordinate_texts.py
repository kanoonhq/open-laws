"""
subordinate_texts stage (v0.6.0): the machine-extracted text of the PDFs that
subordinate_legislation.parquet lists (rules, notifications, circulars, ...),
as subordinate_legislation_texts.parquet: one row per distinct PDF, joined to
its items on source_sha256.

- A PDF is listed when it has a text record (texts/{sha256}.json, from
  scripts/extract_mirror_texts.py --select subordinate). Unlike the State Act
  documents, a PDF without one does not fail the build: the subordinate PDFs
  are fetched separately (scripts/crawlers/mirror.py --select subordinate), and
  coverage counts the PDFs still without a text record.
- text_source, text_status and language are classified exactly as for State
  Act documents (enrich/state_act_documents.classify_text).
- text is the whitespace-normalised text (enrich/segment.normalise), null
  unless text_status is extracted; text_chars is its length. Subordinate texts
  are not segmented into sections.
- item_count is the number of subordinate items that list the PDF, and
  parent_jurisdictions the sorted, distinct parent_jurisdiction of those
  items: one code for almost every PDF, several when the same PDF is listed
  under Acts of more than one jurisdiction (e.g. a Central Act and a State one).
- A file over the build's size limit is partitioned by the first hex digit of
  source_sha256.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping

import pyarrow as pa
from crawlers.mirror import mirror_url

from enrich import MIRROR_TEXTS, V060, Coverage, DerivedTable, Rows, counts
from enrich import segment as segmenter
from enrich import subordinate_legislation as subordinate_stage
from enrich.state_act_documents import classify_text, extractor_of
from enrich.state_acts import INT32, STRING

FILE = "subordinate_legislation_texts.parquet"

SCHEMA = pa.schema([
    ("source_sha256", STRING), ("parent_jurisdictions", pa.list_(STRING)), ("item_count", INT32),
    ("pages", INT32), ("producer", STRING),
    ("creator", STRING), ("extractor", STRING), ("text_source", STRING), ("text_status", STRING),
    ("language", STRING), ("text_chars", INT32), ("text", STRING), ("mirror_url", STRING),
])


def build(tables: Mapping[str, Rows]) -> Rows:
    texts = {t["sha256"]: t for t in tables[MIRROR_TEXTS]}
    items = Counter(i["source_sha256"] for i in tables[subordinate_stage.FILE])
    jurisdictions: defaultdict[str, set[str]] = defaultdict(set)
    for i in tables[subordinate_stage.FILE]:
        jurisdictions[i["source_sha256"]].add(i["parent_jurisdiction"])
    rows = []
    for sha in sorted(items.keys() & texts.keys()):
        record = texts[sha]
        classified = classify_text(record)
        del classified["is_art_348_translation"]
        text = segmenter.normalise(record["text"]) if classified["text_status"] == "extracted" else None
        rows.append({
            "source_sha256": sha, "parent_jurisdictions": sorted(jurisdictions[sha]),
            "item_count": items[sha], "pages": record.get("pages"),
            "producer": record.get("producer"), "creator": record.get("creator"),
            "extractor": extractor_of(record), **classified,
            "text_chars": None if text is None else len(text), "text": text, "mirror_url": mirror_url(sha),
        })
    return rows


def coverage(rows: Rows) -> Coverage:
    return {"subordinate_texts": {
        "pdfs": len(rows),
        "items_covered": sum(r["item_count"] for r in rows),
        "text_source": counts(r["text_source"] for r in rows),
        "text_status": counts(r["text_status"] for r in rows),
        "language": counts(r["language"] for r in rows),
        "shared_across_jurisdictions": sum(len(r["parent_jurisdictions"]) > 1 for r in rows),
        "by_parent_jurisdiction": counts(j for r in rows for j in r["parent_jurisdictions"]),
        "text_chars": sum(r["text_chars"] or 0 for r in rows),
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="subordinate_text.schema.json", build=build,
                     coverage=coverage, since=V060, partition=lambda row: row["source_sha256"][0])
