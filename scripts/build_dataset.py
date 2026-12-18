"""
Open Laws India — v0.4.0 Dataset Build
======================================
Reads the frozen v0.1.1 tables from --input-dir and the India Code mirror's
metadata and text records from --mirror-dir (never a PDF), runs the enrichment stages
(scripts/enrich/) and writes the 4 parquet tables, one parquet file per derived
table in scripts/enrich/registry.py (a partitionable one over --max-file-bytes,
default 50 MB, as one file per part), the nested jsonl.gz archive
and manifest.json into --output-dir. The output is byte-deterministic for a
given input and --timestamp.

Usage:
  python scripts/extract_inputs.py          # -> .cache/inputs/v0.1.1/
  python scripts/crawlers/mirror.py --select state   # -> .cache/mirror/meta + PDFs
  python scripts/extract_mirror_texts.py             # -> .cache/mirror/texts/
  python scripts/crawlers/prs.py                     # -> .cache/prs (Central Acts after mid-2024)
  python scripts/crawlers/constitution.py            # -> .cache/constitution
  python scripts/build_dataset.py --input-dir .cache/inputs/v0.1.1 \\
      --output-dir data [--mirror-dir .cache/mirror] [--timestamp 2026-01-01T00:00:00+00:00]

Without --timestamp, SOURCE_DATE_EPOCH is used, else the export_timestamp of
--input-dir/manifest.json. The build never stamps itself with the current time.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from crawlers.mirror import META_FILES, is_state
from enrich import BUILD_INFO, GAZETTE_RECORDS, MIRROR_RECORDS, MIRROR_TEXTS, Coverage, Rows
from enrich.commencements import COMMENCEMENT_NOTICES
from enrich.regulator_instruments import REGULATOR_ITEMS, REGULATOR_TEXTS
from enrich import acts as acts_stage
from enrich import footnotes as footnotes_stage
from enrich import mappings as mappings_stage
from enrich.registry import DERIVED_TABLES
from table_files import ACTS, ARCHIVE, FOOTNOTES, MAPPINGS, MAX_FILE_BYTES, SECTIONS, VERSION, partition_dir

ROOT = Path(__file__).resolve().parents[1]


STRING, INT32, BOOL = pa.string(), pa.int32(), pa.bool_()
# The v0.1.1 column layout; stages append their FIELDS after these.
V011_SCHEMAS = {
    ACTS: pa.schema([
        ("act_id", STRING), ("title", STRING), ("act_number", STRING), ("enactment_date", STRING),
        ("jurisdiction", STRING), ("category", STRING), ("structure", STRING), ("is_repealed", BOOL),
        ("repealed_by", STRING), ("repeal_reason", STRING), ("chapter_count", INT32),
        ("section_count", INT32), ("footnote_count", INT32), ("source_file", STRING),
    ]),
    SECTIONS: pa.schema([
        ("id", STRING), ("act_id", STRING), ("section_number", STRING), ("slug", STRING),
        ("structural_unit", STRING), ("heading", STRING), ("full_text", STRING), ("chapter_id", STRING),
        ("chapter_name", STRING), ("language", STRING),
    ]),
    FOOTNOTES: pa.schema([
        ("id", STRING), ("act_id", STRING), ("page_or_anchor", STRING), ("footnote_number", INT32),
        ("raw_text", STRING), ("amendment_type", STRING), ("amending_act_citation", STRING),
        ("amending_year", INT32), ("wef_date", STRING),
    ]),
    MAPPINGS: pa.schema([
        ("old_act_id", STRING), ("old_section", STRING), ("new_act_id", STRING), ("new_section", STRING),
        ("mapping_type", STRING), ("notes", STRING),
    ]),
}
OUTPUT_SCHEMAS = {
    ACTS: pa.schema([*V011_SCHEMAS[ACTS], *acts_stage.FIELDS]),
    SECTIONS: V011_SCHEMAS[SECTIONS],
    FOOTNOTES: pa.schema([*V011_SCHEMAS[FOOTNOTES], *footnotes_stage.FIELDS]),
    MAPPINGS: pa.schema([*V011_SCHEMAS[MAPPINGS], *mappings_stage.FIELDS]),
    **{derived.file: derived.schema for derived in DERIVED_TABLES},
}
PARTITIONS = {derived.file: derived.partition for derived in DERIVED_TABLES if derived.partition}
# Fixed writer options: the same rows always give the same bytes.
PARQUET_OPTIONS: dict[str, Any] = {
    "compression": "zstd",
    "compression_level": 9,
    "use_dictionary": True,
    "write_statistics": True,
    "version": "2.6",
    "data_page_version": "1.0",
    "row_group_size": 1 << 20,
}


def read_inputs(input_dir: Path) -> dict[str, Rows]:
    return {name: pq.read_table(input_dir / name).to_pylist() for name in V011_SCHEMAS}


def read_mirror(mirror_dir: Path) -> dict[str, Rows]:
    """The mirror's metadata records (meta/*.jsonl, in file order) and text
    records (texts/*.json, in sha256 order). Missing inputs fail the build: a
    release never ships without its State tables."""
    meta = [mirror_dir / "meta" / Path(name).name for name in META_FILES]
    if missing := [str(p) for p in [*meta, mirror_dir / "texts"] if not p.exists()]:
        raise SystemExit(f"Missing mirror inputs {missing}: fetch them with scripts/crawlers/mirror.py "
                         "and extract the texts with scripts/extract_mirror_texts.py")
    records = [json.loads(line) for path in meta
               for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    texts = [json.loads(path.read_text(encoding="utf-8"))
             for path in sorted((mirror_dir / "texts").glob("*.json"))]
    return {MIRROR_RECORDS: records, MIRROR_TEXTS: texts}


DEFAULT_GAZETTE_DIRS = [ROOT / ".cache" / name for name in ("prs", "egazette", "constitution", "state_gazettes")]

def read_gazette(gazette_dirs: list[Path]) -> dict[str, Rows]:
    """The ok lines of each dir's acts.jsonl and its text records
    (texts/{sha256}.json), each in sha256 order. Missing inputs fail the build."""
    if missing := [str(p) for d in gazette_dirs for p in (d / "acts.jsonl", d / "texts") if not p.exists()]:
        raise SystemExit(f"Missing gazette inputs {missing}: fetch them with scripts/crawlers/prs.py, "
                         "scripts/crawlers/egazette.py, scripts/crawlers/constitution.py and "
                         "scripts/crawlers/state_gazettes.py")
    lines = [json.loads(line) for d in gazette_dirs
             for line in (d / "acts.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    records = sorted((r for r in lines if r.get("ok")), key=lambda r: (r["sha256"], r["pdf_url"]))
    texts = [json.loads(path.read_text(encoding="utf-8"))
             for d in gazette_dirs for path in sorted((d / "texts").glob("*.json"))]
    return {GAZETTE_RECORDS: records, "gazette_texts": texts}


DEFAULT_REGULATORS_DIR = ROOT / ".cache" / "regulators"
DEFAULT_COMMENCEMENTS_DIR = ROOT / ".cache" / "commencements"


def read_commencements(commencements_dir: Path) -> dict[str, Rows]:
    """The ok lines of notices.jsonl (scripts/crawlers/commencements.py). A missing dir gives an
    empty commencement_notifications table."""
    path = commencements_dir / "notices.jsonl"
    if not path.exists():
        return {COMMENCEMENT_NOTICES: []}
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {COMMENCEMENT_NOTICES: [r for r in lines if r.get("ok")]}


def read_regulators(regulators_dir: Path) -> dict[str, Rows]:
    """The ok lines of items.jsonl (scripts/crawlers/regulators.py) and their
    text records. A missing dir gives an empty regulator_instruments table."""
    if not (regulators_dir / "items.jsonl").exists():
        return {REGULATOR_ITEMS: [], REGULATOR_TEXTS: []}
    lines = [json.loads(line) for line in (regulators_dir / "items.jsonl").read_text(encoding="utf-8").splitlines()
             if line.strip()]
    items = [r for r in lines if r.get("ok")]
    shas = {r["sha256"] for r in items}
    texts = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((regulators_dir / "texts").glob("*.json"))
             if path.stem in shas]
    return {REGULATOR_ITEMS: items, REGULATOR_TEXTS: texts}


def mirror_census(records: Rows) -> dict[str, int]:
    """Counts of the mirror's metadata records, including those no table keeps:
    listing stubs (no metadata) and records that are not State Acts."""
    stubs = sum(not r["metadata"] for r in records)
    state = sum(bool(r["metadata"]) and is_state(r) for r in records)
    return {"records": len(records), "state_records": state, "stub_records": stubs,
            "other_records": len(records) - state - stubs}


def run_stages(inputs: dict[str, Rows], timestamp: str) -> tuple[dict[str, Rows], Coverage]:
    """Run every stage; merge their coverage (distinct keys) for the manifest."""
    acts, acts_cov = acts_stage.enrich(inputs[ACTS])
    footnotes, fn_cov = footnotes_stage.enrich(inputs[FOOTNOTES], inputs[SECTIONS])
    mappings, map_cov = mappings_stage.enrich(inputs[MAPPINGS])
    tables = {ACTS: acts, SECTIONS: inputs[SECTIONS], FOOTNOTES: footnotes, MAPPINGS: mappings,
              BUILD_INFO: [{"export_timestamp": timestamp, "version": VERSION}],
              MIRROR_RECORDS: inputs[MIRROR_RECORDS], GAZETTE_RECORDS: inputs[GAZETTE_RECORDS],
              REGULATOR_ITEMS: inputs.get(REGULATOR_ITEMS, []), REGULATOR_TEXTS: inputs.get(REGULATOR_TEXTS, []),
              COMMENCEMENT_NOTICES: inputs.get(COMMENCEMENT_NOTICES, []),
              MIRROR_TEXTS: sorted({t["sha256"]: t for t in [*inputs[MIRROR_TEXTS], *inputs["gazette_texts"]]}.values(),
                                   key=lambda t: t["sha256"])}
    stage_coverages = [acts_cov, fn_cov, map_cov]
    for derived in DERIVED_TABLES:  # in registry order: each sees the ones before it
        tables[derived.file] = derived.build(tables)
        stage_coverages.append(derived.coverage(tables[derived.file]))
    coverage: Coverage = {}
    for stage_cov in stage_coverages:
        if clash := coverage.keys() & stage_cov.keys():
            raise ValueError(f"coverage keys reported by two stages: {sorted(clash)}")
        coverage.update(stage_cov)
    return tables, coverage


def write_parquet(rows: Rows, schema: pa.Schema, path: Path) -> None:
    for i, row in enumerate(rows):
        if set(row) != set(schema.names):
            raise ValueError(f"{path.name} row {i}: columns {sorted(set(row) ^ set(schema.names))} "
                             "differ from the output schema")
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path, **PARQUET_OPTIONS)


def write_table(name: str, rows: Rows, output_dir: Path, max_file_bytes: int) -> dict[str, int]:
    """Write one output table; returns {written file (relative): rows}. A
    partitionable table whose file exceeds max_file_bytes is written as one
    file per part instead, {stem}/{part}.parquet, rows kept in table order."""
    path, parts_dir = output_dir / name, output_dir / partition_dir(name)
    if parts_dir.exists():  # parts of an earlier build
        shutil.rmtree(parts_dir)
    write_parquet(rows, OUTPUT_SCHEMAS[name], path)
    partition = PARTITIONS.get(name)
    if partition is None or not rows or path.stat().st_size <= max_file_bytes:  # no rows: no parts to write
        return {name: len(rows)}
    path.unlink()
    parts: dict[str, Rows] = {}
    for row in rows:
        parts.setdefault(partition(row), []).append(row)
    parts_dir.mkdir()
    written = {}
    for part, part_rows in sorted(parts.items()):
        write_parquet(part_rows, OUTPUT_SCHEMAS[name], parts_dir / f"{part}.parquet")
        written[f"{parts_dir.name}/{part}.parquet"] = len(part_rows)
    return written


def write_archive(tables: dict[str, Rows], path: Path) -> None:
    """One line per Act, with its sections and footnotes nested in table order."""
    nested: dict[str, dict[str, Rows]] = {a["act_id"]: {"sections": [], "footnotes": []}
                                          for a in tables[ACTS]}
    for key, name in (("sections", SECTIONS), ("footnotes", FOOTNOTES)):
        for row in tables[name]:
            nested[row["act_id"]][key].append(row)
    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw,
                                                 compresslevel=9, mtime=0) as gz:
        for act in tables[ACTS]:
            line = json.dumps({**act, **nested[act["act_id"]]}, ensure_ascii=False)
            gz.write((line + "\n").encode("utf-8"))


def file_entry(path: Path, rows: int) -> dict[str, Any]:
    return {
        "size_bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "rows": rows,
    }


def build_manifest(tables: dict[str, Rows], coverage: Coverage, output_dir: Path,
                   timestamp: str, written: dict[str, int]) -> dict[str, Any]:
    years = [int(a["act_id"][1:5]) for a in tables[ACTS]]
    files = {name: file_entry(output_dir / name, rows) for name, rows in written.items()}
    files[ARCHIVE] = file_entry(output_dir / ARCHIVE, len(tables[ACTS]))
    return {
        "total_acts": len(tables[ACTS]),
        "total_sections": len(tables[SECTIONS]),
        "total_footnotes": len(tables[FOOTNOTES]),
        "footnotes_with_wef": sum(f["wef_date"] is not None for f in tables[FOOTNOTES]),
        "total_mappings": len(tables[MAPPINGS]),
        "year_range": [min(years), max(years)] if years else [],
        "export_timestamp": timestamp,
        "version": VERSION,
        "coverage": coverage,
        "mirror": mirror_census(tables[MIRROR_RECORDS]),
        "files": files,
    }


def build(input_dir: Path, output_dir: Path, timestamp: str, mirror_dir: Path,
          max_file_bytes: int = MAX_FILE_BYTES, gazette_dirs: list[Path] | None = None,
          regulators_dir: Path = DEFAULT_REGULATORS_DIR,
          commencements_dir: Path = DEFAULT_COMMENCEMENTS_DIR) -> dict[str, Any]:
    """Build every output file into output_dir; returns the manifest."""
    if input_dir.resolve() == output_dir.resolve():
        raise ValueError("--output-dir must differ from --input-dir (inputs are frozen)")
    gazette = read_gazette(gazette_dirs if gazette_dirs is not None else DEFAULT_GAZETTE_DIRS)
    tables, coverage = run_stages({**read_inputs(input_dir), **read_mirror(mirror_dir), **gazette,
                                   **read_regulators(regulators_dir), **read_commencements(commencements_dir)},
                                  timestamp)
    output_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, int] = {}
    for name in OUTPUT_SCHEMAS:
        written.update(write_table(name, tables[name], output_dir, max_file_bytes))
    write_archive(tables, output_dir / ARCHIVE)
    manifest = build_manifest(tables, coverage, output_dir, timestamp, written)
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def default_timestamp(input_dir: Path) -> str:
    """SOURCE_DATE_EPOCH, else the input manifest's export_timestamp; never the clock."""
    if epoch := os.environ.get("SOURCE_DATE_EPOCH"):
        return datetime.fromtimestamp(int(epoch), timezone.utc).isoformat()
    manifest_path = input_dir / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if timestamp := manifest.get("export_timestamp"):
            return timestamp
    raise SystemExit("No --timestamp, SOURCE_DATE_EPOCH or export_timestamp in "
                     f"{manifest_path}: refusing to stamp the build with the current time")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Open Laws India v0.4.0 dataset.")
    parser.add_argument("--input-dir", type=Path, required=True, help="v0.1.1 data dir")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--mirror-dir", type=Path, default=ROOT / ".cache" / "mirror",
                        help="India Code mirror: meta/*.jsonl and texts/{sha256}.json (required)")
    parser.add_argument("--gazette-dir", type=Path, action="append", dest="gazette_dirs",
                        help="acts.jsonl + texts/ of Acts from outside the mirror (repeatable; default "
                             ".cache/prs, .cache/egazette, .cache/constitution and .cache/state_gazettes)")
    parser.add_argument("--regulators-dir", type=Path, default=DEFAULT_REGULATORS_DIR,
                        help="items.jsonl + texts/ of regulators' gazetted instruments (default .cache/regulators; "
                             "missing: an empty regulator_instruments table)")
    parser.add_argument("--commencements-dir", type=Path, default=DEFAULT_COMMENCEMENTS_DIR,
                        help="notices.jsonl of commencement notifications (default .cache/commencements; missing: "
                             "an empty commencement_notifications table)")
    parser.add_argument("--timestamp", help="ISO 8601 export_timestamp (fixes the output bytes)")
    parser.add_argument("--max-file-bytes", type=int, default=MAX_FILE_BYTES,
                        help="partition a partitionable table whose file exceeds this size (default 50 MB)")
    args = parser.parse_args()
    timestamp = args.timestamp or default_timestamp(args.input_dir)
    datetime.fromisoformat(timestamp)  # reject a malformed --timestamp early
    manifest = build(args.input_dir, args.output_dir, timestamp, args.mirror_dir, args.max_file_bytes,
                     args.gazette_dirs, args.regulators_dir, args.commencements_dir)
    print(f"✅ Built {VERSION} into {args.output_dir}: {manifest['total_acts']:,} Acts, "
          f"{manifest['total_sections']:,} sections, {manifest['total_footnotes']:,} footnotes, "
          f"{manifest['total_mappings']:,} mappings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
