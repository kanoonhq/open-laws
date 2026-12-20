# Contributing to Open Laws India (`kanoonhq/open-laws`)

Thank you for your interest in contributing to **Open Laws India**! This project aims to build the open, canonical, machine-readable statutory corpus of India. The roadmap is in [`PROCUREMENT_PLAN.md`](PROCUREMENT_PLAN.md).

Because legal practitioners, courts, AI systems, and scholars rely on this data, **accuracy, provenance, and data integrity are non-negotiable**.

---

## Code of Conduct

By participating, you agree to uphold a welcoming, respectful, and collaborative environment. Be thoughtful, constructive, and adhere to high standards of verification.

---

## Setup

```bash
pip install -r requirements.txt ruff
python scripts/validate.py   # checksums, row counts, schemas, cross-references
pytest                       # build pipeline tests on tests/fixtures/
ruff check scripts/ tests/
```

---

## Building the Dataset

The v0.2.0 tables are a deterministic enrichment of the frozen v0.1.1 release (the `data/` tree at commit `7222593`). The build reads those inputs and never its own output:

```bash
python scripts/extract_inputs.py    # git archive 7222593 data/ -> .cache/inputs/v0.1.1/ (gitignored)
python scripts/build_dataset.py --input-dir .cache/inputs/v0.1.1 --output-dir data \
    --mirror-dir .cache/mirror --timestamp 2026-01-01T00:00:00+00:00
python scripts/validate.py
```

### The India Code mirror (v0.4.0)

The State Act and subordinate tables are built from a mirror of India Code, because India Code refuses this project's crawler (see [`docs/sources.md`](docs/sources.md#why-india-code-is-not-crawled-directly)). The mirror inputs live in `.cache/mirror/` (gitignored). The build fails without them:

```bash
# 1. Fetch the pinned HF metadata and the State Act PDFs from archive.org.
#    Resumable: a re-run skips what is cached. Polite: PROCUREMENT_PLAN §6
#    pacing, robots.txt and an honest User-Agent. Every PDF is checked against its SHA-256 name.
python scripts/crawlers/mirror.py --select state            # try --limit 20 first
# 2. Extract a text record per PDF (needs poppler: pdfinfo and pdftotext).
python scripts/extract_mirror_texts.py --select state
# 3. Build with --mirror-dir (above), validate, then build again into a second
#    directory and check that the two outputs are byte-identical.
python scripts/build_dataset.py --input-dir .cache/inputs/v0.1.1 --output-dir /tmp/rebuild \
    --mirror-dir .cache/mirror --timestamp 2026-01-01T00:00:00+00:00
diff -r data /tmp/rebuild
```

- Do not change the pinned HF revision (`HF_REVISION` in `scripts/crawlers/mirror.py`) or the archive.org item without a spec change. A new revision is a new source and needs its own census.
- Never pass a browser User-Agent to the fetcher, and never crawl India Code directly with a spoofed one.
- Record the `pdftotext` version you extracted with. It is stored in each document's `extractor`, and a different version can change the text and so the checksums.
- A Location that `curated/state_locations.csv` does not map fails the build. Add it there with its `source_url` (see [`curated/README.md`](curated/README.md)).
- Segmentation thresholds are constants in `scripts/enrich/segment.py`. Changing them changes section IDs, so treat a change as a release-level decision and report the new segmented share per jurisdiction.

Given the same inputs and `--timestamp`, the output is byte-identical. The enrichment stages live in `scripts/enrich/` (`acts.py`, `footnotes.py`, `mappings.py`): each is a pure function over row lists that declares its added columns in `FIELDS` and returns `(rows, coverage)`, which the build merges into `manifest.json` under `coverage`.

The v0.3.0 time layer adds **derived tables**: new output tables rather than new columns. The contract is in `scripts/enrich/__init__.py`:

