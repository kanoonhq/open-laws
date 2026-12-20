# Building the dataset

The build is offline and deterministic: crawlers cache their inputs under `.cache/` (gitignored), and `build_dataset.py` reads only those caches and the frozen v0.1.1 release, never its own output and never the network.

## Requirements

```bash
pip install -r requirements.txt ruff
```

Text extraction needs poppler (`pdfinfo`, `pdftotext`, `pdftoppm`); OCR needs `tesseract` with the English, Hindi and other Indian-script language packs.

## 1. Inputs

```bash
# The frozen v0.1.1 release: git archive 7222593 data/ -> .cache/inputs/v0.1.1/
python scripts/extract_inputs.py

# The India Code mirror: pinned metadata and the PDFs (resumable, checksum-verified) into .cache/mirror/
python scripts/crawlers/mirror.py --select all [--limit N] [--workers 8]
# One text record per PDF, .cache/mirror/texts/{sha256}.json (resumable, parallel)
python scripts/extract_mirror_texts.py --select all --ocr [--workers N]

# Central Acts outside the mirror
python scripts/crawlers/prs.py --since 1951           # .cache/prs
python scripts/crawlers/constitution.py               # .cache/constitution

# The Gazettes on archive.org
python scripts/crawlers/state_gazettes.py --since 1900-01-01 --workers 8 --per-host 4
python scripts/crawlers/egazette.py --since 1950-01-01 --workers 8 --per-host 4
python scripts/crawlers/regulators.py --workers 8 --per-host 4
python scripts/crawlers/commencements.py --workers 8 --per-host 4
```

`--select state` fetches only what the State tables need; `subordinate` or `all` adds the subordinate PDFs (about 27 GB, 23,171 files). `--ocr` OCRs scans with no usable text layer (see [sources.md](sources.md#text-extraction-and-ocr)). For the Gazette crawlers, `--workers` is the items fetched at once and `--per-host` the requests at a time to one host (default 2).

All crawlers cache every response and resume where they stopped; a server error is not cached, so a re-run retries only what failed.

## 2. Build and validate

```bash
python scripts/build_dataset.py --input-dir .cache/inputs/v0.1.1 --output-dir data \
    --mirror-dir .cache/mirror --timestamp 2026-01-01T00:00:00+00:00
python scripts/validate.py
```

The build reads the Gazette caches from `.cache/{prs,egazette,constitution,state_gazettes}` (`--gazette-dir`, repeatable), `.cache/regulators` (`--regulators-dir`) and `.cache/commencements` (`--commencements-dir`). It fails without the mirror inputs, so a release never ships without its State tables. A table over 50 MB is partitioned (`--max-file-bytes`).

**Determinism.** Given the same inputs and `--timestamp` (default: `SOURCE_DATE_EPOCH`, else the input manifest's `export_timestamp`; never the current time), the output is byte-identical, so anyone can reproduce the SHA-256 values in `manifest.json`. Rebuilds are byte-identical only with the same text records; the `pdftotext` version is recorded in each document's `extractor`.

What the validator checks is in [validation.md](validation.md).

## 3. Viewer

```bash
python scripts/build_viewer.py [--data-dir data] [--output viewer/index.html]
```

Writes one self-contained HTML page (no network) that browses a built `data/`: every Central and State/UT Act and the Constitution by jurisdiction, with search, filters (decade, type, source, text status) and sorting, a panel per Act with its sources and the rules and notifications made under it, and counts per jurisdiction.

## 4. Publishing

```bash
HF_TOKEN=... python scripts/push_to_hub.py [--dry-run]   # DATASET_CARD.md (as README.md), CHANGELOG.md, manifest and data files
python scripts/push_gazette_pdfs.py                       # prs and constitution PDFs -> kanoonhq/open-laws pdfs/
python scripts/push_mirror_pdfs.py --upload [--verify] [--prune-local]   # mirror PDFs + text records -> kanoonhq/open-laws-pdfs
python scripts/push_mirror_pdfs.py --gazettes --upload [--verify]           # e-Gazette, State Gazette, regulator PDFs -> same repo
```

`push_to_hub.py` refuses to upload when a Parquet table in the manifest has no config in the dataset card's front matter, or a config names a file not in the manifest. A partitioned table's config is written as the glob `{table}/*.parquet`.

## Crawl policy

The crawlers share one polite HTTP client (standard library only):

- at most 2 connections per host by default, and at least 500 ms (plus 200–500 ms of jitter) between requests to it; a site's own crawl delay (PRS: 10 s) wins;
- robots.txt is honoured;
- back-off of 10 s → 30 s → 60 s on 429, 503 and 504;
- an honest User-Agent naming this repository; a browser User-Agent is refused, never spoofed.

Check a portal's terms before crawling it.

### Recording portal snapshots

`scripts/crawlers/record.py` records arbitrary portal pages for later parsing:

```bash
# urls.txt: one URL per line; blank lines and # comments are ignored
python scripts/crawlers/record.py --portal indiacode --urls urls.txt \
    [--cache-root .cache] [--user-agent "open-laws-crawler/0.3.0 (+https://github.com/kanoonhq/open-laws)"] [--workers 2]
```

Output goes to `.cache/{portal}/`:

- `responses/{request sha256}.json`: the response metadata;
- `bodies/{body sha256}`: the raw response bodies;
- `warc/{sha256}.warc.gz`: WARC/1.1 request and response records, one gzip member each;
- `index.jsonl`: one line per URL, with `status`, `source_sha256`, `retrieved_at` and `warc_file`.

A re-run makes no repeat requests for URLs already cached. The command exits non-zero if any URL failed.
