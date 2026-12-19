# Curated sources

Hand-maintained build inputs for the v0.3.0 time layer (spec #10): small CSV or
JSON files such as jurisdictions, ISO 3166-2:IN aliases and judicial events.

- Every row carries a `source_url` for the authority it was taken from.
- A value that cannot be verified is marked `unverified`, never guessed.
- When a value was checked against a secondary source (a mirror of the
  authority) rather than the authority itself, `source_url` still names the
  authority and the file header says what was actually consulted, and when.
- Changes are reviewed like code.

Derived-table stage modules (`scripts/enrich/`) read these files through
`enrich.CURATED_DIR`.

## Files

- `README.md`: this file.
- `jurisdictions.csv` and `iso_aliases.csv` (ticket #13): built into
  `jurisdictions.parquet` by `scripts/enrich/jurisdictions.py`. Their headers pin
  the ISO 3166-2:IN version and the verification date; each row cites the corpus
  provisions (`legal_basis`) that establish its dates and succession links.
- `judicial_events.json` (ticket #14): the court rulings that change whether a
  provision is enforceable (the four PROCUREMENT_PLAN seed rulings), built into
  `judicial_events.parquet` by `scripts/enrich/judicial_events.py`. Each ruling
  cites its Act as `Act N of YYYY` (resolved against the acts table), the
  section slug, court, case name, citations where certain, decision date,
  effect and `source_url`.
- `state_locations.csv` (ticket #22): every `metadata.Location` of a State
  record in the India Code mirror (spacing variants such as `WestBengal`
  included), mapped to a `jurisdictions.csv` code, with an optional
  `historical_code` for the unit that legislated before that code began (e.g.
  `Daman and Diu` → `IN-DH`, historical `IN-HIST-DD`). Read by
  `scripts/enrich/state_acts.py`; a Location missing from it fails the build.
  Every row's `source_url` is India Code's root, `https://www.indiacode.nic.in/`,
  not the State's own browse page: the per-State browse pages could not be
  verified from this environment (the portal blocks the crawler), so no deeper
  URL is claimed. The Locations were enumerated from the mirror's metadata.
- `gazette_act_numbers.csv` (v0.7.0): the Act number of each PRS-hosted Gazette
  of India PDF whose header the build cannot parse (the overprinted "AS PASSED
  BY THE HOUSES OF PARLIAMENT" Bill text garbles "No. 12 of 2025"), keyed by
  the PDF's SHA-256. Each number was read from the extracted header (quoted in
  `note`) and checked against the Acts numbered before and after it that year.
  An empty `act_number` excludes the PDF (e.g. a Hindi translation listed as
  an Act). Read by `scripts/enrich/central_supplement.py`; a gazette Act with
  neither a parsable nor a curated number fails the build.

- `state_act_years.csv` (v0.9.0): State Acts whose India Code `Act Year` is
  truncated ("18" for 2018, "1798" for 1978), keyed by the work_id the printed
  year gives, with the Act's year read from its short title and checked against
  its enactment date. Read by `scripts/enrich/state_acts.py`, which groups the
  work under the corrected year. Titles whose year differs from `act_year` by a
  year or so are not errors: the title often keeps the Bill's year while the
  Act is numbered in the year of assent.

- `state_gazettes.csv` (v0.9.0): each State Gazette series of Public
  Resource's archive.org mirror (`in.gazette.{series}.*`, collection
  `gazetteofindia`) mapped to the jurisdiction whose Acts it publishes. Read
  by `scripts/crawlers/state_gazettes.py`, which tags each fetched gazette with
  that code. Union territories without a legislature are not listed. `dated`
  is `no` for a series whose items carry no date, only a Year in their
  description: the crawler searches it whole and filters by that Year.
- `regulators.csv` (v0.9.0): the regulators whose gazetted instruments
  `regulator_instruments` carries, with the phrase their Gazette of India items'
  Ministry/Department/Office fields carry, the Act constituting each and its
  website. Read by `scripts/crawlers/regulators.py` and
  `scripts/enrich/regulator_instruments.py`.

## ISO 3166-2:IN verification

The authority for ISO 3166-2:IN codes is the ISO Online Browsing Platform
(<https://www.iso.org/obp/ui/#iso:code:3166:IN>), so every ISO-coded row of
`jurisdictions.csv` and every row of `iso_aliases.csv` cites it as `source_url`.
The codes and change history were **cross-checked via en.wikipedia
ISO_3166-2:IN on 2026-10-25** (a secondary mirror of the OBP list and its
change history; header key `iso_cross_checked_via`). The OBP itself was not
consulted directly, so `iso_status = verified` means "cross-checked via that
mirror", not direct ISO verification. Re-check against the OBP before relying
on a code for anything beyond name/code mapping.

## Jurisdiction start dates (`valid_from`)

`valid_from` is set only from a provision of an Act in this corpus
(`legal_basis`). It is left empty for units that existed before 1956-11-01
when no start date can be cited from the corpus:

- `IN-HIST-AP` starts 1953-10-01: the Andhra State Act, 1953 (A1953-30 s. 2(a)
  appointed day, s. 3 forming the State of Andhra).
- `IN-HIST-BIHAR`, `IN-HIST-UP`: continuous with the pre-Constitution
  Provinces, whose laws continued under Article 372. 1950-01-26 (the
  Constitution's commencement) is when they became States, not when the units
  began; the Constitution is not in the corpus, and a 1950 start would wrongly
  unmap earlier State Act references.
- `IN-HIST-JK`: continuous with the pre-1950 State of Jammu and Kashmir; no
  start date in a corpus Act.
- `IN-TN`: the State of Madras existed before 1950. The Madras State
  (Alteration of Name) Act, 1968 (Act 53 of 1968) renamed it, which does not
  start a new unit, and that Act is not in the corpus (the rename date is in
  `notes`).
- `IN-HP`: the row covers Himachal Pradesh as a Chief Commissioner's Province /
  Union territory as well as a State (state amendment references from 1953 map
  to it). Statehood under the State of Himachal Pradesh Act, 1970 (A1970-53)
  is on an appointed day fixed by notification (s. 2(b)), so the date
  (1971-01-25) is not citable from the corpus text, and it would not be this
  row's start in any case.
- Other current States without a `valid_from` (e.g. Assam, West Bengal,
  Rajasthan, Odisha) likewise pre-date 1956-11-01.

## Golden set format

The golden set (PROCUREMENT_PLAN §7, gate 5) is a JSON array of hand-verified
(provision, date) → text pairs, each an object matching
[`schemas/golden_pair.schema.json`](../schemas/golden_pair.schema.json):
`id` (`{act_id}:{slug}:{as_of}`), `act_id`, `slug`, `language` (`en`),
`as_of`, `expected_text`, `source_url` (the authoritative text checked
against), `verified_by` (a GitHub handle, never an email address),
`verified_on` and `notes`. When pairs are verified they go in
`curated/golden_set.json`; none ship in v0.3.0 (spec #10 adds only the format).
`tests/fixtures/golden_set/example.json` is a format example, not golden data.
