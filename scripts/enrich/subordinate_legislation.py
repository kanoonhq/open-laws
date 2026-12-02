"""
subordinate_legislation stage (spec #20, ticket #24): a catalogue (metadata,
no text) of the rules, notifications, circulars, regulations, orders,
ordinances and statutes India Code lists under an Act: every other_links entry
of every mirror record, as subordinate_legislation.parquet.

- One row per distinct (parent, PDF sha256, category, date, title): the same
  link listed by several batches of a record, or by several records of one
  work, is one item.
- id = {parent_id}~{category}/{sha256[:16]}, with -2, -3, ... for further
  items of the same parent, category and PDF (ordered by date, then title).
- A State record's parent is its indian_state_acts work (parent_work_id). Any
  other record with metadata is a Central Act: Act Year / Act Number give
  in-central/act/{year}/{number}, resolved to indian_central_acts.act_id
  (A{year}-{number}) when that Act is in the corpus, else parent_act_id is null
  and only parent_title identifies it.
- issued_date is the ISO form of the DD-MM-YYYY date, null when it is not one
  calendar date (e.g. a bare year).
- Provenance: pdf_url (India Code ViewFileUploaded), mirror_url (archive.org)
  and source_sha256 (from the mirror's pdfs/{sha256}.pdf name).
"""

from __future__ import annotations

import re
from collections.abc import Mapping

import pyarrow as pa
from crawlers.mirror import is_state, mirror_url, pdf_sha256

from enrich import MIRROR_RECORDS, Coverage, DerivedTable, Row, Rows, unique_ids
from enrich.state_acts import V040, counts, parse_date, state_works

FILE = "subordinate_legislation.parquet"
CENTRAL_ACTS = "indian_central_acts.parquet"
CENTRAL = "IN-CENTRAL"
CATEGORIES = ("Notifications", "Rules", "Circulars", "Regulations", "Orders", "Ordinances", "Statutes")
NUMBER = re.compile(r"0*(\d+)")

STRING = pa.string()
SCHEMA = pa.schema([
    ("id", STRING), ("parent_jurisdiction", STRING), ("parent_work_id", STRING), ("parent_act_id", STRING),
    ("parent_title", STRING), ("category", STRING), ("issued_date", STRING), ("title", STRING),
    ("pdf_url", STRING), ("mirror_url", STRING), ("source_sha256", STRING),
])


def central_parent(metadata: Row, act_ids: set[str]) -> tuple[str, str | None]:
    """(parent_id, act_id or None) of a Central record from Act Year / Act Number."""
    year, number = NUMBER.fullmatch(metadata.get("Act Year") or ""), NUMBER.fullmatch(metadata.get("Act Number") or "")
    if year is None or number is None:
        raise ValueError(f"Central mirror record without a numeric Act Year/Act Number: {metadata.get('Short Title')}")
    act_id = f"A{year[1]}-{number[1]}"
    return f"in-central/act/{year[1]}/{number[1]}", act_id if act_id in act_ids else None


def parents(tables: Mapping[str, Rows]) -> list[tuple[Row, Row]]:
    """(record, parent fields) for every mirror record with other_links and metadata."""
    state_parent = {r["id"]: {"parent_id": work_id, "parent_jurisdiction": code, "parent_work_id": work_id,
                              "parent_act_id": None, "parent_title": records[0]["metadata"]["Short Title"]}
                    for work_id, code, records in state_works(tables) for r in records}
    act_ids = {a["act_id"] for a in tables[CENTRAL_ACTS]}
    out = []
    for r in tables[MIRROR_RECORDS]:
        if not (r.get("other_links") and r["metadata"]):
            continue
        if is_state(r):
            out.append((r, state_parent[r["id"]]))
        else:
            parent_id, act_id = central_parent(r["metadata"], act_ids)
            out.append((r, {"parent_id": parent_id, "parent_jurisdiction": CENTRAL, "parent_work_id": None,
                            "parent_act_id": act_id, "parent_title": r["metadata"]["Short Title"]}))
    return out


def build(tables: Mapping[str, Rows]) -> Rows:
    distinct: dict[tuple[str, str, str, str, str], Row] = {}
    for record, parent in parents(tables):
        for link in record["other_links"]:
            category, sha = link["section"], pdf_sha256(link.get("gcs_link"))
            if category not in CATEGORIES:
                raise ValueError(f"mirror record {record['id']}: unknown other_links section {category!r}")
            if sha is None:
                raise ValueError(f"mirror record {record['id']}: other_links entry without a PDF: {link}")
            key = (parent["parent_id"], category, sha, link.get("date") or "", link.get("title") or "")
            distinct.setdefault(key, {
                **{k: v for k, v in parent.items() if k != "parent_id"}, "category": category,
                "issued_date": parse_date(link.get("date")), "title": link.get("title"),
                "pdf_url": link.get("pdf_link"), "mirror_url": mirror_url(sha), "source_sha256": sha,
            })
    keys = sorted(distinct)
    ids = unique_ids(f"{parent_id}~{category.lower()}/{sha[:16]}" for parent_id, category, sha, _, _ in keys)
    return [{"id": item_id, **distinct[key]} for item_id, key in zip(ids, keys, strict=True)]


def coverage(rows: Rows) -> Coverage:
    by_jurisdiction: dict[str, Rows] = {}
    for i in rows:
        by_jurisdiction.setdefault(i["parent_jurisdiction"], []).append(i)
    central: dict[str, bool] = {}
    for i in rows:
        if i["parent_jurisdiction"] == CENTRAL:
            central[i["id"].split("~")[0]] = i["parent_act_id"] is not None
    return {"subordinate_legislation": {
        "items": len(rows),
        "category": counts(i["category"] for i in rows),
        "issued_date_unknown": sum(i["issued_date"] is None for i in rows),
        "central_parents": len(central),
        "central_parents_resolved": sum(central.values()),
        "central_items_resolved": sum(i["parent_act_id"] is not None for i in rows),
        "by_parent_jurisdiction": {code: {"items": len(items), "category": counts(i["category"] for i in items)}
                                   for code, items in sorted(by_jurisdiction.items())},
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="subordinate_item.schema.json", build=build,
                     coverage=coverage, since=V040)
