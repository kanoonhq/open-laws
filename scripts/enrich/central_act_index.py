"""
central_act_index stage (v0.9.0): every Act of Parliament number from 1950,
present in the dataset or not, so a missing Act is a row rather than silence.

- Numbers per year run 1 .. the highest number the dataset holds for that
  year (indian_central_acts act_id A{year}-{n}; indian_central_acts_supplement
  Acts with a numeric act_number). An Act numbered after the year's highest
  held number cannot be seen as missing.
- status: present (work_id and table set) or missing.
- id: A{year}-{number}, the corpus act_id form.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

import pyarrow as pa
from table_files import ACTS

from enrich import V090, Coverage, DerivedTable, Rows, counts
from enrich import central_supplement as central_supplement_stage

FILE = "central_act_index.parquet"
FIRST_YEAR = 1950
STRING, INT32 = pa.string(), pa.int32()
SCHEMA = pa.schema([("id", STRING), ("act_year", INT32), ("act_number", INT32), ("status", STRING),
                    ("work_id", STRING), ("title", STRING), ("table", STRING)])
ACT_ID = re.compile(r"^A(\d{4})-(\d+)$")


def build(tables: Mapping[str, Rows]) -> Rows:
    held: dict[tuple[int, int], tuple[str, str, str]] = {}
    for a in tables.get(ACTS, []):
        if (m := ACT_ID.match(a["act_id"] or "")) and int(m[1]) >= FIRST_YEAR:
            held.setdefault((int(m[1]), int(m[2])), (a["work_id"], a["title"], "indian_central_acts"))
    for a in tables.get(central_supplement_stage.FILE, []):
        if a["doc_type"] == "act" and (a["act_number"] or "").isdigit() and a["act_year"] >= FIRST_YEAR:
            held.setdefault((a["act_year"], int(a["act_number"])),
                            (a["work_id"], a["title"], "indian_central_acts_supplement"))
    top: dict[int, int] = {}
    for year, number in held:
        top[year] = max(top.get(year, 0), number)
    rows = []
    for year in sorted(top):
        for number in range(1, top[year] + 1):
            work_id, title, table = held.get((year, number), (None, None, None))
            rows.append({"id": f"A{year}-{number}", "act_year": year, "act_number": number,
                         "status": "present" if work_id else "missing", "work_id": work_id, "title": title,
                         "table": table})
    return rows


def coverage(rows: Rows) -> Coverage:
    missing: dict[str, list[int]] = {}
    for r in rows:
        if r["status"] == "missing":
            missing.setdefault(str(r["act_year"]), []).append(r["act_number"])
    return {"central_act_index": {"numbers": len(rows), "status": counts(r["status"] for r in rows),
                                  "missing_by_year": missing}}


TABLE = DerivedTable(file=FILE, schema=SCHEMA, json_schema="central_act_index.schema.json", build=build,
                     coverage=coverage, since=V090)
