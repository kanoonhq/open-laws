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

An open, machine-readable corpus of Indian legislation: Central Acts and the Constitution, the Acts of every State and Union territory, the rules, notifications and orders made under them, regulators' gazetted instruments, and a time layer for reading a provision as it stood on a date. Every row carries its source and a checksum of the document it was read from.

Maintained by [KanoonHQ](https://kanoonhq.in). Code, build and issue tracker: [github.com/kanoonhq/open-laws](https://github.com/kanoonhq/open-laws). Version **v0.9.0**; what changed in each release is in [`CHANGELOG.md`](CHANGELOG.md).

> **Not legal advice.** This is a machine-readable compilation of statutory text. Most of it is machine-extracted from PDFs and has not been proofread. Verify provisions against the Official Gazette before relying on them, and always read `text_status` (and, on a point-in-time result, `status`).

## At a glance

| Layer | Contents |
| :--- | :--- |
| **Central Acts, verbatim** | 861 Acts (1838–2023) with 36,895 sections of clean consolidated text, 28,656 amendment footnotes and a 107-provision IPC/CrPC/Evidence Act → BNS/BNSS/BSA crosswalk |
| **Central Acts, extracted** | 1,204 more Central works: the Labour Codes and other Acts India Code lists, Gazette copies of Acts of Parliament from 1953 to 2026 (among them Finance and Appropriation Acts), and the Constitution as on 1 May 2026 (473 articles); 18,532 text rows |
| **Act of Parliament index** | Every Act number since 1950 (4,020): 1,827 present in the dataset, 2,193 still missing |
| **State and UT Acts** | 10,178 works of 35 States and UTs (India Code to mid-2024, plus 1,008 later Acts from 16 State Gazettes), 11,007 PDFs, 254,399 text rows |
| **Subordinate legislation** | A catalogue of 48,865 rules, notifications, circulars, orders and regulations under State and Central Acts, and the text of their 23,171 PDFs (about 410 million characters) |
| **Regulators** | 4,062 gazetted instruments of SEBI, RBI, IRDAI, PFRDA, IFSCA, IBBI, CCI, TRAI, CERC and FSSAI |
| **Time layer** | 64,172 dated slices of every verbatim Central section; 28,659 amendment events; 754 commencement dates; 11,985 parsed amending clauses and 33,086 dated section versions of 482 amended State and supplement Acts; 573 Constitution amendment events; 4 court rulings |
| **Reference** | 47 jurisdictions (current and historical, with ISO 3166-2:IN codes), 617 State amendments to Central Acts, 1,983 State amending Acts |

Coverage: Central Acts through 2026 as far as India Code, PRS and the Extraordinary Gazette of India on archive.org hold them; State Acts as India Code held them in mid-2024, plus what 16 State Gazettes publish after that.

## How far to trust the text

| Tier | Tables | Read |
| :--- | :--- | :--- |
| **Verbatim** | `sections`, `footnotes`; `versions` rows with `text_status = verbatim_source` | India Code's consolidated text, cleanly structured. |
| **Reconstructed** | `versions` rows with `text_status = reconstructed`; `work_section_versions` rows with `substituted`/`inserted` | Earlier wording recovered from an amendment that quotes it. Labelled; one step back only. |
| **Machine-extracted** | `state_sections`, `central_supplement_sections`, `subordinate_texts`, `regulator_instruments` | `pdftotext` or OCR of a PDF. **Not verbatim**: expect OCR errors, interleaved margin notes and broken words. Check `text_source`, `text_status` and the PDF (`pdf_url`). |
| **Not known** | `text_status = unavailable` / `not_available`, `status = unknown` | The dataset does not know the wording or whether the provision was in force. Not evidence that it was. |

## Configs

| Config | File | Rows | What |
| :--- | :--- | ---: | :--- |
| `sections` (default) | `indian_central_act_sections.parquet` | 36,895 | Verbatim Central sections with chapter hierarchy and canonical slugs |
| `acts` | `indian_central_acts.parquet` | 861 | Central Acts: IDs, title, number, assent date, category, repeal status, savings clause |
| `footnotes` | `central_act_footnotes.parquet` | 28,656 | Amendment footnotes: amending Act, `w.e.f.` date, linked section (47.84% linked) |
| `mappings` | `criminal_law_mappings.parquet` | 107 | IPC→BNS, CrPC→BNSS, IEA→BSA crosswalk of key provisions |
| `versions` | `indian_act_section_versions.parquet` | 64,172 | Point-in-time slices of every Central section |
| `events` | `amendment_events.parquet` | 28,659 | One row per amending operation on a Central Act |
| `judicial_events` | `judicial_events.parquet` | 4 | Rulings that strike down, stay or read down a provision |
| `jurisdictions` | `jurisdictions.parquet` | 47 | The Union, States, UTs and historical units, with succession and ISO codes |
| `state_amendments` | `state_amendments.parquet` | 617 | State amendments printed in Central section text |
| `constitution_events` | `constitution_amendment_events.parquet` | 573 | Amendments to the Constitution, by article |
| `central_supplement` | `indian_central_acts_supplement.parquet` | 1,204 | Central works outside the verbatim corpus, by `source` |
| `central_supplement_documents` | `indian_central_act_supplement_documents.parquet` | 1,202 | One row per PDF of a supplement work |
| `central_supplement_sections` | `indian_central_act_supplement_sections.parquet` | 18,532 | Machine-extracted supplement text |
| `central_act_index` | `central_act_index.parquet` | 4,020 | Every Act of Parliament number since 1950, present or missing |
| `state_acts` | `indian_state_acts.parquet` | 10,178 | State and UT works |
| `state_documents` | `indian_state_act_documents.parquet` | 11,007 | One row per PDF: text source and status, language, segmentation |
| `state_sections` | `indian_state_act_sections/*.parquet` | 254,399 | Machine-extracted State text, by section where segmentation passed (one file per jurisdiction) |
| `state_act_amendments` | `state_act_amendments.parquet` | 1,983 | State Acts that amend, repeal or validate another Act |
| `amendment_clauses` | `amendment_clauses.parquet` | 11,985 | Operative clauses of amending Acts, with target section and effective date |
| `work_section_versions` | `work_section_versions.parquet` | 33,086 | Dated section versions of amended State and supplement Acts |
| `subordinate` | `subordinate_legislation.parquet` | 48,865 | Catalogue of rules, notifications, orders and more, by parent Act |
| `subordinate_texts` | `subordinate_legislation_texts/*.parquet` | 23,171 | Machine-extracted text of each subordinate PDF |
| `regulator_instruments` | `regulator_instruments.parquet` | 4,062 | Regulators' gazetted regulations, notifications and orders, with text |
| `commencements` | `commencement_notifications.parquet` | 754 | Appointed dates from Gazette commencement notifications |

Also in the repository: `indian_central_acts_complete.jsonl.gz` (the verbatim Central corpus, one nested JSON line per Act) and `manifest.json` (row counts, SHA-256 of every file, and a coverage report).

**Column reference:** [docs/tables.md](https://github.com/kanoonhq/open-laws/blob/main/docs/tables.md). **Point-in-time semantics:** [docs/time-layer.md](https://github.com/kanoonhq/open-laws/blob/main/docs/time-layer.md).

### Identifiers

`work_id` identifies every work across the dataset: `in-{jurisdiction}/{doc_type}/{year}/{number}`, e.g. `in-central/act/1860/45` (IPC), `in-mh/act/2018/18`, `in-central/constitution/1950/1`. Central tables also keep the legacy `act_id` (`A1860-45`). Jurisdictions are `IN-CENTRAL`, ISO 3166-2:IN codes (`IN-MH`) and `IN-HIST-…` for historical units.

## Quickstart

### Python (`datasets`)

```python
from datasets import load_dataset

sections = load_dataset("kanoonhq/open-laws", "sections", split="train")

# Punishment for murder in the Bharatiya Nyaya Sanhita (BNS section 103)
bns_murder = sections.filter(
    lambda x: x["act_id"] == "A2023-45" and x["heading"] == "Punishment for murder."
)
print(bns_murder[0]["section_number"], bns_murder[0]["heading"])
```

### DuckDB (SQL over the Hub, no download)

```sql
-- IPC s. 302
SELECT section_number, heading, full_text
FROM 'hf://datasets/kanoonhq/open-laws/indian_central_act_sections.parquet'
WHERE act_id = 'A1860-45' AND section_number = 'Section 302.';

-- Maharashtra Acts of 2018, with how much of each is section-segmented
SELECT w.work_id, w.title, d.text_status, d.text_source, d.segmentation, d.section_count
FROM 'hf://datasets/kanoonhq/open-laws/indian_state_acts.parquet' w
JOIN 'hf://datasets/kanoonhq/open-laws/indian_state_act_documents.parquet' d USING (work_id)
WHERE w.jurisdiction = 'IN-MH' AND w.act_year = 2018
ORDER BY w.work_id;

-- Uttar Pradesh rules and notifications that mention stamp duty
SELECT i.category, i.issued_date, i.title, i.parent_title
FROM 'hf://datasets/kanoonhq/open-laws/subordinate_legislation_texts/*.parquet' t
JOIN 'hf://datasets/kanoonhq/open-laws/subordinate_legislation.parquet' i USING (source_sha256)
WHERE list_contains(t.parent_jurisdictions, 'IN-UP') AND i.parent_jurisdiction = 'IN-UP'
  AND t.text ILIKE '%stamp duty%'
ORDER BY i.issued_date NULLS LAST;
```

Partitioned tables are read through a glob: `indian_state_act_sections/*.parquet`, `subordinate_legislation_texts/*.parquet`.

### A provision on a date

```sql
-- IPC s. 124A on 1 January 2023
SELECT status, text_status, valid_from, valid_to, full_text
FROM 'hf://datasets/kanoonhq/open-laws/indian_act_section_versions.parquet'
WHERE act_id = 'A1860-45' AND slug = '124a'
  AND CAST(valid_from AS DATE) <= DATE '2023-01-01'
  AND (valid_to IS NULL OR CAST(valid_to AS DATE) > DATE '2023-01-01')
  AND recorded_to IS NULL;
-- status = stayed (from 2022-05-11)
```

Dates are ISO `YYYY-MM-DD` strings; cast them to compare. For State and supplement Acts, query `work_section_versions` the same way by `work_id` and `section_key`.

### pandas

```python
import pandas as pd

df = pd.read_parquet("hf://datasets/kanoonhq/open-laws/indian_central_act_sections.parquet")
print(f"{len(df)} sections across {df['act_id'].nunique()} Acts")
```

## Known limitations

**Central Acts**
- `indian_central_acts` is a snapshot of 861 Acts to 2023. Later Acts and Acts it lacks are in the Central supplement, with machine-extracted text and no footnotes or amendment events. 2,193 Act of Parliament numbers since 1950 are in neither; `central_act_index` lists them.
- The verbatim text is today's consolidated wording. Earlier wording is reconstructed for only 31 slices; most earlier intervals are `unknown`/`unavailable`, and many sections can be asserted verbatim only from 2026-01-01 (the build's `as_of`), because their Act has an undated amendment.
- 52% of footnotes cannot be linked to a section with confidence and stay at Act level, anchored to an India Code page number.
- `commencement_date` is null for every Act in `indian_central_acts`; `commencement_notifications` has 754 appointed dates, 252 of them resolved to an Act in the dataset. `amendment_events` has no publication or commencement dates, so `is_retrospective` is always null.
- `category` is inferred from title keywords; 697 of 861 Acts fall back to `general`.
- The BNS, BNSS and BSA (2023) are parsed from Gazette PDFs without their Schedules. The criminal law crosswalk covers key provisions only, not the full official correspondence table.
- `judicial_events` holds four seed rulings.

**State Acts**
- Coverage is India Code as mirrored in mid-2024, plus the Acts 16 State Gazettes on archive.org publish after it. Other States' Gazettes are missing from the mirror or not read (West Bengal's are bound 1939–1999 volumes; Goa has 4 items of 1962); 95 State Gazette items have no text (94 Odisha), and 48 print an Act without a number the parser reads.
- Segmentation into sections passes its confidence gate for 82.1% of documents with text, from 43.7% (Sikkim) and 61.6% (Madhya Pradesh) to 98.2% (Puducherry). Other documents are one `document` row.
- `work_section_versions` applies only whole-section substitutions, insertions and omissions; a partial amendment is listed in `clauses_since_text`, not applied. `valid_from` is null where the date an amendment took effect is not known. State commencement notifications are not collected.

