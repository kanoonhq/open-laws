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
  (A{year}-{number}, or else the Act whose act_number is {number} of {year}:
  the LLP Act, 2008 is A2008-6 but Act 6 of 2009) when that Act is in the
  corpus; else its parent_work_id is the Central supplement work
  (indian_central_acts_supplement) when there is one; else both are null and
  only parent_title identifies it.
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

from table_files import ACTS

from enrich import MIRROR_RECORDS, V040, Coverage, DerivedTable, Row, Rows, counts, group_by, unique_ids
from enrich import central_supplement as central_supplement_stage
from enrich.acts import act_id_for, work_id
from enrich.central_supplement import central_index
from enrich.state_acts import parse_date, state_works

FILE = "subordinate_legislation.parquet"
CENTRAL = "IN-CENTRAL"
CATEGORIES = ("Notifications", "Rules", "Circulars", "Regulations", "Orders", "Ordinances", "Statutes")
NUMBER = re.compile(r"0*(\d+)")

STRING = pa.string()
SCHEMA = pa.schema([
    ("id", STRING), ("parent_jurisdiction", STRING), ("parent_work_id", STRING), ("parent_act_id", STRING),
    ("parent_title", STRING), ("category", STRING), ("issued_date", STRING), ("title", STRING),
    ("pdf_url", STRING), ("mirror_url", STRING), ("source_sha256", STRING),
])


def central_parent(metadata: Row, index: Mapping[str, str], supplement: set[str]) -> Row:
    """parent_id, parent_act_id and parent_work_id of a Central record from
    Act Year / Act Number: the corpus Act (central_index), else the Central
    supplement work, else neither."""
    year, number = NUMBER.fullmatch(metadata.get("Act Year") or ""), NUMBER.fullmatch(metadata.get("Act Number") or "")
    if year is None or number is None:
        raise ValueError(f"Central mirror record without a numeric Act Year/Act Number: {metadata.get('Short Title')}")
    act_id = index.get(act_id_for(year[1], number[1]))
    parent_id = work_id(act_id or act_id_for(year[1], number[1]))
    return {"parent_id": parent_id, "parent_act_id": act_id,
            "parent_work_id": parent_id if act_id is None and parent_id in supplement else None}


def parents(tables: Mapping[str, Rows]) -> list[tuple[Row, Row]]:
    """(record, parent fields) for every mirror record with other_links and metadata."""
    state_parent = {r["id"]: {"parent_id": state_work_id, "parent_jurisdiction": code,
                              "parent_work_id": state_work_id, "parent_act_id": None,
                              "parent_title": records[0]["metadata"]["Short Title"]}
                    for state_work_id, code, records in state_works(tables) for r in records}
    index = central_index(tables[ACTS])
    supplement = {w["work_id"] for w in tables[central_supplement_stage.FILE]}
    out = []
    for r in tables[MIRROR_RECORDS]:
        if not (r.get("other_links") and r["metadata"]):
            continue
        if is_state(r):
            out.append((r, state_parent[r["id"]]))
        else:
            out.append((r, {**central_parent(r["metadata"], index, supplement), "parent_jurisdiction": CENTRAL,
                            "parent_title": r["metadata"]["Short Title"]}))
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
    central: dict[str, Row] = {}
    for i in rows:
        if i["parent_jurisdiction"] == CENTRAL:
            central[i["id"].split("~")[0]] = i
    return {"subordinate_legislation": {
        "items": len(rows),
        "category": counts(i["category"] for i in rows),
        "issued_date_unknown": sum(i["issued_date"] is None for i in rows),
        "central_parents": len(central),
        "central_parents_resolved": sum(i["parent_act_id"] is not None for i in central.values()),
        "central_parents_in_supplement": sum(i["parent_work_id"] is not None for i in central.values()),
        "central_items_resolved": sum(i["parent_act_id"] is not None for i in rows),
        "by_parent_jurisdiction": {code: {"items": len(items), "category": counts(i["category"] for i in items)}
                                   for code, items in group_by(rows, "parent_jurisdiction").items()},
    }}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="subordinate_item.schema.json", build=build,
                     coverage=coverage, since=V040)
