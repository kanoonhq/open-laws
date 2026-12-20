# Open Laws India

**An open, machine-readable corpus of Indian legislation, with sources for every row.**

[Dataset on Hugging Face](https://huggingface.co/datasets/kanoonhq/open-laws) · [Source PDFs](https://huggingface.co/datasets/kanoonhq/open-laws-pdfs) · [Changelog](CHANGELOG.md) · [Docs](docs/)

Open Laws India collects Central Acts and the Constitution, the Acts of every State and Union territory, the subordinate legislation made under them and regulators' gazetted instruments into one set of Parquet tables. A time layer lets you read a provision as it stood on a date. Every row cites its source and the SHA-256 of the document it was read from, and the build is reproducible byte for byte.

This repository holds the build: crawlers, extraction, enrichment, schemas, validation and the released `data/`. The data is published on the Hugging Face Hub as [`kanoonhq/open-laws`](https://huggingface.co/datasets/kanoonhq/open-laws). Maintained by [KanoonHQ](https://kanoonhq.in).

> **Not legal advice.** Most of the text is machine-extracted from PDFs and has not been proofread. Verify provisions against the Official Gazette before relying on them, and always read `text_status`.

## What's in it (v0.9.0)

| | |
| :--- | :--- |
| Central Acts, verbatim | 861 Acts (1838–2023), 36,895 sections, 28,656 amendment footnotes |
| Central Acts, extracted | 1,204 more works to 2026, including the Constitution as on 1 May 2026; an index of every Act of Parliament number since 1950 (2,193 still missing) |
| State and UT Acts | 10,178 works of 35 States and UTs, 254,399 text rows |
| Subordinate legislation | 48,865 rules, notifications, orders and more; the text of their 23,171 PDFs |
| Regulators | 4,062 gazetted instruments of ten regulators (SEBI, RBI, IRDAI, …) |
| Time layer | Dated versions of every verbatim Central section and of 482 amended State and supplement Acts; 11,985 amending clauses; 754 commencement dates |
| Crosswalk | 107 key provisions, IPC/CrPC/Evidence Act → BNS/BNSS/BSA |

The [dataset card](DATASET_CARD.md) (the README on the Hub) has the full list of configs, the text quality tiers, known limitations and the legal note.

## Use the data

```python
from datasets import load_dataset

sections = load_dataset("kanoonhq/open-laws", "sections", split="train")
```

```sql
-- DuckDB, straight from the Hub
SELECT section_number, heading, full_text
FROM 'hf://datasets/kanoonhq/open-laws/indian_central_act_sections.parquet'
WHERE act_id = 'A1860-45' AND section_number = 'Section 302.';
```

From a clone, the same tables are under `data/` (`pd.read_parquet("data/indian_central_act_sections.parquet")`).

## Documentation

| | |
| :--- | :--- |
| [docs/tables.md](docs/tables.md) | Every table and its columns, IDs and value counts |
| [docs/time-layer.md](docs/time-layer.md) | Reading the law on a date: `status`, `text_status`, versions and their dates |
| [docs/sources.md](docs/sources.md) | Where each row comes from, the India Code mirror, the Gazettes, text extraction and OCR |
| [docs/building.md](docs/building.md) | Crawling, building, the viewer, publishing and the crawl policy |
| [docs/validation.md](docs/validation.md) | The invariants `validate.py` enforces |
| [PROCUREMENT_PLAN.md](PROCUREMENT_PLAN.md) | The long-term plan for sources and coverage |

## Repository layout

```
data/            the released tables, manifest.json (counts, checksums, coverage)
scripts/
  crawlers/      polite, resumable crawlers: India Code mirror, PRS, Constitution, Gazettes, regulators
  enrich/        one build stage per derived table
  build_dataset.py, validate.py, extract_inputs.py, extract_mirror_texts.py
  build_viewer.py, push_to_hub.py, push_gazette_pdfs.py, push_mirror_pdfs.py
schemas/         JSON Schema per table
curated/         hand-maintained inputs, one source_url per row (see curated/README.md)
tests/           pytest suite on tests/fixtures/
docs/            reference documentation
DATASET_CARD.md  the Hugging Face dataset card
```

## Build from source

```bash
pip install -r requirements.txt
python scripts/extract_inputs.py                                   # frozen v0.1.1 inputs
python scripts/crawlers/mirror.py --select all                     # India Code mirror
python scripts/extract_mirror_texts.py --select all --ocr          # PDF text records
# PRS, Constitution and Gazette crawlers: see docs/building.md
python scripts/build_dataset.py --input-dir .cache/inputs/v0.1.1 --output-dir data \
    --mirror-dir .cache/mirror --timestamp 2026-01-01T00:00:00+00:00
python scripts/validate.py
pytest
```

Crawl caches live in `.cache/` (gitignored). With the same inputs and `--timestamp` the output is byte-identical, so the SHA-256 values in `data/manifest.json` can be reproduced. `python scripts/build_viewer.py` writes `viewer/index.html`, a self-contained page for browsing a build. Full steps, including publishing to the Hub: [docs/building.md](docs/building.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Accuracy and provenance come first: a value that cannot be shown from a source stays null, and every curated row carries its `source_url`. Security issues: [SECURITY.md](SECURITY.md).

## Licence

The project's own contributions (structure, metadata, IDs, annotations, classification, segmentation and reconstructions) are dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). CC0 does not license the underlying statutory text, which is reproduced under s. 52(1)(q) of the Copyright Act, 1957; see the legal note in the [dataset card](DATASET_CARD.md#legal-and-copyright-status), which is pending counsel review. Code and schemas are under the MIT License ([LICENSE](LICENSE)).

## Citation

Sourabh Awasekar, *Open Laws India: Canonical Machine-Readable Indian Statutory Corpus*, v0.9.0, KanoonHQ, 2026. BibTeX is in the [dataset card](DATASET_CARD.md#citation) and [CITATION.cff](CITATION.cff).

Author and maintainer: [Sourabh Awasekar](https://awasekar.com). Published by [KanoonHQ](https://kanoonhq.in).
