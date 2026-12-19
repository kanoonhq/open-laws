---
language:
- en
license: cc0-1.0
task_categories:
- text-retrieval
- question-answering
- text-classification
tags:
- law
- legal
- india
- bare-acts
- statutes
- bns
- bnss
- bsa
- ipc
- crpc
size_categories:
- 100K<n<1M
pretty_name: "Open Laws India — Canonical Statutory Corpus"
configs:
- config_name: sections
  data_files: indian_central_act_sections.parquet
  default: true
- config_name: acts
  data_files: indian_central_acts.parquet
- config_name: footnotes
  data_files: central_act_footnotes.parquet
- config_name: mappings
  data_files: criminal_law_mappings.parquet
- config_name: versions
  data_files: indian_act_section_versions.parquet
- config_name: events
  data_files: amendment_events.parquet
- config_name: judicial_events
  data_files: judicial_events.parquet
- config_name: jurisdictions
  data_files: jurisdictions.parquet
- config_name: state_amendments
  data_files: state_amendments.parquet
- config_name: state_acts
  data_files: indian_state_acts.parquet
- config_name: state_documents
  data_files: indian_state_act_documents.parquet
- config_name: state_sections
  data_files: indian_state_act_sections.parquet
- config_name: subordinate
  data_files: subordinate_legislation.parquet
- config_name: central_supplement
  data_files: indian_central_acts_supplement.parquet
- config_name: central_supplement_documents
  data_files: indian_central_act_supplement_documents.parquet
- config_name: central_supplement_sections
  data_files: indian_central_act_supplement_sections.parquet
- config_name: subordinate_texts
  data_files: subordinate_legislation_texts.parquet
- config_name: regulator_instruments
  data_files: regulator_instruments.parquet
- config_name: commencements
  data_files: commencement_notifications.parquet
- config_name: amendment_clauses
  data_files: amendment_clauses.parquet
- config_name: work_section_versions
  data_files: work_section_versions.parquet
- config_name: central_act_index
  data_files: central_act_index.parquet
- config_name: constitution_events
  data_files: constitution_amendment_events.parquet
- config_name: state_act_amendments
  data_files: state_act_amendments.parquet
---

# Open Laws India (`kanoonhq/open-laws`)