- Each derived table is one stage module in `scripts/enrich/` that defines a module-level `TABLE = DerivedTable(file, schema, json_schema, build, coverage, since, partition)`: the output parquet name, its Arrow schema, its JSON schema file in `schemas/`, a pure `build(tables)` over the enriched tables (and the derived tables built before it), and `coverage(rows)` computed from its own rows only, under top-level keys no other stage uses. One module, one table: two tables built from the same inputs are two modules (e.g. `state_act_documents.py` and `state_acts.py`), sharing helpers by import.
- `since` (default `(0, 3, 0)`; `enrich.V040` for the State Act tables) is the first dataset version that ships the table: from that version on, `validate.py` requires it in the manifest.
- `partition`, when given, maps a row to its part (e.g. `lambda row: row["jurisdiction"]`): a file over the build's size limit (50 MB) is written as `{stem}/{part}.parquet`, one file per part, and `table_files.table_files` lists the parts. Partition on a column of the row, not on a parsed id.
- Mirror inputs: `tables[enrich.MIRROR_RECORDS]` is every India Code mirror metadata record (`meta/*.jsonl`, in file order) and `tables[enrich.MIRROR_TEXTS]` every text record (`texts/{sha256}.json`, in sha256 order), both read from `--mirror-dir`. They are build inputs, never output tables, and the build never reads a PDF.
- It is listed once in `scripts/enrich/registry.py`, in build order. That entry is enough for `build_dataset.py` to write the table and its coverage, and for `validate.py` to check its rows against the JSON schema and recompute its coverage.
- Invariants specific to one table (contiguous version intervals, references that must resolve, ruling statuses) are not covered by the registry; add them to `validate.py`.
- Hand-maintained inputs go in `curated/` (read through `enrich.CURATED_DIR`), one `source_url` per row; see [`curated/README.md`](curated/README.md).
- Shared helpers: `enrich.unique_ids` (the `-2`, `-3`, … id suffixes), `enrich.counts` (sorted value counts for coverage, `None` as `"none"`), `enrich.group_by` (rows by a column, e.g. per-jurisdiction coverage), `enrich.V040`, `enrich.acts.act_id_for` (`Act N of YYYY` → `AYYYY-N`) and `enrich.acts.work_id` (`AYYYY-N` → `in-central/act/YYYY/N`), `enrich.jurisdictions.named`/`code_for_name` (State names → codes), `enrich.state_acts.state_works`/`parse_date`/`provenance` (mirror records grouped into State works, mirror dates, a record's source and mirror URLs), `enrich.segment.segment` (memoised: call it freely), `crawlers.mirror.pdf_sha256`/`mirror_url`, and `scripts/table_files.py` (file names, `VERSION`, `V011_COMMIT` and the v0.1.1 permalinks used as `source_url`).

The test fixtures in `tests/fixtures/v0.1.1/` are slices of real v0.1.1 rows; to extend them, edit the selection in `tests/fixtures/make_fixtures.py` and rerun it after `extract_inputs.py`.

---

## Sourcing and Provenance Requirements

Every addition, amendment, or correction **MUST** be backed by an authoritative government source. In order of precedence:
1. **Gazette of India** (`egazette.gov.in`) or the respective **State Government Gazette** — the authoritative publication.
2. **As-enacted texts** published by the Legislative Department (`legislative.gov.in`) or a State Legislative / Law Department.
3. **India Code** (`indiacode.nic.in`) — an official compilation of the current text.

If sources disagree, the Gazette prevails: cite it and note the discrepancy with India Code in the issue or PR. Authoritative texts in Hindi or another official language (e.g. Hindi texts of Central Acts, State Acts enacted in a regional language) are valid sources; say which language you used.

> [!WARNING]
> Secondary sources (blogs, unverified aggregators, student study portals) are **strictly prohibited** as sole citations.

> [!WARNING]
> Do not submit statutory text produced by an LLM, or OCR output you have not checked word for word against the source. Every character of statutory text must be traceable to an official document.

---

## Change in Law vs Data Error

Say which one your report is, because they are recorded differently:

- **Change in law** — the statute itself changed (an amendment, repeal, commencement notification, or court ruling striking down a provision). Provide the amending instrument (e.g. `Act 13 of 2013, s. 9`), the Gazette notification number, and the **date it took effect**. Earlier wording stays in the dataset as a historical version; it is not overwritten.
- **Data error** — the dataset misrepresents the law as it stood (a typo, wrong `w.e.f.` date, missing footnote). Provide the incorrect value, the correct value and the source. The fix is listed in the release notes of the next version.

---

## Types of Contributions

### 1. Reporting an Error or Typo
If you find a typographical error, missing footnote, or incorrect commencement date (`w.e.f.`):
- Open an issue using the [Statutory Correction Template](https://github.com/kanoonhq/open-laws/issues/new?template=statutory_correction.yml).
- Provide the Act ID (e.g. `A1860-45`), Section number, the incorrect text, the corrected text, and the official Gazette citation.

### 2. Requesting a Missing Act
If an Act is missing:
- Open an issue using the [Act Request Template](https://github.com/kanoonhq/open-laws/issues/new?template=request_act.yml).
- State whether it is a Central or State Act, the Act number/year, and link the India Code DSpace handle or Gazette notification.

### 3. Submitting Code or Documentation via Pull Request
- Data files under `data/` are sealed by checksums in `data/manifest.json` and are regenerated only by the build (see [Building the Dataset](#building-the-dataset)) at release time. **Data corrections go through issues** and maintainers apply them; pull requests should change code, schemas, tests or documentation only.
- All contributions must pass the local integrity validator:
  ```bash
  python scripts/validate.py
  ```
- Any new or modified schemas must remain valid JSON Schema (Draft 2020-12), and records must conform to the corresponding schema in `schemas/`.
- Python code must pass the tests and Ruff linting:
  ```bash
  pytest
  ruff check scripts/ tests/
  ```

---

## Pull Request Guidelines

1. **One Focus Per PR**: Keep PRs focused (e.g., one parser fix or one schema change). Do not bundle unrelated modifications.
2. **Deterministic IDs**: Follow the project's current ID formats (`A{YEAR}-{NUMBER}` for Central Acts, no zero padding, e.g. `A1908-5`; `A{YEAR}-{NUMBER}:{SECTION_SLUG}` for sections). State Acts use the jurisdiction-qualified IDs of [`PROCUREMENT_PLAN.md` §2.1](PROCUREMENT_PLAN.md) (`in-mh/act/2018/18`, documents `{work_id}/doc/{dspace_item}`, sections `{document_id}/~sec_{slug}`). Published IDs are never reused.
3. **Squash Merges**: We squash-merge PRs to keep the Git history linear and clean. Your PR title should be descriptive (e.g., `fix(A1860-45): correct w.e.f. date for Section 376 footnote 4`).

---

## Dataset License

By submitting a contribution, you dedicate your data contributions — corrections, metadata, annotations, mappings — to the public domain under the [CC0 1.0 Universal License](https://creativecommons.org/publicdomain/zero/1.0/), and confirm it is free of any proprietary copyright or restrictions. Code contributions are licensed under the MIT License. Statutory text itself is reproduced under Section 52(1)(q) of the Copyright Act, 1957; see [`LICENSE`](LICENSE).
