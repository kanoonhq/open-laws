# Changelog

All notable changes to Open Laws India are recorded here. Versions follow the dataset release tags.

## v0.8.0 (unreleased)

Central amending Acts of 2000–2018, and Hindi OCR.

### Added

- **PRS backfill**: `prs.py --since 1900` fetches PRS's whole list (560 PDFs). The Central supplement gains 220 Acts of 2000–2018 that neither the corpus nor the mirror had (337 `prs` works, 443 in all; 8,742 section rows).
- **Hindi OCR** (`extract_mirror_texts.py --ocr`): a scan English OCR cannot read gets tesseract's script detection; a Devanagari scan is OCR'd again in `hin+eng` (`ocr.script`, `ocr.lang`). 363 of 502 such scans now have text: rules and notifications PDFs without text fall from 459 to 117, State Act documents from 51 to 30.
- **`scripts/push_gazette_pdfs.py`**: uploads the `prs` and `constitution` source PDFs, SHA-256 checked, to the Hub as `pdfs/{sha256}.pdf`.

### Changed

- Ordinances (55, some titled as Bills) and Constitution amendment Acts (7) on PRS's list are not supplement works; an Act PRS lists twice is one work (the first PDF by SHA-256).
- Gazette headers: older forms ("[Act No. 17 of 2010]", "ACT NO. 33 OF 2002") and OCR misreadings ("No. 39 or 2012", "NO . 25") parse; an assent date in a year other than the Act's number year is dropped as a misreading; a short title with a margin note falls back to PRS's title. `curated/gazette_act_numbers.csv` adds the Plantations Labour Act, 1951 (Roman numerals).

## v0.7.0 (unreleased)

Central Acts after mid-2024 and the Constitution of India. India Code moved to `indiacode.gov.in`, whose robots.txt answers HTTP 500 (the crawl policy reads that as "disallow everything"), and legislative.gov.in still refuses the crawler, so both come from other sources.

### Added

- **PRS crawler** (`scripts/crawlers/prs.py`): the Gazette of India copies of Acts of Parliament that PRS Legislative Research hosts (159 PDFs from 2019 to 2026), fetched under its robots.txt `Crawl-delay: 10`.
- **Constitution fetcher** (`scripts/crawlers/constitution.py`): the Ministry of Law and Justice's English text as on 1 May 2026 (through the 106th Amendment), the India Code PDF republished in a pinned Hugging Face revision, verified by SHA-256. The text is extracted here, not taken from that dataset's JSON.
- **`indian_central_acts_supplement`** gains a `source` column (`india_code_mirror`, `prs`, `constitution`) and 118 works: 117 Acts of 2019–2026 that neither the corpus nor the mirror had (mostly amending Acts, which India Code does not list separately, and every Act after mid-2024 PRS hosts), and the Constitution (`in-central/constitution/1950/1`, 473 articles as section rows). Act number, assent date and short title come from the gazette header; `curated/gazette_act_numbers.csv` gives the numbers the Bill overlay garbles (16) and excludes 2 PDFs. The supplement now holds 223 works and 6,407 section rows.
- **Client**: a robots.txt `Crawl-delay` longer than the 500 ms interval sets the pace for that host.
- **Build**: `--gazette-dir` (repeatable; default `.cache/prs` and `.cache/constitution`).
- **Validator**: a gazette document has no `mirror_url` or `dspace_item`; State and mirror documents always have both.

### Changed

- The supplement and document JSON schemas allow `doc_type` `constitution`, a null `act_id` (the Constitution), and a null `mirror_url`/`dspace_item` with a non-India Code `source_url` for gazette rows.

## v0.6.0 (unreleased)

The text of subordinate legislation: all 23,171 PDFs behind the `subordinate_legislation` catalogue, fetched from the archive.org mirror and machine-extracted, plus English OCR for scans with no text layer. The earlier tables are unchanged apart from the State Act documents and sections that OCR gave text to.

### Added

