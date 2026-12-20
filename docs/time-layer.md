# The time layer: reading the law as it stood on a date

The dataset has two point-in-time layers:

- **Central Acts** (`indian_act_section_versions`, `amendment_events`, `judicial_events`): slices of every section of the 861 verbatim Central Acts.
- **State and supplement Acts** (`amendment_clauses`, `work_section_versions`): dated versions of the sections of the 482 State and Central supplement Acts that an amending Act in the dataset amends.

Both follow one rule: **nothing is guessed.** Where the wording or a date cannot be shown from the sources, the row says so. A query that returns no text, or a `status` of `unknown`, means "not known from this dataset", not "not in force".

Column lists are in [tables.md](tables.md).

## Central Acts

### What is known

The only verbatim text the Central corpus has is a snapshot of today's consolidated wording. Earlier wording is recovered only where a footnote quotes it and the edit reverses unambiguously: 31 slices. For most sections, the history before the current text is `status = unknown` (27,243 slices) with `text_status = unavailable` (27,951 slices in all). Many sections can be asserted verbatim only from the build's `as_of` date (2026-01-01), because their Act has an undated amendment.

### `text_status` and `confidence`

| `text_status` | `confidence` | Meaning | Slices |
| :--- | :--- | :--- | ---: |
| `verbatim_source` | 1.0 | The consolidated text, verbatim. Asserted only from a date at which it can be shown to stand. | 36,190 |
| `reconstructed` | 0.8 | Reverse-reconstructed from one footnote that quotes the replaced wording (`Subs. … for "…"`, an `Ins.` span removed, or a `***` omission restored). One level back only. | 31 |
| `unavailable` | 0.0 | The wording for this interval is not known. `full_text` and `heading` are null. | 27,951 |

### `status`

| `status` | Meaning | Slices |
| :--- | :--- | ---: |
| `in_force` | The provision is in force over the interval. | 35,630 |
| `unknown` | The interval comes before the first date from which the section's wording can be asserted: an amendment of the Act, linked or not, or undated, may have changed it. Always paired with `unavailable`. | 27,243 |
| `repealed` | The Act was repealed (e.g. IPC, CrPC and Evidence Act from 2024-07-01). The slice keeps the last verbatim text. | 1,295 |
| `struck_down`, `stayed` | A ruling in `judicial_events` affects the provision. | 3, 1 |

The schema also reserves `not_commenced`, `omitted`, `expired` and `ordinance_lapsed`; no Central slice uses them yet.

**Consumers must surface both columns:** label `reconstructed` text as such, return no text for `unavailable`, and never treat `unknown` as evidence that the provision was in force.

### Judicial events

`struck_down` and `stayed` rulings split a section's slices at `decision_date`, and persist on every later slice: a strike-down is final, and a stay lasts until a `stay_lifted` ruling. `read_down` (IPC s. 377) and `upheld` are recorded but never change `status`, so the enacted wording stays in force.

### Query: a Central section on a date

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

This returns one row: `status = unknown`, `text_status = unavailable` over [1860-10-06, 2024-07-01), because the IPC's footnotes carry undated amendments. With the same query, IT Act s. 66A (`A2000-21`, slug `66a`) on 2016-01-01 is `struck_down`, and IPC s. 124A (slug `124a`) on 2023-01-01 is `stayed`.

### State amendments to Central Acts

`state_amendments` parses the STATE AMENDMENT blocks printed in Central section text. Its `valid_to` is the Central Act's `repeal_date`, so the IPC, CrPC and Evidence Act state amendments end on 2024-07-01 and do not carry over to the 2023 codes. `effective_date` is set only where a `(w.e.f. …)` date is printed with the reference.

### The Constitution

`constitution_amendment_events` lists the amendments recorded in the Constitution's footnotes with their `wef_date`. The Constitution's text (in the Central supplement) is the text as on 1 May 2026; earlier wording is not reconstructed.

## State and supplement Acts

### Amending clauses

`amendment_clauses` parses every operative clause of every amending Act in the dataset, State or Central: which Act and section it amends, the operation, the new section where a whole section is substituted or inserted, and the date the clause took effect. That date comes from the amending Act's own commencement clause, its date of assent, or a `commencement_notifications` row.

### Section versions

`work_section_versions` applies those clauses to the 482 Acts they amend. Every section of such a work has at least one version.

| `text_status` | Meaning | Versions |
| :--- | :--- | ---: |
| `as_enacted` | The wording as first enacted. | 17,251 |
| `substituted`, `inserted` | The wording a clause substituted or inserted, printed in full in the amending Act. | 92, 146 |
| `amended_not_reconstructed` | A clause amended part of the section ("for the words … substitute …"). There is no `full_text`: read version `last_text_version` together with the clauses in `clauses_since_text`. | 2,645 |
| `consolidated` | The text of a later India Code reprint, amended to a date not known (`valid_from` null). | 6,320 |
| `not_available` | An interval of a consolidated work before its reprint, whose wording is not known. | 6,320 |
| `omitted`, `repealed` | The section was omitted, or the Act repealed. | 25, 287 |

`text_basis` says what a work's base text is: `as_enacted` (383 works: no section carries an amendment footnote, so the text is the Act as first printed) or `consolidated` (99 works: a later India Code reprint, amended to an unknown date).

### Dates

Dates are never guessed. `valid_from` is the date the amending Act took effect. When that is not known (commencement left to a notification the dataset lacks), `valid_from` is null and `earliest_from` gives the amending Act's enactment date, before which the change cannot have taken effect. `unplaced_amendments` lists clauses of the work that name no section (a Schedule, the long title) and may affect the wording.

Only whole-section substitutions, insertions and omissions are applied. A partial amendment is listed in `clauses_since_text`, not applied.

### Query: a State section over time

```sql
-- Section 18 of the Assam Agricultural Income Tax Act, 1939
SELECT version_number, valid_from, valid_to, status, text_status, left(full_text, 80) AS text
FROM 'hf://datasets/kanoonhq/open-laws/work_section_versions.parquet'
WHERE work_id = 'in-as/act/1939/9' AND section_key = '18'
ORDER BY version_number;
-- version 1 (as_enacted) runs 1939-08-23 to 1954-09-08; version 2 (substituted) from 1954-09-08
```
