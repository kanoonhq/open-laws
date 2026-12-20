# Table reference

Every table, its Hugging Face config and its columns. Row counts are those of the current release; `data/manifest.json` has the exact counts, sizes and SHA-256 of every file. The JSON schemas in [`schemas/`](../schemas/) are authoritative for column types.

Parquet files are zstd-compressed. On the Hugging Face Hub they sit at the repository root; in the GitHub repository they live under `data/`. A table whose file would exceed 50 MB is partitioned into `{table}/{part}.parquet`; read it with the glob `{table}/*.parquet` (the Hub configs already do).

Dates are ISO `YYYY-MM-DD` strings. A column whose value is not known is null; nothing is guessed.

- [Identifiers](#identifiers)
- [Central Acts](#central-acts): `acts`, `sections`, `footnotes`, `mappings`
- [Central time layer](#central-time-layer): `versions`, `events`, `judicial_events`, `jurisdictions`, `state_amendments`, `constitution_events`
- [Central supplement](#central-supplement): `central_supplement`, `central_supplement_documents`, `central_supplement_sections`, `central_act_index`
- [State Acts](#state-acts): `state_acts`, `state_documents`, `state_sections`, `state_act_amendments`
- [Amending clauses and section versions](#amending-clauses-and-section-versions): `amendment_clauses`, `work_section_versions`
- [Subordinate legislation](#subordinate-legislation): `subordinate`, `subordinate_texts`
- [Gazette tables](#gazette-tables): `regulator_instruments`, `commencements`
- [Other files](#other-files)

## Identifiers

- **`act_id`**: the legacy Central Act ID, `A{year}-{number}` (e.g. `A1860-45` for the IPC). Kept on every Central table so joins from the first releases keep working.
- **`work_id`**: the jurisdiction-qualified ID of every work, `in-{jurisdiction}/{doc_type}/{year}/{number}`, lower case, no zero-padding: `in-central/act/1860/45`, `in-mh/act/2018/18`, `in-central/constitution/1950/1`. Unique across the dataset; pattern `^in-[a-z]+/[a-z_]+/[0-9]{4}/[0-9A-Za-z-]+$`. `doc_type` is part of the key, because Ordinances, Regulations and Rules are numbered in their own series (Ordinance V and Act V of one year are two works).
- **`document_id`**: `{work_id}/doc/{item}`, one per PDF of a work.
- **Section rows** of extracted text: `{document_id}/~sec_{slug}`, `{document_id}/~preamble` or `{document_id}/~document`.
- **Jurisdiction codes**: `IN-CENTRAL`, ISO 3166-2:IN codes for States and UTs (`IN-MH`), and `IN-HIST-…` for historical units; see `jurisdictions`.

## Central Acts

The verbatim Central corpus: 861 Acts (1838–2023) from India Code's structured data, with clean consolidated text.

### `indian_central_acts.parquet` (config `acts`, 861 rows)

One row per Act.

| Column | Description |
| :--- | :--- |
| `act_id`, `work_id` | Legacy and jurisdiction-qualified IDs. |
| `doc_type` | Instrument type; `act` for every row. |
| `title`, `act_number` | As printed. |
| `enactment_date` | The date as printed (raw, e.g. `[6th October, 1860.]`). |
| `assent_date` | ISO date parsed from `enactment_date` (every Act has one). |
| `commencement_date` | Null for every Act; commencement dates found in the Gazette are in `commencement_notifications`. |
| `category` | Inferred from keywords in the title; 697 of 861 fall back to `general`. |
| `is_repealed`, `repeal_reason`, `repeal_date`, `repealed_by` | Repeal status. `repeal_date` is parsed from `repeal_reason`; `repealed_by` resolves to a known Act. |
| `savings_clause` | The transition provision for pending matters, e.g. `BNSS s. 531`. |

### `indian_central_act_sections.parquet` (config `sections`, 36,895 rows)

Every section of every Act, with clean text, chapter hierarchy and a canonical `slug` (unique per `(act_id, structural_unit, language)`). The text is the current consolidated wording as India Code published it. STATE AMENDMENT blocks stay in the section text, unchanged; they are also parsed into `state_amendments`.

### `central_act_footnotes.parquet` (config `footnotes`, 28,656 rows)

Statutory amendment footnotes with the parsed amending Act and `w.e.f.` date (22,674 have one; the parser tolerates irregular forms such as `31-10- 2019`, `1-7-2024`, `1st July, 2024`).

| Column | Description |
| :--- | :--- |
| `section_slug` | Slug of the section the footnote amends, always in the same Act; null when it could not be linked. |
| `linkage_method` | `inline_marker` (the section's inline marker matches the footnote number on the aligned page: 13,286), `page_order` (between two `inline_marker` links to the same section on the same page: 424) or `act_level` (not linked: 14,946). When the evidence is unclear, no link is made. 47.84% of footnotes are linked. |
| `page_or_anchor` | The India Code page the footnote sits on (e.g. `Page 18`). |

### `criminal_law_mappings.parquet` (config `mappings`, 107 rows)

A curated crosswalk of key provisions: IPC → BNS 2023, CrPC → BNSS 2023, Indian Evidence Act → BSA 2023. `old_section` is null for provisions new in the 2023 codes; `new_section` is null for provisions with no successor. `effective_from` is `2024-07-01` for every row. `applies_by` says which date selects the code: `offence_date` for BNS, `proceeding_date` for BNSS and BSA. It is not the full official correspondence table.

## Central time layer

Point-in-time tables over the verbatim Central corpus. How to read them is in [time-layer.md](time-layer.md).

### `indian_act_section_versions.parquet` (config `versions`, 64,172 rows)

Bi-temporal slices of every one of the 36,895 sections, valid over `[valid_from, valid_to)` (`valid_to` null on the open-ended last slice). Slices never overlap per `(act_id, slug, language)` and leave no gap, so a date returns at most one row.

Columns: `id` (`{act_id}:{slug}:{valid_from}`), `act_id`, `slug`, `structural_unit`, `language`, `section_number`, `version_number`, `heading`, `full_text`, `status`, `text_status`, `confidence`, `amendment_event_ids` (the events or rulings that opened the slice), `amendment_citation`, and provenance: `source_url`, `source_sha256`, `retrieved_at`, `parser_version`, `recorded_from`/`recorded_to` (a later correction supersedes a row instead of editing it; `recorded_to IS NULL` selects the latest assertion).

### `amendment_events.parquet` (config `events`, 28,659 rows)

One row per amending operation, built from the footnotes and Act-level repeals.

| Column | Description |
| :--- | :--- |
| `id` | Deterministic, e.g. `A1860-45:ev:A2013-13:s9`, with a numeric suffix on collision. |
| `operation` | `substitution` (13,575), `insertion` (8,228), `omission` (2,738), `renumbering` (273), `extension` (151), `repeal` (3), `other` (3,691). |
| `amending_citation`, `amending_instrument_id` | E.g. `Act 13 of 2013, s. 9`; the ID when that Act is in the corpus. |
| `wef_date` | From the footnote. |
| `old_text` | The quoted earlier wording, when the footnote quotes exactly one span. |
| `footnote_ids`, `provisions_affected` | `[slug]` for a linked footnote, `[]` for an Act-level one, so no change is lost. |
| `publication_date`, `commencement_date`, `is_retrospective` | Null: no gazette dates are attached to Central footnote events yet. |

### `judicial_events.parquet` (config `judicial_events`, 4 rows)

Curated rulings that strike down, stay or read down a provision: IT Act s. 66A (struck down 2015-03-24), IPC s. 497 (struck down 2018-09-27), IPC s. 124A (stayed 2022-05-11) and IPC s. 377 (read down). Effects: `struck_down`, `stayed`, `stay_lifted`, `read_down`, `upheld`.

### `jurisdictions.parquet` (config `jurisdictions`, 47 rows)

The Union, 28 States, 8 UTs and 10 historical units.

| Column | Description |
| :--- | :--- |
| `code` | `IN-CENTRAL`, ISO 3166-2:IN codes (`IN-MH`), `IN-HIST-…` for historical units (Bombay State, undivided Punjab, UP, MP, Bihar and Andhra Pradesh, the State of J&K, …). |
| `valid_from`, `valid_to` | Bounds of the unit. `valid_from` is null for units that existed before 1956-11-01 with no start date citable from the corpus; the State of Andhra starts 1953-10-01. |
| `successor_of`, `inherited_laws_from` | The reorganisations: Bombay 1960, Punjab 1966, the 2000 splits, AP/Telangana 2014, J&K 2019. |
| `legal_basis` | The corpus provisions behind the row. |
| `iso_aliases` | Former or alternate codes (e.g. `IN-TG` → `IN-TS`, `IN-CT` → `IN-CG`). |
| `iso_version`, `iso_verified_on`, `iso_status` | The pinned ISO version and when it was checked. Codes cite the ISO Online Browsing Platform as `source_url` but were cross-checked via a secondary mirror (en.wikipedia ISO_3166-2:IN); `iso_status` is `unverified` where a code could not be checked. |

### `state_amendments.parquet` (config `state_amendments`, 617 rows)

One row per State entry in the 353 STATE AMENDMENT blocks of Central section text.

| Column | Description |
| :--- | :--- |
| `central_act_id`, `section_id`, `section_slug` | The host section. |
| `section_number` | The amended section, where stated. |
| `state_name`, `state_jurisdiction` | As printed, and its code. A name maps only to the unit that existed for the whole year of its reference ("Madhya Pradesh Act 21 of 1995" → `IN-HIST-MP`). |
| `state_act_reference` | The `[Vide …]` reference. |
| `amendment_type` | `substitution` (264), `insertion` (247), `omission` (32), `proviso` (22); null for 52 entries that make several kinds of change at once. |
| `amended_text`, `raw_text` | 561 rows are fully parsed; 56 keep only their `raw_text`. |
| `valid_to` | The Central Act's `repeal_date`, so IPC, CrPC and Evidence Act state amendments end on 2024-07-01 and do not carry over to the 2023 codes. |
| `effective_date` | Only where a `(w.e.f. …)` date is printed with the reference. |
| `source_url` | The frozen v0.1.1 sections-table row the entry was parsed from (the corpus records no per-section portal URL). |

### `constitution_amendment_events.parquet` (config `constitution_events`, 573 rows)

Amendments to the Constitution, parsed from its footnotes: `amendment_number` and year, `host_section` (the article), `provisions_affected`, `operation` (`substitution` 193, `insertion` 194, `omission` 142, `renumbering` 16, `other` 28), `wef_date` and the footnote. 96 amendment Acts are cited; 357 events are linked to an article.

## Central supplement

Central works the verbatim corpus lacks, with **machine-extracted** text (not verbatim; see [sources.md](sources.md#text-extraction-and-ocr)). The three tables have the same columns as the State tables below, with `jurisdiction` always `IN-CENTRAL`.

### `indian_central_acts_supplement.parquet` (config `central_supplement`, 1,204 rows)

One row per Central work not in `indian_central_acts`: `work_id` (`in-central/act/2019/29`), legacy `act_id` (`A2019-29`; null for the Constitution), title, year, number, `ministry`/`department` (mirror works), dates, `document_count`, `section_count`, `text_status` and provenance. A work is here only when no corpus Act has its `act_id`, or an `act_number` of the same number and year, so no Act is in both.

`source` says where it came from:

| `source` | Works | What |
| :--- | ---: | :--- |
| `india_code_mirror` | 105 | Central works India Code lists that the corpus lacks: the Labour Codes, the Mediation Act, the Telecommunications Act, the Central Excise Act, 1944, and pre-1947 provincial Acts India Code files as Central. |
| `prs` | 337 | Gazette of India copies hosted by PRS Legislative Research, 2004–2026, mostly amending Acts. |
| `egazette` | 761 | Acts of Parliament of 1953–2026 from the Extraordinary Gazette of India, among them the Finance and Appropriation Acts. |
| `constitution` | 1 | The Constitution of India as on 1 May 2026 (through the 106th Amendment), `in-central/constitution/1950/1`, with each of its 473 articles a section row (`~sec_21a`). |

Gazette rows have no `mirror_url` or `dspace_item`. The source PDFs of `prs` and `constitution` rows are on the Hub as `pdfs/{source_sha256}.pdf`.

### `indian_central_act_supplement_documents.parquet` (config `central_supplement_documents`, 1,202 rows)

One row per PDF, with the columns of `indian_state_act_documents`. Every one has extracted text.

### `indian_central_act_supplement_sections.parquet` (config `central_supplement_sections`, 18,532 rows)

Text rows, with the columns of `indian_state_act_sections`. 90.5% of documents are segmented into sections.

### `central_act_index.parquet` (config `central_act_index`, 4,020 rows)

Every Act of Parliament number since 1950: `act_year`, `act_number`, `status` (`present`: 1,827; `missing`: 2,193) and, when present, its `work_id`, title and the table that holds it.

## State Acts

The Acts of the 35 States and UTs with legislation (Lakshadweep has no legislature and none), from the India Code mirror (9,170 works) and 16 State Gazettes (1,008 works). Text is **machine-extracted**.

### `indian_state_acts.parquet` (config `state_acts`, 10,178 rows)

One row per work.

| Column | Description |
| :--- | :--- |
| `work_id` | `in-{state}/{doc_type}/{year}/{number}`, e.g. `in-mh/act/2018/18`. |
| `jurisdiction` | A `jurisdictions` code. |
| `enacting_jurisdiction` | The unit whose legislature made the Act: the same code unless the Act predates it (undivided Andhra Pradesh `IN-HIST-AP`, the State of J&K before 2019-10-31 `IN-HIST-JK`): 2,140 works. Null when the enactment date is unknown (12). |
| `doc_type` | `act` (10,029), `ordinance` (18), `regulation` (62), `rule` (69), inferred from the title. |
| `source` | `india_code_mirror` or `state_gazette`. |
| `title`, `act_year`, `act_number`, dates | Mirror works take their fields from their lowest-numbered India Code (DSpace) item, so they are stable across rebuilds. |
| `document_count`, `section_count`, `text_status` | `text_status` is `no_document` for the 139 works with no PDF. |
| `source_url`, `pdf_url`, `mirror_url`, `source_sha256` | Provenance; see [sources.md](sources.md). |

### `indian_state_act_documents.parquet` (config `state_documents`, 11,007 rows)

One row per PDF of a work. The same item listed in several mirror batches collapses into one document; different PDFs of one work (consolidations, Bills, re-uploads) stay separate.

| Column | Values |
| :--- | :--- |
| `text_source` | `born_digital` (7,200), `ocr_layer` (3,361; the PDF's producer or creator names OCR software), `tesseract_ocr` (279; OCR'd by this project), `archive_org_ocr` (35; archive.org's OCR of a Gazette scan), `none` (132) |
| `text_status` | `extracted` (10,872); `no_text_layer` (29; under 200 non-space characters); `legacy_font` (1; pre-Unicode Devanagari); `extraction_failed`; `not_a_pdf` (105; the mirror holds India Code's error page in place of the PDF) |
| `language` | `en`, `hi`, `mixed`, or another script's code (`bn`, `kn`, `ml`, `pa`, …), from letter counts |
| `is_art_348_translation` | The text is an English translation published under Article 348(3), so the authoritative text is in another language (620) |
| `segmentation`, `section_count` | `segmented` with its section count, or `unsegmented` |
| `text_chars` | Length of the whitespace-normalised text the document's section rows tile (null unless `extracted`) |
| `extractor` | The extractor and version (`pdftotext …`, or tesseract with its languages) |

### `indian_state_act_sections` (config `state_sections`, 254,399 rows)

The text of every `extracted` document, exactly once. Partitioned by jurisdiction: `indian_state_act_sections/{code}.parquet`.

Where the segmenter's confidence gate passes (a chain of section heads from section 1, at least 2 sections, covering at least 60% of the text), a document's rows are an optional `preamble` and one `section` row per section, with `jurisdiction`, `section_number`, `heading` (the marginal note, where one sits on the head line), `full_text` and `ordinal`. Otherwise the document is one `document` row. Whitespace is normalised and nothing else is rewritten: the rows tile the normalised text, with at most one space dropped at each cut.

82.1% of documents with text are segmented; by State this runs from 43.7% (Sikkim) and 61.6% (Madhya Pradesh) to 98.2% (Puducherry).

### `state_act_amendments.parquet` (config `state_act_amendments`, 1,983 rows)

State Acts that amend (1,861), repeal (88) or validate (34) another Act: `amending_work_id`, `operation`, `amended_citation`, resolved to `amended_work_id` (State: 853) or `amended_act_id` (Central: 123) where possible; 1,007 are unresolved, mostly because the amended Act is not in the dataset.

## Amending clauses and section versions

How to read these is in [time-layer.md](time-layer.md#state-and-supplement-acts).

### `amendment_clauses.parquet` (config `amendment_clauses`, 11,985 rows)

One row per operative clause of an amending Act, State (6,029) or Central (5,956), from 2,488 amending works.

| Column | Description |
| :--- | :--- |
| `amending_work_id`, `target_work_id` | `target_work_id` is resolved for 7,154 clauses. |
| `target_unit`, `target_section` | `section` (11,148), `schedule` (450), `act` (359), `other` (28). |
| `operation` | `substitution`, `insertion`, `amendment` (a partial change), `omission`, `repeal`, `renumbering`, `validation`. |
| `whole_section`, `new_text` | Whether a whole section is substituted or inserted (1,347), with its printed text. |
| `clause_text` | The clause as printed. |
| `commencement_basis` | What the amending Act says about its commencement: `at_once`, a `date`, `notified` (left to a notification), `no_clause`, `unknown`. |
| `effective_date`, `effective_basis`, `commencement_notification_id` | The date the clause took effect (known for 5,888) and why: `commencement_clause` (the Act's own) or `assent`, or the `commencement_notifications` row that appointed it. |

### `work_section_versions.parquet` (config `work_section_versions`, 33,086 rows)

Dated versions of each section (24,561) of the 482 State and supplement Acts amended in the dataset: `work_id`, `section_key`, `version_number`, `valid_from`/`valid_to`, `earliest_from`, `status` (`in_force`, `omitted`, `repealed`), `text_status`, `full_text` where printed, `last_text_version`, `clauses_since_text`, `amendment_clause_ids` and `unplaced_amendments`.

## Subordinate legislation

### `subordinate_legislation.parquet` (config `subordinate`, 48,865 rows)

A catalogue, with metadata and no text, of the rules, notifications, circulars, regulations, orders, ordinances and statutes India Code lists under an Act. One row per distinct (parent, PDF, category, date, title).

| Column | Description |
| :--- | :--- |
| `id` | `{parent work_id}~{category}/{sha256[:16]}` |
| `category` | `Notifications` (27,137), `Rules` (9,384), `Circulars` (5,652), `Regulations` (3,107), `Orders` (2,649), `Ordinances` (608), `Statutes` (328) |
| `issued_date` | ISO, or null when only a year or an impossible date is printed (443) |
| `parent_jurisdiction`, `parent_work_id`, `parent_act_id`, `parent_title` | A State item's parent is its `indian_state_acts` work. A Central item's `parent_act_id` is the `indian_central_acts` row of the same year and number; otherwise `parent_work_id` names its supplement work. All 365 Central parents resolve (357 to `indian_central_acts`, 8 to the supplement). |
| `pdf_url`, `mirror_url`, `source_sha256` | Provenance. |

### `subordinate_legislation_texts` (config `subordinate_texts`, 23,171 rows)

The machine-extracted text of each PDF behind the catalogue, keyed by `source_sha256`. Partitioned by the first hex digit of the hash: `subordinate_legislation_texts/{0-f}.parquet`. Not segmented into sections.

| Column | Description |
| :--- | :--- |
| `source_sha256` | Joins to `subordinate_legislation`. |
| `item_count` | Catalogue items that list the PDF. |
| `parent_jurisdictions` | Sorted codes of those items' parents, so `list_contains(parent_jurisdictions, 'IN-UP')` selects Uttar Pradesh texts without a join. One code for all but 45 PDFs. |
| `text_source`, `text_status`, `language` | As for State Act documents. 23,050 PDFs have text: 15,419 born-digital, 7,174 with a scanner's OCR layer and 494 OCR'd by this project; 115 are scans without a readable text layer, 4 use pre-Unicode fonts and 2 are India Code error pages. 18,087 are in English, 705 in Hindi and 4,172 mixed. |
| `text_chars`, `text` | The whitespace-normalised text; null unless `extracted`. |

11,528 PDFs sit under Central Acts; Uttar Pradesh, Delhi, Madhya Pradesh and Rajasthan have the most among States.

## Gazette tables

### `regulator_instruments.parquet` (config `regulator_instruments`, 4,062 rows)

What ten regulators publish in the Gazette of India: SEBI (1,271), FSSAI (624), CERC (526), RBI (480), TRAI (478), IRDAI (247), IBBI (170), IFSCA (115), PFRDA (97), CCI (54).

Columns: `regulator`, `statute`, `gazette_date`, `gazette_id`, `title`, `instrument_type` (`notification` 2,050, `regulations` 1,727, `draft` 164, `order` 104, `scheme`, `rules`, `guidelines`), `subject`, `text_source`, `text_status` (`extracted` 3,851, `no_text_layer` 211), `language`, `text`, and provenance (`source_url`, `pdf_url`, `egazette_url`, `source_sha256`). Circulars and master directions, which are mostly not gazetted, are not included.

### `commencement_notifications.parquet` (config `commencements`, 754 rows)

One row per appointed date in a Gazette of India notification (738 notices) bringing a Central Act, or some of its provisions, into force: `commencement_date`, `act_citation`, `work_id` when resolved (252 rows, 119 Acts), `provisions`, `whole_act` (394), `sections`, `except_sections`, `territory` (72 territorial), the Gazette's date and ID, and the notice's text URL and SHA-256.

## Other files

- **`indian_central_acts_complete.jsonl.gz`**: the verbatim Central corpus as one hierarchical archive, one line per Act with its sections and footnotes nested.
- **`manifest.json`**: version, export timestamp, row counts, sizes and SHA-256 of every file, and a `coverage` report recomputed by the validator: footnote linkage (overall and per Act), events by operation, slices by `status` and `text_status`, the per-jurisdiction census of State works, documents, text status, segmentation and subordinate items, and counts for every Gazette table.