- **`subordinate_legislation_texts`** (config `subordinate_texts`): one row per subordinate PDF (23,171), joined to `subordinate_legislation` on `source_sha256`, with `parent_jurisdictions` (the sorted jurisdiction codes of the Acts it is listed under), `item_count`, `pages`, `producer`, `creator`, `extractor`, `text_source`, `text_status`, `language`, `text_chars` and the whitespace-normalised `text`. 22,656 PDFs (97.8%) have usable text, about 410 million characters. Partitioned into `subordinate_legislation_texts/{0-f}.parquet` by the first hex digit of the hash.
- **OCR** (`extract_mirror_texts.py --ocr`): a PDF whose text layer has under 200 non-space characters is rasterised at 300 dpi and read by tesseract (English). The text is used when the mean word confidence is at least 70, and the attempt is recorded in the text record either way. Such rows have the new `text_source` value `tesseract_ocr` and the OCR engine as `extractor`.
- **Validator**: every subordinate text is the PDF of a subordinate item; `item_count` and `parent_jurisdictions` agree with those items; `text` is set, with `text_chars` its length, exactly when `text_status` is `extracted`.
- Manifest coverage key `subordinate_texts`: text source, status and language counts, PDFs shared across jurisdictions, and texts per jurisdiction.

### Changed

- **`indian_state_act_documents`** and **`indian_state_act_sections`**: 213 State Act documents that were `no_text_layer` (mostly Assam, Andhra Pradesh and Manipur scans) now have `tesseract_ocr` text and section rows: 9,837 documents with text (was 9,624), 245,350 section rows (was 244,384), 81.6% segmented (was 82.4%).
- `VERSION` is `v0.6.0`, so the crawler User-Agent follows.

## v0.5.0 (unreleased)

The Central supplement: the 105 Central works the India Code mirror lists but the v0.1.1 corpus lacks, built from the mirror PDFs already fetched for v0.4.0. The v0.4.0 tables are unchanged apart from the subordinate catalogue's Central parents.

### Added

- **`indian_central_acts_supplement`** (config `central_supplement`): 105 works (`in-central/{doc_type}/{year}/{number}`, legacy `act_id`, `ministry`, `department`, dates, `text_status`, provenance), 31 of them from 2019–2024, including the Code on Wages, 2019, the Code on Social Security, 2020, the Mediation Act, 2023 and the Telecommunications Act, 2023. A work joins only when no corpus Act has its `act_id` or the same `act_number`.
- **`indian_central_act_supplement_documents`** and **`indian_central_act_supplement_sections`** (configs `central_supplement_documents`, `central_supplement_sections`): 103 documents and 3,284 rows of **machine-extracted** text (79.6% of documents segmented), with the State tables' columns and rules.
- **Validator**: the document and section checks run on the supplement tables too; State rows are never `IN-CENTRAL` and supplement rows always are; no supplement work duplicates a corpus Act.

### Changed

- **`subordinate_legislation`**: a Central item whose parent is a supplement work names it in `parent_work_id`, so all 365 Central parents resolve (357 to `indian_central_acts`, 8 to the supplement). New census key `central_parents_in_supplement`.
- The JSON schemas of the State documents and section rows accept `IN-CENTRAL` rows (the supplement shares them).

## v0.4.0 (unreleased)