**Text and sources**
- Scans take archive.org's OCR where it exists, else are OCR'd here in English, Hindi and nine more Indian scripts when tesseract is confident enough; poor OCR layers are not re-OCR'd, and pre-Unicode (`legacy_font`) text is not converted. Documents without text have no section rows.
- `regulator_instruments` holds what regulators publish in the Gazette of India, not their circulars and master directions, which are mostly not gazetted.
- Subordinate legislation text is not segmented into sections.
- archive.org fails to serve 10 files (HTTP 500 on every attempt): 8 Central Acts, among them the Wakf (Amendment) Act, 2013 and the Appropriation Act, 2016, 1 regulator instrument and 1 commencement notice. About 9 commencement dates may still carry a year misread by OCR.

## Sources

| Source | Used for |
| :--- | :--- |
| India Code, via the frozen v0.1.1 release | The verbatim Central corpus |
| India Code, via a checksummed mirror: [`RUDXLABS/india-central-state-acts`](https://huggingface.co/datasets/RUDXLABS/india-central-state-acts) (metadata, rev `a2d2671`) and the archive.org item [`india-central-state-acts`](https://archive.org/details/india-central-state-acts) (PDFs) | State Acts to mid-2024, 105 Central works, the subordinate catalogue and its PDFs |
| Gazette of India copies hosted by [PRS Legislative Research](https://prsindia.org/acts/parliament) | 337 Central Acts, 2004–2026 |
| The Ministry of Law and Justice's text of the Constitution (as on 1 May 2026) | The Constitution |
| [Public Resource](https://public.resource.org)'s mirror of the Gazette of India and the State Gazettes on archive.org (`gazetteofindia`) | State Acts after mid-2024, Acts of Parliament from the Extraordinary Gazette, regulators' instruments, commencement notifications |

India Code and legislative.gov.in refuse this project's crawler (HTTP 403), and it never spoofs a browser, so India Code is read through the mirror; rows still cite India Code as their primary source. Every row carries `source_url`, `pdf_url` and the PDF's `source_sha256`. The PDFs are backed up in [`kanoonhq/open-laws-pdfs`](https://huggingface.co/datasets/kanoonhq/open-laws-pdfs) (India Code mirror, e-Gazette, State Gazette and regulator PDFs) and under `pdfs/` here (PRS and Constitution). Details: [docs/sources.md](https://github.com/kanoonhq/open-laws/blob/main/docs/sources.md).

## Legal and copyright status

> **Pending counsel review.** Counsel has not yet reviewed this note, and it may change. It is not legal advice.

Section 52(1)(q) of the Copyright Act, 1957 is not a blanket exemption. Its four sub-clauses cover different material:
- **s. 52(1)(q)(i)** covers matter published in the Official Gazette, **except an Act of a Legislature**.
- **s. 52(1)(q)(ii)** covers an Act of a Legislature **on the condition that it is reproduced together with commentary or other original matter**.
- **s. 52(1)(q)(iii)** covers reports of government-appointed committees and commissions laid on the Table of the Legislature, unless their reproduction is prohibited.
- **s. 52(1)(q)(iv)** covers judgments and orders of courts and tribunals, unless their reproduction is prohibited.

Government works otherwise carry government copyright (s. 17(d), s. 28). The statutory text here relies on s. 52(1)(q)(ii) and is published together with original matter: structure, metadata, IDs, parsed footnotes and their section links, dates and mappings. Other Gazette matter (regulations, notifications) relies on s. 52(1)(q)(i). The archive.org India Code item carries the Public Domain Mark; the RUDXLABS metadata is factual and declares the same s. 52(1)(q) basis.

**CC0 1.0 Universal applies to the project's own contributions only** (structure, metadata, annotations, IDs, classification, segmentation and reconstructions). It does not license the underlying statutory text. The packaging code and schemas are under the MIT License; see [`LICENSE`](https://github.com/kanoonhq/open-laws/blob/main/LICENSE).

## Roadmap

- **Data:** State commencement notifications; applying partial amendments to reconstruct wording; the Central Act numbers still missing; regulators' circulars and master directions.
- **Hosted API and MCP server (planned):** search, the law as it stood on any date, and change tracking, with every answer citing its source. For applications and AI agents. The dataset stays open under CC0. Interested? Write to [support@kanoonhq.in](mailto:support@kanoonhq.in).
- **Labour and employment compliance:** a structured layer over labour law, Central and State: obligations, deadlines, filings, penalties, and to whom each applies.

The full plan is in [`PROCUREMENT_PLAN.md`](https://github.com/kanoonhq/open-laws/blob/main/PROCUREMENT_PLAN.md).

## Citation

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

Author and maintainer: [Sourabh Awasekar](https://awasekar.com). Published by [KanoonHQ](https://kanoonhq.in). [`CITATION.cff`](https://github.com/kanoonhq/open-laws/blob/main/CITATION.cff) has the same citation in Citation File Format.
