"""
regulator_instruments stage (v0.9.0): the instruments regulators published in
the Gazette of India (regulations, rules, orders, notifications), one row per
gazette item, from tables[REGULATOR_ITEMS] (scripts/crawlers/regulators.py:
the regulators of curated/regulators.csv, from Public Resource's archive.org
mirror of egazette.gov.in) and their text records.

- title: the instrument's own name from its text ("These regulations may be
  called the Securities and Exchange Board of India (Listing Obligations and
  Disclosure Requirements) (Amendment) Regulations, 2024"), else the gazette's
  Subject, else null.
- instrument_type: draft when the text publishes a draft for objections; else
  the kind its title ends in (regulations, rules, order, scheme, guidelines,
  bye_laws, code); else notification.
- text_source, text_status and language are classified as for State Act
  documents (enrich/state_act_documents.classify_text); text is the
  whitespace-normalised text, null unless text_status is extracted.
- id: {regulator}:{gazette_id or the archive.org item id}, -2, -3, ... when
  repeated (in gazette date, then id order).
- A file over the build's size limit is partitioned by the first hex digit of
  source_sha256.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Mapping
from pathlib import Path

import pyarrow as pa

from enrich import CURATED_DIR, V090, Coverage, DerivedTable, Row, Rows, counts, gazette_id, unique_ids
from enrich import segment as segmenter
from enrich.state_act_documents import classify_text, extractor_of
from enrich.state_acts import INT32, STRING

FILE = "regulator_instruments.parquet"
REGULATOR_ITEMS = "regulator_items"  # ok lines of items.jsonl
REGULATOR_TEXTS = "regulator_texts"  # their text records
REGULATORS_CSV = "regulators.csv"
KINDS = r"Regulations|Rules|Order|Scheme|Guidelines|Bye-?laws|Code"
OWN_TITLE = re.compile(
    rf"(?:These|This)\s+(?:regulations?|rules|order|scheme|guidelines|bye-?laws|code)\s+(?:may|shall)\s+be\s+called\s+"
    rf"(?:as\s+)?(?:the\s+)?(.{{5,300}}?(?:{KINDS}),?\s*(?:\(\s*\w+\s*\)\s*)?,?\s*\d{{4}})", re.IGNORECASE | re.DOTALL)
DRAFT = re.compile(r"\bdraft\s+(?:of\s+)?(?:certain\s+)?(?:the\s+)?(?:regulations|rules)\b.{0,300}?"
                   r"(?:objections|suggestions)", re.IGNORECASE | re.DOTALL)
KIND_OF = {"regulations": "regulations", "rules": "rules", "order": "order", "scheme": "scheme",
           "guidelines": "guidelines", "bye-laws": "bye_laws", "byelaws": "bye_laws", "code": "code"}
HEAD_CHARS = 20000

SCHEMA = pa.schema([
    ("id", STRING), ("regulator", STRING), ("regulator_name", STRING), ("statute", STRING),
    ("gazette_date", STRING), ("gazette_id", STRING), ("title", STRING), ("instrument_type", STRING),
    ("subject", STRING), ("pages", INT32), ("extractor", STRING), ("text_source", STRING), ("text_status", STRING),
    ("language", STRING), ("text_chars", INT32), ("text", STRING), ("source_url", STRING), ("pdf_url", STRING),
    ("egazette_url", STRING), ("source_sha256", STRING),
])


def read_regulators(curated_dir: Path = CURATED_DIR) -> dict[str, dict[str, str]]:
    lines = (curated_dir / REGULATORS_CSV).read_text(encoding="utf-8").splitlines()
    return {r["code"]: r for r in csv.DictReader(line for line in lines if not line.startswith("#"))}


def own_title(text: str) -> str | None:
    m = OWN_TITLE.search(" ".join(text[:HEAD_CHARS * 2].split()))
    if not m:
        return None
    title = m[1].strip(" ,.")
    if title.count("(") != title.count(")"):  # OCR noise or a margin note interleaved
        return None
    return title[0].upper() + title[1:] if title.lower().startswith("the ") else f"The {title}"


def instrument_type(text: str, title: str | None) -> str:
    if DRAFT.search(" ".join(text[:HEAD_CHARS].split())):
        return "draft"
    if title and (m := re.search(rf"({KINDS}),?\s*(?:\(\s*\w+\s*\)\s*)?,?\s*\d{{4}}$", title, re.IGNORECASE)):
        return KIND_OF.get(m[1].lower(), "notification")
    return "notification"


def build(tables: Mapping[str, Rows]) -> Rows:
    items = tables.get(REGULATOR_ITEMS, [])
    if not items:
        return []
    regulators = read_regulators()
    texts = {t["sha256"]: t for t in tables.get(REGULATOR_TEXTS, [])}
    items = sorted(({**i, "gazette_id": gazette_id(i["gazette_id"])} for i in items),
                   key=lambda i: (i["date"], i["gazette_id"] or i["identifier"], i["sha256"]))
    rows: Rows = []
    for item in items:
        record = texts.get(item["sha256"]) or {"text": None}
        classified = classify_text(record)
        del classified["is_art_348_translation"]
        raw = record.get("text") or ""
        title = own_title(raw) if classified["text_status"] == "extracted" else None
        text = segmenter.normalise(raw) if classified["text_status"] == "extracted" else None
        regulator = regulators[item["regulator"]]
        rows.append({
            "regulator": item["regulator"], "regulator_name": regulator["name"], "statute": regulator["statute"],
            "gazette_date": item["date"] or None, "gazette_id": item["gazette_id"],
            "title": title or item["subject"] or None,
            "instrument_type": instrument_type(raw, title) if text else "notification",
            "subject": item["subject"] or None, "pages": record.get("pages"), "extractor": extractor_of(record),
            **classified, "text_chars": None if text is None else len(text), "text": text,
            "source_url": item["listing_url"], "pdf_url": item["pdf_url"], "egazette_url": item["egazette_url"],
            "source_sha256": item["sha256"],
        })
    ids = unique_ids(f"{r['regulator']}:{(r['gazette_id'] or r['source_url'].rsplit('/', 1)[-1]).lower()}"
                     for r in rows)
    return [{"id": row_id, **{k: r[k] for k in SCHEMA.names if k != "id"}} for row_id, r in zip(ids, rows, strict=True)]


def coverage(rows: Rows) -> Coverage:
    return {"regulator_instruments": {
        "items": len(rows),
        "by_regulator": counts(r["regulator"] for r in rows),
        "instrument_type": counts(r["instrument_type"] for r in rows),
        "text_status": counts(r["text_status"] for r in rows),
        "with_own_title": sum(r["title"] is not None and r["title"] != r["subject"] for r in rows),
        "text_chars": sum(r["text_chars"] or 0 for r in rows),
    }}


def partition(row: Row) -> str:
    return row["source_sha256"][0]


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="regulator_instrument.schema.json", build=build,
                     coverage=coverage, since=V090, partition=partition)