State Acts of 35 States and UTs (all India Code lists; Lakshadweep has none), and a catalogue of subordinate legislation, built from a public, checksummed mirror of India Code (spec #20). India Code and legislative.gov.in refuse this project's honest crawler with HTTP 403, and a browser User-Agent is never spoofed, so the direct crawl planned in PROCUREMENT_PLAN Phases 2, 4 and 5 is replaced by the mirror. The v0.3.0 tables are unchanged.

### Added

- **Mirror fetcher** (`scripts/crawlers/mirror.py`): fetches the Hugging Face metadata of `RUDXLABS/india-central-state-acts` at the pinned revision `a2d267184d66fc260a712e4c4eea1aa40f0af5b2`, then each needed PDF from the Internet Archive item `india-central-state-acts`, one file at a time from the zip shards, under the PROCUREMENT_PLAN §6 policy. Resumable; every byte is verified against the PDF's SHA-256 name.
- **Text extraction** (`scripts/extract_mirror_texts.py`): an offline step that turns each cached PDF into a text record (`texts/{sha256}.json`: pages, producer, creator, extractor version and `pdftotext` text). The build reads only these records and never a PDF.
- **`indian_state_acts`** (config `state_acts`): 9,170 works with jurisdiction-qualified `work_id`s (`in-mh/act/2018/18`), `jurisdiction`, `enacting_jurisdiction` resolved through the succession links (e.g. undivided Andhra Pradesh, J&K before 2019-10-31), `doc_type` (`act`, `ordinance`, `regulation`, `rule`; part of the work key), dates and provenance (`source_url`, `pdf_url`, `mirror_url`, `source_sha256`). Locations map to codes through `curated/state_locations.csv`; an unmapped Location fails the build.
- **`indian_state_act_documents`** (config `state_documents`): 9,999 documents, one per PDF of a work. Duplicate mirror batches collapse. Each document has `text_source` (`born_digital`, `ocr_layer`, `none`), `text_status` (`extracted`, `no_text_layer`, `legacy_font`, `extraction_failed`, `not_a_pdf`), `language`, `is_art_348_translation`, `segmentation`, `section_count` and `text_chars`. A PDF without a text record fails the build.
- **`indian_state_act_sections`** (config `state_sections`): 244,384 rows of **machine-extracted** text. Where the segmenter's confidence gate passes, a document's rows are a preamble and its sections; otherwise the document is one `document` row. The rows tile each extracted document's whitespace-normalised text, with at most one space dropped per cut. Over 50 MB the table is partitioned by jurisdiction (`indian_state_act_sections/{code}.parquet`).
- **`subordinate_legislation`** (config `subordinate`): a catalogue (no text) of 48,865 rules, notifications, circulars, regulations, orders, ordinances and statutes, attached to the parent State work or, by year and number, to the Central Act (357 of 365 Central parents resolved).
- **Build**: `build_dataset.py --mirror-dir` (default `.cache/mirror`); the build fails when the mirror inputs are missing.
- **Manifest coverage**: a per-jurisdiction census of works, documents, text status, segmented share and subordinate items.
- **Hugging Face**: dataset-card configs `state_acts`, `state_documents`, `state_sections` and `subordinate`. `push_to_hub.py` refuses to upload a card with no config for a manifest table, and points a partitioned table's config at `{stem}/*.parquet`.
- **Docs**: mirror provenance, licensing per source, the machine-extracted text caveat and the fetch, extract and build steps (README, CONTRIBUTING).

### Changed

- `VERSION` is `v0.4.0`, so the crawler User-Agent follows.

### Validator

New checks in `scripts/validate.py` for v0.4.0 manifests:

- every State table row matches its schema, and work, document, section and subordinate IDs are unique;
- every document's work and every section row's document exist, and a section row shares its document's work;
- every `extracted` document has section rows (ordinals 1..n), a document with any other `text_status` has none, and the rows agree with `segmentation` and `section_count`;
- every jurisdiction code resolves (`jurisdiction`, `enacting_jurisdiction`, `parent_jurisdiction`);
- `mirror_url` agrees with `source_sha256` on every table that has both;
- every subordinate parent resolves (`parent_work_id` to a State work of the same jurisdiction, `parent_act_id` to a Central Act).

### Coverage

From the v0.4.0 build's `manifest.json` coverage.

| Metric | Value |
| :--- | :--- |
| State works / documents | 9,170 / 9,999 (139 works have no PDF) |
| Documents by `text_status` (`extracted` / `no_text_layer` / `legacy_font` / `extraction_failed` / `not_a_pdf`) | 9,624 / 264 / 6 / 0 / 105 |
| Documents by `text_source` (`born_digital` / `ocr_layer` / `none`) | 6,296 / 3,360 / 343 |
| Documents with text segmented into sections | 7,926 of 9,624 (82.4%; 60.2% Sikkim to 98.1% Puducherry) |
| State section rows (`preamble` / `section` / `document`) | 244,384 (7,922 / 234,764 / 1,698) |
| Subordinate items (State / Central parents) | 48,865 (25,051 / 23,814) |
| Mirror records skipped as listing stubs (no metadata) | 11,315 of 34,524 |

### Known limits

- The text is machine-extracted (often from an uploader's OCR layer) and is not verbatim; it is labelled that way.
- PDFs with no text layer are not OCR'd, poor OCR layers are not re-OCR'd, and `legacy_font` text is not converted.
- The mirror is a mid-2024 snapshot: later Acts are absent.
- Out of scope for this release: subordinate legislation text, State Act time layers, State Gazette amendments, and refreshing the Central corpus from the mirror's 855 Central records.

## v0.3.0 (unreleased)

A point-in-time layer, jurisdictions, a state-amendment bootstrap and a crawler framework, built offline from the v0.2.0 tables plus curated inputs in `curated/` (spec #10). The v0.2.0 tables are unchanged byte for byte. Wording and dates are never guessed.

### Added

- **`indian_act_section_versions`** (config `versions`): bi-temporal slices of every section, valid over `[valid_from, valid_to)`, with `status`, `text_status`, `confidence`, the `amendment_event_ids` that opened each slice, and provenance (`source_url`, `source_sha256`, `retrieved_at`, `parser_version`, `recorded_from = v0.3.0`, `recorded_to = null`). Earlier wording is reverse-reconstructed (one level, confidence 0.8) only from a linked footnote that quotes it, where the edit reverses unambiguously. A new `status = unknown` marks intervals before the first date the wording can be asserted.
- **`amendment_events`** (config `events`): one row per amending operation, from footnotes (Act-level footnotes kept with empty `provisions_affected`) and Act-level repeals, with deterministic IDs.
- **`judicial_events`**: the four PROCUREMENT_PLAN §2.2 seed rulings. A strike-down (IT Act s. 66A, IPC s. 497) or a stay (IPC s. 124A) splits the slices and persists on every later one; `read_down` (IPC s. 377) never changes status.
- **`jurisdictions`**: the Union, 28 States, 8 UTs and 10 historical units, with validity intervals, `successor_of`, `inherited_laws_from`, `legal_basis`, ISO 3166-2:IN codes pinned to the 2023-11-23 change (cross-checked 2026-10-25 via a secondary mirror of the ISO OBP) and an alias table (e.g. `IN-TG` → `IN-TS`).
- **`state_amendments`**: parsed from the 353 STATE AMENDMENT blocks. Unparseable entries keep `raw_text` with a null type; every row cites its v0.1.1 section as `source_url`. `valid_to` is the central Act's `repeal_date`, so CrPC, IPC and Evidence Act rows end on 2024-07-01. Section text is unchanged.
- **Crawler** (`scripts/crawlers/`): a polite, resumable HTTP client (PROCUREMENT_PLAN §6: 2 connections per host, ≥500 ms + 200–500 ms jitter, robots.txt, 10/30/60 s backoff on 429/503/504, an honest User-Agent), a content-addressed cache, a WARC/1.1 writer, and a `record` CLI (`python scripts/crawlers/record.py --portal indiacode --urls urls.txt`) for a maintainer to run from a machine that can reach the portals. Standard library only.
- **Build**: a registry of derived tables (`scripts/enrich/registry.py`); `as_of` comes from `--timestamp`, `SOURCE_DATE_EPOCH` or the input manifest, never the clock.
- **Hugging Face**: the five new tables are uploaded (they are listed in `manifest.json`) and have dataset-card configs.
- **Golden set format**: `schemas/golden_pair.schema.json` for hand-verified `(provision, date) → text` pairs (documented in `curated/README.md`); no golden data ships yet.
- **Manifest coverage**: events by operation, slices by `status` and `text_status`, judicial events by effect, and jurisdiction and state-amendment counts.

### Validator

New checks in `scripts/validate.py` for v0.3.0 manifests:

- per `(act_id, slug, language)`, slices satisfy `valid_from ≤ valid_to`, with no overlap and no gap;
- `text_status = unavailable` exactly when `full_text` is null;
- every non-first slice is opened by a known event, and every event has a footnote, judicial or repeal source;
- no slice is `in_force` after a strike-down, or during a stay until `stay_lifted`;
- every `act_id`, section, `central_act_id` and jurisdiction code resolves, including the ISO aliases and succession links;
- the coverage is recomputed.

### Coverage

| Metric | Value |
| :--- | :--- |
| Section-version slices | 64,172 (all 36,895 sections; 0 with no slice) |
| By `text_status` (`verbatim_source` / `reconstructed` / `unavailable`) | 36,190 / 31 / 27,951 |
| By `status` (`in_force` / `unknown` / `repealed` / `struck_down` / `stayed`) | 35,630 / 27,243 / 1,295 / 3 / 1 |
| Sections asserted verbatim only from `as_of` (2026-01-01), because of an undated amendment | 22,447 |
| Amendment events | 28,659 |
| By operation (substitution / insertion / omission / renumbering / extension / repeal / other) | 13,575 / 8,228 / 2,738 / 273 / 151 / 3 / 3,691 |
| Events linked to a section / with quoted `old_text` | 13,710 / 8,679 |
| Judicial events (`struck_down` / `stayed` / `read_down`) | 4 (2 / 1 / 1) |
| Jurisdictions (current / historical / ISO aliases) | 47 (37 / 10 / 7) |
| State amendments (parsed / raw) | 617 (561 / 56) from 353 sections |
| State amendments closed on 2024-07-01 | 121 (CrPC 102, IPC 18, Evidence Act 1) |

### Known limits

- Most history before the current text is `unknown`/`unavailable` until gated sources (India Code version history, the e-Gazette) are recorded with the crawler. In a hand check, 19 of 20 sampled reconstructed slices were correct. The exception is A1988-46 s. 10, where the wording matches its footnote but the source prints an implausible w.e.f. date, so the interval is wrong.
- `publication_date`, `commencement_date` and `is_retrospective` are null on every event.
- 4 state-amendment rows have no state code, and 4 have no `[Vide …]` reference.

## v0.2.0

A deterministic enrichment of the v0.1.1 corpus. All v0.1.1 columns are kept unchanged, including the legacy `act_id`, so existing joins keep working.

### Added

- **Acts**: `work_id` (`in-central/act/{year}/{number}`, e.g. `in-central/act/1860/45`), `doc_type` (`act`), `assent_date` (ISO, parsed from `enactment_date`), `repeal_date`, `savings_clause` (e.g. `BNSS s. 531`) and `commencement_date` (null for every Act in this release).
- **Footnotes**: `section_slug` (the section in the same Act that the footnote amends, or null) and `linkage_method` (`inline_marker`, `page_order` or `act_level`). Footnotes that cannot be linked with confidence stay at Act level.
- **Mappings**: `effective_from` (`2024-07-01`) and `applies_by` (`offence_date` for BNS, `proceeding_date` for BNSS and BSA).
- **Manifest**: a `coverage` report with the footnote linkage rate overall, linked and total footnote counts with the rate per Act, link counts by method, and the number of Acts with an `assent_date`.
- **Build**: `scripts/build_dataset.py` regenerates every table, the jsonl archive and the manifest from the frozen v0.1.1 inputs (`scripts/extract_inputs.py`). The output is byte-identical for the same inputs and `--timestamp` (default: `SOURCE_DATE_EPOCH`, else the input manifest's `export_timestamp`; never the current time).
- **CI**: the pytest suite runs on every pull request.

### Changed

- The README licensing note now states s. 52(1)(q)(i)–(iv) of the Copyright Act, 1957 precisely and says that CC0 covers only the project's own contributions. The note is pending counsel review.

### Fixed

- The `w.e.f.` parser now tolerates irregular spacing and separators inside dates (`31-10- 2019`, `1-7-2024`, `1st July, 2024`), and `wef_date` is re-derived for all footnotes. Footnotes with a `w.e.f.` date: 22,490 → 22,674.
- Four v0.1.1 footnotes carried a `wef_date` that is not a calendar date (e.g. `1959-19-01`); it is now null rather than guessed.

### Validator

New checks in `scripts/validate.py`:

- `work_id` is unique;
- no slug collisions per `(act_id, structural_unit, language)`;
- every footnote `section_slug` resolves to a section of the same Act;
- every `repealed_by` (kept unchanged from v0.1.1) resolves to a known Act;
- date columns, including footnote `wef_date`, are real ISO calendar dates;
- the manifest's `coverage` matches values recomputed from the tables.

### Coverage

| Metric | Value |
| :--- | :--- |
| Acts | 861 |
| Sections | 36,895 |
| Footnotes | 28,656 |
| Footnotes with a `w.e.f.` date | 22,674 |
| Footnote linkage rate | 47.84% (0.4784) |
| Links by method (`inline_marker` / `page_order` / `act_level`) | 13,286 / 424 / 14,946 |
| Acts with an `assent_date` | 861 |

## v0.1.1

- Full BNS, BNSS and BSA text, schema-checked validation, and a single source for the Hugging Face sync.

## v0.1.0

- Initial release: 861 Central Acts, 35,836 sections and 28,653 amendment footnotes.