An open, machine-readable corpus of Indian Central and State legislation, maintained by [KanoonHQ](https://kanoonhq.in), and growing towards the complete, point-in-time statutory corpus of India (see [Roadmap](#roadmap)).

This dataset provides structured, versioned, machine-readable bare acts, sections, amendment footnotes, and criminal law transition mappings (IPC ↔ BNS, CrPC ↔ BNSS, Evidence Act ↔ BSA).

> **Not legal advice.** This is a machine-readable compilation of statutory text. Verify provisions against the Official Gazette before relying on them, and always read `text_status` and `status` on a point-in-time result (see [Time layer](#time-layer-v030)).

## Dataset Summary

- **Version**: v0.9.0 (see [`CHANGELOG.md`](CHANGELOG.md))
- **Total Acts**: 861 Central Acts (1838–2023)
- **Total Sections/Provisions**: 36,895
- **Statutory Amendment Footnotes**: 28,656 (22,674 with explicit `w.e.f.` dates; 47.84% linked to a section)
- **Criminal Transition Mappings**: 107 key provisions (IPC→BNS, CrPC→BNSS, IEA→BSA)
- **Time layer (v0.3.0)**: 28,659 amendment events, 64,172 section-version slices, 4 judicial events, 47 jurisdictions and 617 state amendments. Most history before the current text is `unknown`/`unavailable` until gazette sources arrive; see [Time layer](#time-layer-v030).
- **State Acts (v0.4.0)**: 9,170 works and 9,999 documents from 35 States and UTs (every one India Code lists State Acts for; Lakshadweep has no legislature and none), with 245,350 section rows of **machine-extracted** text (81.6% of documents with text segmented into sections), and a catalogue of 48,865 rules, notifications, orders and other subordinate instruments under State and Central Acts. Built from a checksummed mirror of India Code; see [State Acts and subordinate legislation](#state-acts-and-subordinate-legislation-v040).
- **Central supplement (v0.5.0)**: 105 Central Acts India Code lists but the main corpus lacks, among them the Code on Wages, 2019, the Code on Social Security, 2020, the Mediation Act, 2023, the Telecommunications Act, 2023 and the Central Excise Act, 1944, with 3,284 section rows of **machine-extracted** text; see [Central supplement](#central-supplement-v050).
- **Subordinate legislation text (v0.6.0)**: the **machine-extracted** text of all 23,171 PDFs behind the 48,865 catalogued rules, notifications and orders (22,656 with usable text, about 410 million characters), each tagged with the jurisdictions of the Acts it is made under. Scans without a text layer are OCR'd; see [Subordinate legislation text](#subordinate-legislation-text-v060).
- **Central Acts after mid-2024 and the Constitution (v0.7.0)**: 117 more Central Acts of 2019–2026 (Gazette of India copies hosted by PRS) and the Constitution of India as on 1 May 2026, segmented into 473 articles, in the Central supplement (`source` column); see [Central supplement](#central-supplement-v050).
- **Central amending Acts of 2000–2018 and Hindi OCR (v0.8.0)**: 220 more Central Acts from PRS's gazette copies (337 in all), and Devanagari scans OCR'd in Hindi, which gives text to 342 more rules and notifications PDFs and 21 State Act documents.
- **Gazettes, regulators and the State time layer (v0.9.0)**: 1,008 State Acts of 2005–2026 read from 16 State Gazettes (10,178 State works, 254,399 section rows in all); 761 more Acts of Parliament of 1953–2026 from the Extraordinary Gazette of India, among them the Finance and Appropriation Acts after 2023 (1,204 Central supplement works); 4,062 gazetted instruments of ten regulators (SEBI, RBI, IRDAI, PFRDA, IFSCA, IBBI, CCI, TRAI, CERC, FSSAI); 754 commencement dates; 11,985 amending clauses and 33,086 dated section versions of the 482 State and supplement Acts amended in the dataset; an index of every Act of Parliament number since 1950, present or missing; and OCR in nine more Indian scripts. See [Gazettes, regulators and the State time layer](#gazettes-regulators-and-the-state-time-layer-v090).
- **Coverage**: Central Acts through December 2026 as far as PRS and the Extraordinary Gazette of India on archive.org hold them (2,193 Act numbers since 1950 are still missing; `central_act_index` lists them), and State Acts as India Code held them in mid-2024 plus what 16 State Gazettes publish after that. Not yet included: the historical wording of most sections, State commencement notifications, and State Acts after mid-2024 of States whose Gazettes the archive.org mirror lacks or the parser cannot read.
- **License**: [CC0 1.0 Universal (Public Domain Dedication)](https://creativecommons.org/publicdomain/zero/1.0/)

---


## Browsing the dataset

`python scripts/build_viewer.py` writes `viewer/index.html`, one self-contained page (no network needed) that browses a built `data/`: every Central and State/UT Act and the Constitution by jurisdiction, with search, filters (decade, type, source, text status) and sorting, a panel per Act with its sources and the rules and notifications made under it, and an overview of counts per jurisdiction. Open it in a browser; it is regenerated from `data/`, so it always shows the release it was built from.

## Source PDFs

The build reads text records only, so the PDFs are needed only to re-extract text. The `prs` and `constitution` gazette PDFs are in this dataset repo as `pdfs/{sha256}.pdf` (`scripts/push_gazette_pdfs.py`). The India Code mirror's 33,351 PDFs and their text records are backed up to [kanoonhq/open-laws-pdfs](https://huggingface.co/datasets/kanoonhq/open-laws-pdfs) as `pdfs/{sha256[:2]}/{sha256}.pdf` and `texts/{sha256[:2]}/{sha256}.json` (`scripts/push_mirror_pdfs.py`, which can then prune local copies whose text is already extracted). A row's `source_sha256` names its PDF in either place.
## File Structure

| File | Config | Description |
| :--- | :--- | :--- |
| `indian_central_acts.parquet` | `acts` | One row per Act: `work_id`, legacy `act_id`, `doc_type`, title, act number, enactment date as printed (raw text, e.g. `[6th October, 1860.]`) and parsed as `assent_date`, keyword-inferred category, repeal status (`is_repealed`, `repeal_date`, `repealed_by`, `savings_clause`). |
| `indian_central_act_sections.parquet` | `sections` | All 36,895 sections with clean text, chapter hierarchy, and canonical slugs. |
| `central_act_footnotes.parquet` | `footnotes` | 28,656 statutory amendment footnotes with parsed Amending Acts, `w.e.f.` dates and, where the evidence allows, the `section_slug` they amend. |
| `criminal_law_mappings.parquet` | `mappings` | Curated crosswalk of key provisions: IPC→BNS 2023, CrPC→BNSS 2023 and Indian Evidence Act→BSA 2023. `old_section` is null for provisions new in the 2023 codes; `new_section` is null for provisions with no successor. Each row carries `effective_from` and `applies_by`. |
| `indian_act_section_versions.parquet` | `versions` | Bi-temporal slices of every section: the wording (or its absence) valid over `[valid_from, valid_to)`, with `status`, `text_status`, `confidence` and provenance. 64,172 slices covering all 36,895 sections. |
| `amendment_events.parquet` | `events` | One row per amending operation (28,659), built from the footnotes and Act-level repeals. |
| `judicial_events.parquet` | `judicial_events` | Curated rulings that strike down, stay or read down a provision (4 seed rows). |
| `jurisdictions.parquet` | `jurisdictions` | The Union, 28 States, 8 UTs and 10 historical units (47 rows) with validity intervals, succession links and ISO 3166-2:IN codes and aliases. |
| `state_amendments.parquet` | `state_amendments` | 617 state amendments to Central Acts, parsed from the 353 STATE AMENDMENT blocks in section text. |
| `indian_state_acts.parquet` | `state_acts` | One row per State or UT work (10,178): jurisdiction-qualified `work_id` (`in-mh/act/2018/18`), `jurisdiction`, `enacting_jurisdiction`, `source` (`india_code_mirror`, or `state_gazette` from v0.9.0), title, year, number, dates, `document_count`, `section_count`, `text_status` and provenance. |
| `indian_state_act_documents.parquet` | `state_documents` | One row per PDF of a work (11,007): `document_id`, `text_source`, `text_status`, `language`, `is_art_348_translation`, `segmentation`, `section_count` and provenance. |
| `indian_state_act_sections.parquet` | `state_sections` | Machine-extracted text of every document with text (254,399 rows): `preamble` and `section` rows where segmentation passed its confidence gate, else one `document` row. Over 50 MB it is split by jurisdiction into `indian_state_act_sections/{code}.parquet`. |
| `subordinate_legislation.parquet` | `subordinate` | A catalogue (metadata, no text) of 48,865 rules, notifications, circulars, regulations, orders, ordinances and statutes, each attached to its parent State work or Central Act. |
| `indian_central_acts_supplement.parquet` | `central_supplement` | One row per Central work not in `indian_central_acts` (1,204), with its `source` (`india_code_mirror`, `prs`, `constitution`, `egazette`): `work_id` (`in-central/act/2019/29`), legacy `act_id`, title, year, number, ministry, dates, `document_count`, `section_count`, `text_status` and provenance. |
| `indian_central_act_supplement_documents.parquet` | `central_supplement_documents` | One row per PDF of a supplement work (1,202), with the columns of `indian_state_act_documents`. |
| `indian_central_act_supplement_sections.parquet` | `central_supplement_sections` | Machine-extracted text of every supplement document (18,532 rows), with the columns of `indian_state_act_sections`. |
| `subordinate_legislation_texts.parquet` | `subordinate_texts` | Machine-extracted text of each subordinate PDF (23,171 rows), joined to `subordinate_legislation` on `source_sha256`: `parent_jurisdictions`, `item_count`, `text_source`, `text_status`, `language`, `text_chars`, `text`. Over 50 MB it is split by the first hex digit of the hash into `subordinate_legislation_texts/{0-f}.parquet`. |
| `regulator_instruments.parquet` | `regulator_instruments` | Gazetted instruments of ten regulators (4,062): `regulator`, `statute`, `gazette_date`, `gazette_id`, `title`, `instrument_type` (`regulations`, `notification`, `order`, `draft`, …), `subject`, `text_source`, `text_status`, `language`, `text` and provenance (`source_url`, `pdf_url`, `egazette_url`, `source_sha256`). |
| `commencement_notifications.parquet` | `commencements` | One row per appointed date (754) in a notification bringing a Central Act, or some of its provisions, into force: `commencement_date`, `act_citation`, `work_id` when resolved, `provisions`, `whole_act`, `sections`, `except_sections`, `territory`, the Gazette's date and ID, and the notice's text URL and SHA-256. |
| `amendment_clauses.parquet` | `amendment_clauses` | One row per operative clause of an amending Act, State or Central (11,985): `amending_work_id`, `target_work_id`, `target_unit`, `target_section`, `operation`, `whole_section` with its `new_text` where printed, the `clause_text`, and `effective_date` with its `effective_basis` (own commencement clause, assent, or a `commencement_notification_id`). |
| `work_section_versions.parquet` | `work_section_versions` | Dated versions (33,086) of each section of the State and supplement Acts amended in the dataset (482 works): `valid_from`/`valid_to`, `status`, `text_status` (`as_enacted`, `substituted`, `inserted`, `amended_not_reconstructed`, …), `full_text` where printed, and the `amendment_clause_ids` still to apply where it is not. |
| `central_act_index.parquet` | `central_act_index` | Every Act of Parliament number since 1950 (4,020): `act_year`, `act_number`, `status` (`present` or `missing`) and, when present, its `work_id`, title and table. |
| `constitution_amendment_events.parquet` | `constitution_events` | Amendments to the Constitution from its footnotes (573): `amendment_number` and year, `host_section` (the article), `provisions_affected`, `operation`, `wef_date` and the footnote. |
| `state_act_amendments.parquet` | `state_act_amendments` | State Acts that amend, repeal or validate another Act (1,983): `amending_work_id`, `operation`, `amended_citation`, resolved to `amended_work_id` (State) or `amended_act_id` (Central) where possible. |
| `indian_central_acts_complete.jsonl.gz` | — | Hierarchical complete archive (each line is an Act with nested sections and footnotes). |
| `manifest.json` | — | Row counts, sizes and SHA-256 checksums for every file, plus a `coverage` report (footnote linkage; events by operation; slices by `status` and `text_status`; judicial events by effect; jurisdiction and state-amendment counts; the State Act census per jurisdiction: works, documents, text status, segmented share and subordinate items). |

Parquet files are zstd-compressed. On the Hugging Face Hub they sit at the repository root; in the GitHub repository they live under `data/`.

### Columns added in v0.2.0

Every v0.1.1 column is kept unchanged, including the legacy `act_id` (`A1860-45`), so existing joins keep working. New columns are null where the value is unknown.

| Table | Column | Description |
| :--- | :--- | :--- |
| `acts` | `work_id` | Jurisdiction-qualified ID, `in-central/act/{year}/{number}` with no zero-padding (e.g. `in-central/act/1860/45`). Unique; pattern `^in-[a-z]+/[a-z_]+/[0-9]{4}/[0-9A-Za-z-]+$`. |
| `acts` | `doc_type` | Instrument type. `act` for every current row. |
| `acts` | `assent_date` | ISO date parsed from `enactment_date`; the raw string is kept. |
| `acts` | `commencement_date` | Null for every Act in v0.2.0. The column exists so the schema stays stable until it is filled. |
| `acts` | `repeal_date` | ISO date of repeal, parsed from `repeal_reason` for repealed Acts. |
| `acts` | `repealed_by` | Existing v0.1.1 column, kept unchanged. The validator checks that it resolves to a known Act. |
| `acts` | `savings_clause` | The transition provision for pending matters, e.g. `BNSS s. 531`. |
| `footnotes` | `section_slug` | Slug of the section the footnote amends, always in the same Act; null when the footnote could not be linked. |
| `footnotes` | `linkage_method` | How the link was made: `inline_marker` (the section's inline marker matches the footnote number on the aligned page), `page_order` (the footnote sits between two `inline_marker` links to the same section on the same page) or `act_level` (not linked; `section_slug` is null). When the evidence is unclear, no link is made. |
| `mappings` | `effective_from` | `2024-07-01` for every mapping, the date the 2023 codes came into force. |
| `mappings` | `applies_by` | Which date selects the code: `offence_date` for BNS (`A2023-45`) mappings, `proceeding_date` for BNSS and BSA mappings. |

`wef_date` is re-derived for all footnotes by a parser that tolerates irregular spacing and separators (`31-10- 2019`, `1-7-2024`, `1st July, 2024`), so fewer `w.e.f.` dates are dropped than in v0.1.1.

## Time layer (v0.3.0)

v0.3.0 adds a point-in-time layer, built offline from the v0.2.0 tables plus small curated inputs in [`curated/`](curated/). Nothing in it is guessed: where the wording or a date cannot be shown from the sources, the row says so.

> **Honest caveat.** The only verbatim text the corpus has is the v0.1.1 snapshot of today's consolidated wording. Earlier wording is recovered only where a footnote quotes it and the edit reverses unambiguously (31 slices). For most sections, the history before the current text is `status = unknown` with `text_status = unavailable` (27,243 slices), and 22,447 sections can be asserted verbatim only from the build's `as_of` date (2026-01-01), because their Act has an undated amendment. This will improve once gated sources (India Code version history and the e-Gazette) are recorded with the crawler. A point-in-time query that returns `unknown` or `unavailable` means "not known from this dataset", not "not in force".

### Tables

**`indian_act_section_versions`** (config `versions`): one row per slice of a section, valid over `[valid_from, valid_to)`. `valid_to` is null on the open-ended last slice. Slices never overlap per `(act_id, slug, language)`, and the chain has no gaps, so a date returns at most one row. Each row has `id` (`{act_id}:{slug}:{valid_from}`), `version_number`, `heading`, `full_text`, `status`, `text_status`, `confidence`, and `amendment_event_ids` (the events or rulings that opened the slice). It also has provenance: `source_url`, `source_sha256`, `retrieved_at`, `parser_version`, and `recorded_from`/`recorded_to` (`v0.3.0`/null on first publication; a later correction supersedes a row instead of editing it).

**`amendment_events`** (config `events`): one row per amending operation. Each row has an `operation` (`substitution`, `insertion`, `omission`, `renumbering`, `extension`, `repeal`, `other`), the `amending_citation` (e.g. `Act 13 of 2013, s. 9`) and `amending_instrument_id` when that Act is in the corpus, `wef_date`, the quoted `old_text` when the footnote quotes exactly one span, `footnote_ids`, and `provisions_affected` (`[slug]` for a linked footnote, `[]` for an Act-level one, so no change is lost). `publication_date` and `commencement_date` are null until gazette sources exist, and `is_retrospective` is null unless both of its dates are known. IDs are deterministic, e.g. `A1860-45:ev:A2013-13:s9`, with a numeric suffix on collision.

**`judicial_events`** (config `judicial_events`): the four seed rulings in PROCUREMENT_PLAN §2.2. `struck_down` (IT Act s. 66A from 2015-03-24; IPC s. 497 from 2018-09-27) and `stayed` (IPC s. 124A from 2022-05-11) split a section's slices at `decision_date`. They persist on every later slice: a strike-down is final, and a stay lasts until a `stay_lifted` ruling. `read_down` (IPC s. 377) and `upheld` are recorded but never change `status`, so the enacted wording stays in force.

### Reading `status` and `text_status`

| `text_status` | `confidence` | Meaning |
| :--- | :--- | :--- |
| `verbatim_source` | 1.0 | The v0.1.1 text, verbatim. Asserted only from a date at which it can be shown to stand. |
| `reconstructed` | 0.8 | Reverse-reconstructed from one footnote that quotes the replaced wording (`Subs. … for "…"`, an `Ins.` span removed, or a `***` omission restored). One level back only. |
| `unavailable` | 0.0 | The wording for this interval is not known. `full_text` and `heading` are null. |

| `status` | Meaning |
| :--- | :--- |
| `in_force` | The provision is in force over the interval. |
| `unknown` | The interval comes before the first date from which the section's wording can be asserted: an amendment of the Act, linked or not, or undated, may have changed it. Always paired with `unavailable`. |
| `struck_down`, `stayed` | A ruling in `judicial_events` affects the provision. |
| `repealed` | The Act was repealed (e.g. IPC, CrPC and Evidence Act from 2024-07-01). The slice keeps the last verbatim text. |

The schema also reserves `not_commenced`, `omitted`, `expired` and `ordinance_lapsed`; no v0.3.0 row uses them. Consumers must surface both columns: `reconstructed` text is labelled, `unavailable` returns no text, and `unknown` is not evidence that the provision was in force.

### Point-in-time query (PROCUREMENT_PLAN §3)

Dates are stored as ISO `YYYY-MM-DD` strings, so cast them (or compare as strings) in DuckDB:

```sql
-- IPC s. 376 as of 15 August 2000
SELECT act_id, section_number, heading, full_text,
       status, text_status, confidence, amendment_citation
FROM 'hf://datasets/kanoonhq/open-laws/indian_act_section_versions.parquet'
WHERE act_id = 'A1860-45'
  AND slug = '376'
  AND CAST(valid_from AS DATE) <= DATE '2000-08-15'
  AND (valid_to IS NULL OR CAST(valid_to AS DATE) > DATE '2000-08-15')
  AND recorded_to IS NULL            -- latest dataset assertion
ORDER BY valid_from DESC
LIMIT 1;
```

On the v0.3.0 data this returns one row: `status = unknown`, `text_status = unavailable` over [1860-10-06, 2024-07-01), because the IPC's footnotes carry undated amendments. Using the same query, IT Act s. 66A (`A2000-21`, slug `66a`) on 2016-01-01 is `struck_down`, and IPC s. 124A (slug `124a`) on 2023-01-01 is `stayed`.

### Jurisdictions and state amendments

**`jurisdictions`** has one row per code: `IN-CENTRAL`, the current States and UTs under their ISO 3166-2:IN codes (e.g. `IN-MH`), and historical units such as Bombay State, undivided Punjab, UP, MP, Bihar and Andhra Pradesh, and the State of J&K (`IN-HIST-…`). `valid_from`/`valid_to` bound each unit; `valid_from` is null for units that existed before 1956-11-01 with no start date citable from the corpus (earlier history is not modelled); the State of Andhra starts 1953-10-01 (Andhra State Act, 1953). `successor_of` and `inherited_laws_from` follow the reorganisations (Bombay 1960, Punjab 1966, the 2000 splits, AP/Telangana 2014, J&K 2019), and `legal_basis` cites the corpus provisions behind each row. `iso_aliases` resolves former or alternate codes (e.g. `IN-TG` → `IN-TS`, `IN-CT` → `IN-CG`). The pinned ISO version and the verification date are in `iso_version` and `iso_verified_on`; codes cite the ISO Online Browsing Platform as `source_url` but were cross-checked via a secondary mirror (en.wikipedia ISO_3166-2:IN), not the OBP directly. `iso_status` is `unverified` where a code could not be checked.

**`state_amendments`** has one row per state entry in a section's STATE AMENDMENT block: `central_act_id`, the host `section_id`/`section_slug`, the amended `section_number` where it is stated, `state_name` as printed and its `state_jurisdiction` code, the `[Vide …]` `state_act_reference`, `amendment_type` (`substitution`, `insertion`, `omission`, `proviso`) and `amended_text`. 560 of the 617 rows are fully parsed. The other 57 keep their `raw_text` with a null type or state code (mostly entries that make several kinds of change at once). `valid_to` is the central Act's `repeal_date`, so CrPC, IPC and Evidence Act state amendments (121 rows) end on 2024-07-01 and do not carry over to the 2023 codes. A state name maps only to the unit that existed for the whole year of its reference (e.g. "Madhya Pradesh Act 21 of 1995" → `IN-HIST-MP`). The STATE AMENDMENT text also stays in the section text, unchanged.

### Recording portal snapshots (crawler)

The portals (India Code, e-Gazette) block the build environment, so the gated sources are captured with a polite, resumable recorder that a maintainer runs from a machine that can reach them. It uses only the standard library and follows PROCUREMENT_PLAN §6. Each host gets at most 2 connections and at least 500 ms (plus 200–500 ms of jitter) between requests. It honours robots.txt, backs off 10 s → 30 s → 60 s on 429/503/504, and sends an honest User-Agent naming this repository; a browser User-Agent is refused, never spoofed. Check the portal's terms before crawling it.

```bash
# urls.txt: one URL per line; blank lines and # comments are ignored
python scripts/crawlers/record.py --portal indiacode --urls urls.txt \
    [--cache-root .cache] [--user-agent "open-laws-crawler/0.3.0 (+https://github.com/kanoonhq/open-laws)"] [--workers 2]
```

The output goes to `.cache/{portal}/` (gitignored):

- `responses/{request sha256}.json`: the response metadata.
- `bodies/{body sha256}`: the raw response bodies.
- `warc/{sha256}.warc.gz`: WARC/1.1 request and response records, one gzip member each.
- `index.jsonl`: one line per URL, with `status`, `source_sha256`, `retrieved_at` and `warc_file`.

A re-run makes no repeat requests for URLs already cached, so an interrupted crawl resumes where it stopped. The command exits non-zero if any URL failed. Portal-specific parsers will come once recorded snapshots exist.

### Building from source

The tables are a deterministic enrichment of the frozen v0.1.1 release (the `data/` tree at commit `7222593`). From a clone of the GitHub repository:

```bash
python scripts/extract_inputs.py    # git archive 7222593 data/ -> .cache/inputs/v0.1.1/
python scripts/build_dataset.py --input-dir .cache/inputs/v0.1.1 --output-dir data \
    --mirror-dir .cache/mirror --timestamp 2026-01-01T00:00:00+00:00
python scripts/validate.py
```

From v0.4.0 the build also needs the India Code mirror inputs in `--mirror-dir` (default `.cache/mirror`); it fails without them, so a release never ships without its State tables. See [Fetching and extracting the mirror](#fetching-and-extracting-the-mirror).

Given the same inputs and `--timestamp` (default: `SOURCE_DATE_EPOCH`, else the input manifest's `export_timestamp`; never the current time), the output is byte-identical, so anyone can reproduce the SHA-256 values in `manifest.json`. The validator checks the schemas and date formats, `work_id` uniqueness, slug collisions per `(act_id, structural_unit, language)`, that each footnote's `section_slug` resolves to a section of the same Act, that `repealed_by` resolves to a known Act, and that the manifest's `coverage` matches recomputed values. For v0.3.0 it also enforces the time-layer invariants: per `(act_id, slug, language)`, slices satisfy `valid_from ≤ valid_to` with no overlap or gap; `text_status = unavailable` exactly when `full_text` is null; every later slice is opened by a known event, and every event has a source; no slice is `in_force` after a strike-down or during a stay; and every Act, section and jurisdiction code (including the ISO aliases) resolves. The v0.4.0 checks are listed under [Validation](#validation-v040).

## State Acts and subordinate legislation (v0.4.0)

v0.4.0 adds the Acts of every State and Union territory on India Code (35 jurisdictions: India Code lists no Lakshadweep Acts) and a catalogue of the subordinate legislation made under State and Central Acts.

> **Machine-extracted text.** State Act text is extracted by `pdftotext` from the PDFs India Code publishes, often from an OCR layer the uploader made. It is **not verbatim** and has not been proofread: expect OCR errors, margin notes interleaved with the text, and broken words. Read `text_source` and `text_status` on every document, and check the PDF (`pdf_url`, or the byte-identical `mirror_url`) before relying on any wording.

### Tables

**`indian_state_acts`** (config `state_acts`): one row per work. `work_id` is `in-{state}/{doc_type}/{year}/{number}` (PROCUREMENT_PLAN §2.1; lower case, no zero padding, e.g. `in-mh/act/2018/18`), so a State Act never collides with a Central Act of the same number and year. `jurisdiction` is a `jurisdictions.parquet` code. `enacting_jurisdiction` is the unit whose legislature made the Act: the same code, unless the Act predates it (e.g. undivided Andhra Pradesh, `IN-HIST-AP`, or the State of J&K before 2019-10-31, `IN-HIST-JK`); it is null when the enactment date is unknown. `doc_type` (`act`, `ordinance`, `regulation`, `rule`) is inferred from each record's title and is part of the work key (jurisdiction, `doc_type`, year, number): India Code numbers Ordinances, Regulations and Rules in their own series, so Ordinance V and Act V of one year are two works. A work takes its fields from its lowest-numbered India Code (DSpace) item, so they are stable across rebuilds.

**`indian_state_act_documents`** (config `state_documents`): one row per PDF of a work, `document_id = {work_id}/doc/{dspace_item}`. The same item listed in several mirror batches collapses into one document; different PDFs of one work (consolidations, Bills, re-uploads) stay separate documents. Each document has:

| Column | Values |
| :--- | :--- |
| `text_source` | `born_digital`, `ocr_layer` (the PDF producer or creator names OCR software), `tesseract_ocr` (a scan with no text layer, OCR'd by this project: v0.6.0), `none` |
| `text_status` | `extracted`; `no_text_layer` (under 200 non-space characters: a scan with no text layer); `legacy_font` (pre-Unicode Devanagari fonts, unreadable as text); `extraction_failed` (the extractor could not read the PDF); `not_a_pdf` (the mirror holds India Code's "500 Server Error/404" page in place of the PDF). Every PDF has a text record (the build fails otherwise); a work's `text_status` is `no_document` only when it has no PDF |
| `language` | `en`, `hi` or `mixed`, from letter counts |
| `is_art_348_translation` | the text is an English translation published under Article 348(3), so the authoritative text is in another language |
| `segmentation`, `section_count` | `segmented` with its section count, or `unsegmented` |
| `text_chars` | length of the whitespace-normalised text that the document's section rows tile (null unless `extracted`) |

**`indian_state_act_sections`** (config `state_sections`): the text of every `extracted` document, exactly once. Where the segmenter's confidence gate passes (a chain of section heads from section 1, at least 2 sections, covering at least 60% of the text), the rows are an optional `preamble` and one `section` row per section (`{document_id}/~preamble`, `{document_id}/~sec_{slug}`), with `jurisdiction`, `section_number`, `heading` (the marginal note, where one sits on the head line), `full_text` and `ordinal`. Otherwise the document is one `document` row (`{document_id}/~document`). Whitespace is normalised and nothing is rewritten: the rows tile the normalised text, with at most one space dropped at each cut. No other document has rows. Over 50 MB the table is partitioned by jurisdiction under `indian_state_act_sections/{code}.parquet`; the Hub config reads all the parts.

**`subordinate_legislation`** (config `subordinate`): a catalogue, with metadata and no text, of the rules, notifications, circulars, regulations, orders, ordinances and statutes India Code lists under an Act. There is one row per distinct (parent, PDF, category, date, title), with `id = {parent work_id}~{category}/{sha256[:16]}`, `category`, `issued_date` (ISO, or null when only a year or an impossible date is printed), `title` and provenance. A State item's `parent_work_id` is its `indian_state_acts` work. A Central item's `parent_act_id` is the `indian_central_acts` row with the same year and number. When no such row exists, `parent_act_id` is null and `parent_title` names the Act (357 of 365 Central parents resolve; their items are 21,727 of 23,814).

Every work, document and subordinate item carries `source_url` (the India Code handle), `pdf_url` (the India Code file), `mirror_url` (the same bytes on archive.org) and `source_sha256`. The manifest's `coverage` holds the per-jurisdiction census: works, documents, text status, segmented share and subordinate items.

### Mirror provenance: why India Code is not crawled directly

India Code (behind Akamai) and legislative.gov.in answer this project's crawler with HTTP 403. The crawler always sends an honest User-Agent and never spoofs a browser, so it cannot crawl them directly. v0.4.0 is instead built from a public, checksummed mirror of India Code:

- **Metadata**: the Hugging Face dataset [`RUDXLABS/india-central-state-acts`](https://huggingface.co/datasets/RUDXLABS/india-central-state-acts), pinned at revision `a2d267184d66fc260a712e4c4eea1aa40f0af5b2`: India Code's own per-Act metadata, crawled in mid-2024 (34,524 records).
- **PDFs**: the Internet Archive item [`india-central-state-acts`](https://archive.org/details/india-central-state-acts), whose PDFs are named `{sha256}.pdf` inside 256 zip shards. Every fetched byte is verified against its SHA-256 name.

Every row still cites India Code as its primary source (`source_url`, `pdf_url`); the mirror is only how the bytes were retrieved (`mirror_url`, `source_sha256`). The mirror is a mid-2024 snapshot, so Acts made after that are absent.

### Fetching and extracting the mirror

```bash
# 1. Fetch the pinned metadata and the PDFs the State tables need (resumable,
#    polite per PROCUREMENT_PLAN §6, checksum-verified) into .cache/mirror/.
python scripts/crawlers/mirror.py --select state [--limit N] [--workers 8]
# 2. Turn each cached PDF into a text record, .cache/mirror/texts/{sha256}.json
#    (needs poppler's pdfinfo and pdftotext; resumable and parallel).
python scripts/extract_mirror_texts.py --select state [--workers N]
# 3. Build (it reads the metadata and text records, never a PDF) and validate.
python scripts/build_dataset.py --input-dir .cache/inputs/v0.1.1 --output-dir data \
    --mirror-dir .cache/mirror --timestamp 2026-01-01T00:00:00+00:00
python scripts/validate.py
```

`--select subordinate` (or `all`) fetches the subordinate PDFs as well (v0.6.0: about 27 GB, 23,171 files). Add `--ocr` to `extract_mirror_texts.py` to OCR scans with no text layer (needs `tesseract` and `pdftoppm`). The `pdftotext` version is recorded in each document's `extractor`. Rebuilds are byte-identical only with the same text records.

### Querying State Acts (DuckDB)

```sql
-- Maharashtra Acts of 2018, with how much of each is section-segmented
SELECT w.work_id, w.title, d.text_status, d.text_source, d.segmentation, d.section_count
FROM 'hf://datasets/kanoonhq/open-laws/indian_state_acts.parquet' w
JOIN 'hf://datasets/kanoonhq/open-laws/indian_state_act_documents.parquet' d USING (work_id)
WHERE w.jurisdiction = 'IN-MH' AND w.act_year = 2018
ORDER BY w.work_id;

-- The rules and notifications made under the Indian Penal Code
SELECT category, issued_date, title, pdf_url
FROM 'hf://datasets/kanoonhq/open-laws/subordinate_legislation.parquet'
WHERE parent_act_id = 'A1860-45'
ORDER BY issued_date NULLS LAST;
```

If the sections table is partitioned, read it as `'hf://datasets/kanoonhq/open-laws/indian_state_act_sections/*.parquet'`.

### Validation (v0.4.0)

For a v0.4.0 manifest the validator also checks that:

- every State table row matches its JSON schema;
- work, document, section and subordinate IDs are unique;
- every document's work and every section row's document exist;
- every `extracted` document has section rows (ordinals 1..n: one `document` row, or a preamble and sections), and a document with any other `text_status` has none;
- the rows agree with the document's `segmentation` and `section_count`;
- the rows conserve the text: their `full_text` lengths sum to the document's `text_chars`, less at most one dropped space per cut;
- every `jurisdiction`, `enacting_jurisdiction` and `parent_jurisdiction` is a jurisdiction code;
- `mirror_url` is the archive.org URL of the PDF named by `source_sha256` (null exactly when it is);
- every subordinate item's parent resolves: `parent_work_id` to an `indian_state_acts` work of the same jurisdiction, and `parent_act_id` to an `indian_central_acts` row.

From v0.5.0 the same document and section checks run on the Central supplement tables, and the validator also checks that:

- State table rows are never `IN-CENTRAL` and supplement rows always are;
- no supplement work is an Act the corpus holds, by `act_id` or by the year of an Act's `act_number`;
- a Central subordinate item's `parent_work_id`, when set, is a supplement work, and only when `parent_act_id` is null.

From v0.6.0 it also checks that every subordinate text is the PDF of a subordinate item, that its `item_count` and `parent_jurisdictions` agree with those items, and that `text` is set, with `text_chars` its length, exactly when `text_status` is `extracted`.

That the rows tile the extracted text is checked by the build tests against the text records; `data/` does not ship the text records.

---

## Central supplement (v0.5.0)

The main Central corpus (`indian_central_acts`, from India Code's structured data) has 861 Acts and only three from 2023. The India Code mirror lists 105 Central works the corpus lacks: 31 from 2019 to 2024 (the Labour Codes, the Mediation Act, the Telecommunications Act, the Post Office Act and others), the Central Excise Act, 1944, and pre-1947 Acts India Code files as Central (many Bengal, Bombay and Central Provinces Acts). v0.5.0 adds them as three tables built exactly as the State ones are:

- **`indian_central_acts_supplement`** (config `central_supplement`): one row per work, `work_id = in-central/{doc_type}/{year}/{number}`, with the legacy `act_id` (`A2019-29`), `ministry` and `department` from the mirror. A work is in the supplement only when no corpus Act has its `act_id`, or an `act_number` of the same number and year (the LLP Act, 2008 is `A2008-6` in the corpus but Act 6 of 2009), so no Act is in both. 103 works have a PDF with extracted text; 2 have no PDF.
- **`indian_central_act_supplement_documents`** (config `central_supplement_documents`): one row per PDF, with the columns, classification and segmentation of the State documents.
- **`indian_central_act_supplement_sections`** (config `central_supplement_sections`): 3,284 rows of **machine-extracted** text (82 of 103 documents segmented into sections, 79.6%).

**v0.7.0** adds a `source` column and two more sources. `prs`: 117 Central Acts of 2019–2026 that neither the corpus nor the mirror has, from the Gazette of India copies PRS Legislative Research hosts (`scripts/crawlers/prs.py`, at PRS's 10-second crawl delay). Most are amending Acts, which India Code does not list separately; the rest are the Acts made after mid-2024, among them the Boilers Act, the Immigration and Foreigners Act, the Merchant Shipping Act and the Waqf (Amendment) Act, 2025 and the Delimitation Act, 2026. The number, assent date and short title are read from the gazette header, and `curated/gazette_act_numbers.csv` supplies the 16 numbers the overprinted Bill text garbles. `constitution`: the Constitution of India (`in-central/constitution/1950/1`, no `act_id`), the Ministry of Law and Justice's text as on 1 May 2026, through the 106th Amendment, with each of its 473 articles a section row (`~sec_21a`). Gazette rows have no `mirror_url` or `dspace_item`, and their `source_url` is the PRS listing or the pinned Hugging Face revision. PRS does not host Finance or Appropriation Acts, so those after 2023 are still missing.

**v0.8.0** fetches PRS's whole list (560 PDFs back to 1951) and adds the 220 Acts of 2000–2018 that neither the corpus nor the mirror has, nearly all amending Acts, for 337 `prs` works. PRS's list of Acts also holds 55 Ordinances (some titled as Bills) and 7 Constitution amendment Acts; neither becomes a work (an Ordinance is temporary law, numbered apart from Acts, and one that lasted was re-enacted as an Act; an amendment Act has no Act number and its text is in the Constitution). Where PRS lists an Act twice, the first PDF by SHA-256 stands for it. Older headers ("[Act No. 17 of 2010]") and OCR misreadings ("No. 39 or 2012") parse; an assent date whose year is not the Act's number year is a misreading and is left null. The source PDFs of `prs` and `constitution` rows are on the Hub as `pdfs/{sha256}.pdf` (`scripts/push_gazette_pdfs.py`), the path in `gcs_link`.

The supplement's text is machine-extracted, like the State Acts' (see the note above): it is not the verbatim text of `indian_central_act_sections`, and it has no footnotes, amendment events or section versions. Subordinate items under these Acts now name their supplement work in `parent_work_id`, so all 365 Central parents in the catalogue resolve (357 to `indian_central_acts`, 8 to the supplement). India Code files a few State Acts (e.g. the Madhya Pradesh Aadhaar Act, 2019) and pre-Independence provincial Acts as Central; the supplement keeps India Code's classification.

---

## Subordinate legislation text (v0.6.0)

v0.6.0 fetches the 23,171 PDFs behind the `subordinate_legislation` catalogue from the archive.org mirror (every one verified against its SHA-256) and adds their text:

- **`subordinate_legislation_texts`** (config `subordinate_texts`): one row per PDF, keyed by `source_sha256`, the column it shares with `subordinate_legislation`. `item_count` is the number of catalogue items that list the PDF. `parent_jurisdictions` is the sorted list of their `parent_jurisdiction` codes, so `list_contains(parent_jurisdictions, 'IN-UP')` selects Uttar Pradesh texts without a join. It holds one code for all but 45 PDFs, which are listed under Acts of more than one jurisdiction, mostly a Central Act and one State. `text_source`, `text_status` and `language` are classified exactly as for State Act documents. `text` is the whitespace-normalised text, null unless `text_status` is `extracted`. Subordinate texts are not segmented into sections.
- 22,656 PDFs (97.8%) have usable text: 15,480 born-digital, 7,181 with a scanner's OCR layer, and 100 OCR'd by this project. 459 are scans without a readable text layer, 54 use pre-Unicode fonts and 2 are India Code error pages. 18,087 are in English, 488 in Hindi and 4,081 mixed.
- 11,528 PDFs sit under Central Acts; Uttar Pradesh (2,128), Delhi (1,938), Madhya Pradesh (1,160) and Rajasthan (966) have the most among States.

**OCR.** From v0.6.0, `extract_mirror_texts.py --ocr` reads a PDF whose text layer has under 200 non-space characters with tesseract (English, 300 dpi page images). The OCR text is used only when tesseract's mean word confidence is at least 70; otherwise the PDF stays `no_text_layer`. Rows whose text came from this OCR have `text_source = tesseract_ocr` and the engine as `extractor`. This also gives text to 213 State Act documents that had none in v0.4.0, mostly Assam, Andhra Pradesh and Manipur scans. From v0.8.0, a scan English OCR cannot read gets tesseract's script detection, and a Devanagari scan is OCR'd again in `hin+eng` under the same confidence bar (`extractor` names the language). This reads 363 of the 502 such scans. Scans in other scripts (Gujarati, Bengali and so on) stay `no_text_layer` until the build can label their language.

```sql
-- Uttar Pradesh rules and notifications that mention stamp duty
SELECT i.category, i.issued_date, i.title, i.parent_title
FROM 'hf://datasets/kanoonhq/open-laws/subordinate_legislation_texts/*.parquet' t
JOIN 'hf://datasets/kanoonhq/open-laws/subordinate_legislation.parquet' i USING (source_sha256)
WHERE list_contains(t.parent_jurisdictions, 'IN-UP') AND i.parent_jurisdiction = 'IN-UP'
  AND t.text ILIKE '%stamp duty%'
ORDER BY i.issued_date NULLS LAST;
```

---

## Gazettes, regulators and the State time layer (v0.9.0)

v0.9.0 reads the Gazettes themselves, as [Public Resource](https://public.resource.org) mirrors them on archive.org (collection `gazetteofindia`), for what the India Code mirror and PRS do not hold.

### Sources

| Crawler | Reads | Gives |
| :--- | :--- | :--- |
| `scripts/crawlers/state_gazettes.py` | The State Gazette series in [`curated/state_gazettes.csv`](curated/state_gazettes.csv) | State Acts after the India Code mirror (`indian_state_acts.source = state_gazette`) |
| `scripts/crawlers/egazette.py` | The Extraordinary Gazette of India (`in.gazette.central.e.*`, and `in.gazette.e.*` before 2017) | Acts of Parliament the corpus, the mirror and PRS lack (`indian_central_acts_supplement.source = egazette`) |
| `scripts/crawlers/regulators.py` | Gazette of India items whose Ministry, Department or Office names a regulator in [`curated/regulators.csv`](curated/regulators.csv) | `regulator_instruments` |
| `scripts/crawlers/commencements.py` | Gazette of India notifications appointing the date an Act comes into force | `commencement_notifications` |

A Gazette publishes an Act when its text carries the publication formula ("The following Act of the Legislature … received the assent of the Governor on … and is hereby published …") and the Act's own number, in its assent year or the next. Bills, Ordinances and Central Acts a State Gazette republishes are left out. A Gazette of several Acts gives one work per Act, cut at each Act's header. Text comes from archive.org's own OCR of the item when it has one (`text_source = archive_org_ocr`), else from the PDF, extracted or OCR'd here.

Run the crawlers from a machine that can reach archive.org. They follow the crawl policy under [Recording portal snapshots](#recording-portal-snapshots-crawler), cache every response, and resume where they stopped; a server error is not cached, so a re-run retries only what failed:

```bash
python scripts/crawlers/state_gazettes.py --since 1900-01-01 --workers 8 --per-host 4
python scripts/crawlers/egazette.py --since 1950-01-01 --workers 8 --per-host 4
python scripts/crawlers/regulators.py --workers 8 --per-host 4
python scripts/crawlers/commencements.py --workers 8 --per-host 4
```

`--workers` is the items fetched at once and `--per-host` the requests at a time to one host (default 2). The build reads their output from `.cache/{state_gazettes,egazette,regulators,commencements}` (`--gazette-dir`, `--regulators-dir`, `--commencements-dir`).

### The State time layer

`amendment_clauses` parses every operative clause of every amending Act in the dataset, State or Central: which Act and section it amends, the operation, the new section where a whole section is substituted or inserted, and the date the clause took effect (its own commencement clause, the date of assent, or a `commencement_notifications` row). `work_section_versions` applies them to the 482 State and supplement Acts they amend. Every section of such a work has at least one version:

| `text_status` | Meaning |
| :--- | :--- |
| `as_enacted` | The wording as first enacted. |
| `substituted`, `inserted` | The wording a clause substituted or inserted, printed in full in the amending Act. |
| `amended_not_reconstructed` | A clause amended part of the section ("for the words … substitute …"). There is no `full_text`: read version `last_text_version` together with the clauses in `clauses_since_text`. |
| `consolidated` | The text of a later India Code reprint, amended to a date not known (`valid_from` null). |
| `not_available` | An interval of a consolidated work before its reprint, whose wording is not known. |
| `omitted`, `repealed` | The section was omitted, or the Act repealed. |

Dates are never guessed. `valid_from` is the date the amending Act took effect; when that is not known (commencement left to a notification the dataset lacks), it is null and `earliest_from` gives the amending Act's enactment date, before which the change cannot have taken effect. `unplaced_amendments` lists clauses of the work that name no section (a Schedule, the long title) and may affect the wording. As with the Central time layer, a version without text is not evidence that a provision was in force.

```sql
-- Section 18 of the Assam Agricultural Income Tax Act, 1939, on 1 January 1950 and on 1 January 1960
SELECT version_number, valid_from, valid_to, status, text_status, left(full_text, 80) AS text
FROM 'hf://datasets/kanoonhq/open-laws/work_section_versions.parquet'
WHERE work_id = 'in-as/act/1939/9' AND section_key = '18'
ORDER BY version_number;
-- version 1 (as_enacted) runs 1939-08-23 to 1954-09-08; version 2 (substituted) from 1954-09-08
```

### Validation (v0.9.0)

`scripts/validate.py` adds: a `state_gazette` work or document has an archive.org page as `source_url` and no `mirror_url` or `dspace_item`; every regulator instrument and commencement row has a well-formed id and, when set, an e-Gazette ID; section rows never hold more text than their document; and the manifest coverage of each new table matches the table.

---

## Quickstart Usage

### 1. Python (`datasets` library)
```python
from datasets import load_dataset

sections = load_dataset("kanoonhq/open-laws", "sections", split="train")
mappings = load_dataset("kanoonhq/open-laws", "mappings", split="train")

# Punishment for murder in the Bharatiya Nyaya Sanhita (BNS section 103)
bns_murder = sections.filter(
    lambda x: x["act_id"] == "A2023-45" and x["heading"] == "Punishment for murder."
)
print(bns_murder[0]["section_number"], bns_murder[0]["heading"])
```

### 2. DuckDB (SQL over the Hub, no download)
```sql
SELECT section_number, heading, full_text
FROM 'hf://datasets/kanoonhq/open-laws/indian_central_act_sections.parquet'
WHERE act_id = 'A1860-45' AND section_number = 'Section 302.';
```

### 3. Pandas (from a clone of the GitHub repository)
```python
import pandas as pd

df = pd.read_parquet("data/indian_central_act_sections.parquet")
print(f"Loaded {len(df)} sections across {df['act_id'].nunique()} acts.")
```

---

## Known Limitations

- Text of the Bharatiya Nyaya Sanhita, Bharatiya Nagarik Suraksha Sanhita and Bharatiya Sakshya Adhiniyam (2023) is parsed from the Gazette of India PDFs; their Schedules are not included.
- `indian_central_acts` is the v0.1.1 snapshot (861 Acts to 2023). Acts it lacks, including those of 2024–2026, are in the Central supplement (1,204 works). 2,193 Act of Parliament numbers since 1950 are in neither; `central_act_index` lists them.
- `category` is inferred from keywords in the title; 697 of 861 Acts fall back to `general`.
- `commencement_date` is null for every Act in `indian_central_acts`; `commencement_notifications` holds 754 appointed dates from the Gazette, 252 resolved to an Act in the dataset. State commencement notifications are not collected. Repeal dates and savings clauses are parsed only where `repeal_reason` states them.
- Footnotes that cannot be linked to a section with confidence stay at Act level (`linkage_method = act_level`, `section_slug` null) and stay anchored to India Code page numbers (`page_or_anchor`, e.g. `Page 18`).
- Sections hold the current consolidated text. In `indian_act_section_versions`, only 31 earlier slices have reconstructed wording; most earlier intervals are `unknown`/`unavailable`, and 22,447 sections are asserted verbatim only from 2026-01-01 (the build's `as_of`), until gazette and India Code version sources are recorded.
- `amendment_events` has no `publication_date` or `commencement_date` yet, so `is_retrospective` is always null. `judicial_events` holds only the four seed rulings.
- `state_amendments.source_url` cites the frozen v0.1.1 sections-table row the entry was parsed from (the corpus records no per-section portal URL), and `effective_date` is set only where a `(w.e.f. …)` date is printed with the reference (20 rows).
- The crosswalk covers key provisions only; it is not the full official correspondence table.
- State Act text is machine-extracted and not verbatim (see [State Acts](#state-acts-and-subordinate-legislation-v040)). PDFs with no text layer take archive.org's OCR where it exists (`archive_org_ocr`), else are OCR'd here in English, Hindi and, from v0.9.0, nine more Indian scripts (`tesseract_ocr`); poor OCR layers are not re-OCR'd, and pre-Unicode (`legacy_font`) text is not converted. Documents without text have no section rows.
- Segmentation passes its confidence gate for 81.6% of documents with text, and this varies by State: from 59.7% (Sikkim), 62.3% (Madhya Pradesh) and 68.4% (Manipur) up to 98.1% (Puducherry). Margin notes interleaved with the text are only whitespace-normalised.
- State Acts cover India Code as mirrored in mid-2024, plus the Acts 16 State Gazettes on archive.org publish after it. Other States' Gazettes are missing from the mirror or not read (West Bengal's are bound 1939–1999 volumes; Goa has 4 items of 1962); 95 State Gazette items have no text (94 Odisha), and 48 print an Act without a number the parser reads.
- `work_section_versions` applies only whole-section substitutions, insertions and omissions; a partial amendment ("for the words … substitute …") is listed in `clauses_since_text`, not applied. `valid_from` is null where the date an amendment took effect is not known.
- archive.org fails to serve 10 files (HTTP 500 on every attempt): 8 Central Acts, among them the Wakf (Amendment) Act, 2013 and the Appropriation Act, 2016, 1 regulator instrument and 1 commencement notice. About 9 commencement dates may still carry a year OCR misread.
- `regulator_instruments` holds what the regulators publish in the Gazette of India (regulations, notifications, orders), not their circulars and master directions, which are mostly not gazetted.
- Subordinate legislation text is machine-extracted and not segmented into sections, and the mirror's 855 Central records are counted in the census but do not refresh the Central corpus.

---

## Roadmap

[`PROCUREMENT_PLAN.md`](PROCUREMENT_PLAN.md) sets out the expansion: refreshing Central Acts to 2026 and adding the Constitution, a point-in-time layer (amendment events, historical section versions, commencement notifications, court rulings affecting validity), State Acts and state amendments, subordinate legislation, and per-record provenance. v0.4.0 delivers the State Acts and the subordinate catalogue from the India Code mirror, v0.5.0 the Central Acts the corpus lacked and v0.6.0 the text of subordinate legislation. v0.7.0 and v0.8.0 add Central Acts from PRS's gazette copies, the Constitution and Hindi OCR. v0.9.0 reads the Gazettes: State Acts after mid-2024, Central Acts back to 1950 with the Finance and Appropriation Acts, regulators' gazetted instruments, commencement notifications, a section-level time layer for State and supplement Acts, and OCR in nine more Indian scripts. Still to come: State commencement notifications, applying partial amendments, the Central Act numbers still missing, and regulators' circulars.

After v0.9.0, the direction is:

- **v1.0, API and MCP server.** Search, the law as it stood on any date, and every answer citing its source Gazette, for applications and AI agents. The corpus itself stays open under CC0.
- **Labour and employment compliance.** A structured layer over labour law, Central and State: obligations, deadlines, filings, penalties, and to whom each applies (State, establishment size, industry).

---

## Legal & Copyright Status

> **Pending counsel review.** Counsel has not yet reviewed this note, and it may change. It is not legal advice.

Section 52(1)(q) of the Copyright Act, 1957 is not a blanket exemption. Its four sub-clauses cover different material:
- **s. 52(1)(q)(i)** covers matter published in the Official Gazette, **except an Act of a Legislature**.
- **s. 52(1)(q)(ii)** covers an Act of a Legislature **on the condition that it is reproduced together with commentary or other original matter**.
- **s. 52(1)(q)(iii)** covers reports of government-appointed committees and commissions laid on the Table of the Legislature, unless their reproduction is prohibited.
- **s. 52(1)(q)(iv)** covers judgments and orders of courts and tribunals, unless their reproduction is prohibited.

Government works otherwise carry government copyright (s. 17(d), s. 28). The statutory text here relies on s. 52(1)(q)(ii) and is published together with original matter: structure, metadata, IDs, parsed footnotes and their section links, dates and mappings.

Licensing per source (v0.4.0, PROCUREMENT_PLAN §9):

| Source | Used for | Position |
| :--- | :--- | :--- |
| India Code (`indiacode.nic.in`) | The primary source of every State Act row (`source_url`, `pdf_url`) | Statutory text is reproduced under s. 52(1)(q), as above. |
| Internet Archive item `india-central-state-acts` | The PDF bytes (`mirror_url`, `source_sha256`), the retrieval path only | Carries the Public Domain Mark. |
| Hugging Face dataset `RUDXLABS/india-central-state-acts` (revision `a2d2671`) | Per-Act metadata (titles, numbers, dates, links) | Factual metadata, redistributed; the dataset declares the same s. 52(1)(q) basis. |
| Internet Archive collection `gazetteofindia` (Public Resource's mirror of the Gazette of India and the State Gazettes; v0.9.0) | State Acts after the India Code mirror, Central Acts from the Extraordinary Gazette, regulators' instruments and commencement notifications (`source_url`, `pdf_url`, `source_sha256`), and archive.org's OCR text of scans | Acts are reproduced under s. 52(1)(q)(ii), as above; other Gazette matter (regulations, notifications) under s. 52(1)(q)(i). |
| This project | Structure, IDs, jurisdiction resolution, classification, segmentation and the catalogue | CC0 1.0. |

**CC0 1.0 Universal applies to the project's own contributions only** (structure, metadata, annotations, IDs and reconstructions). It does not license the underlying statutory text. The packaging code and schemas are licensed under the **MIT License**. See [`LICENSE`](LICENSE) and [`PROCUREMENT_PLAN.md` §9](PROCUREMENT_PLAN.md#9-licensing-note-to-be-reviewed-before-v020).

---

## Citation (BibTeX)

```bibtex
@dataset{awasekar_open_laws_2026,
  author       = {Awasekar, Sourabh},
  title        = {Open Laws India: Canonical Machine-Readable Indian Statutory Corpus},
  version      = {v0.9.0},
  year         = {2026},
  publisher    = {KanoonHQ},
  url          = {https://github.com/kanoonhq/open-laws},
  note         = {Hugging Face dataset kanoonhq/open-laws}
}
```

Author and maintainer: [Sourabh Awasekar](https://www.linkedin.com/in/awasekar). Published by [KanoonHQ](https://kanoonhq.in). [`CITATION.cff`](CITATION.cff) has the same citation in Citation File Format.
