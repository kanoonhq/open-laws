# Validation

`python scripts/validate.py` checks a built `data/` against its `manifest.json` and exits non-zero on any failure. `pytest` runs the build pipeline on the fixtures in `tests/fixtures/`, including the checks that need the text records `data/` does not ship.

## Files and manifest

- Every file in the manifest exists, with the listed row count, size and SHA-256.
- The manifest's `coverage` equals the coverage recomputed from the tables, for every table.
- The manifest's version promises its tables and columns: a release never ships without a table its version requires.

## Schemas and IDs

- Every row matches its JSON schema in [`schemas/`](../schemas/); dates are ISO `YYYY-MM-DD`.
- `work_id`, document, section, subordinate and every other ID are unique; section slugs are unique per `(act_id, structural_unit, language)`.
- Regulator instrument and commencement IDs are well formed, with a well-formed e-Gazette ID when set.

## Cross-references

- Each footnote's `section_slug` resolves to a section of the same Act; `repealed_by` resolves to a known Act.
- Every Act, section and jurisdiction code the time layer names resolves, including the ISO aliases.
- Every `jurisdiction`, `enacting_jurisdiction` and `parent_jurisdiction` is a jurisdiction code. State rows are never `IN-CENTRAL`; supplement rows always are.
- Every document's work and every section row's document exist.
- No supplement work is an Act the verbatim corpus holds, by `act_id` or by the year of an Act's `act_number`.
- Every subordinate item's parent resolves: `parent_work_id` to a State work of the same jurisdiction (or, for a Central item, to a supplement work, and only when `parent_act_id` is null), and `parent_act_id` to an `indian_central_acts` row.
- Every subordinate text is the PDF of a subordinate item, and its `item_count` and `parent_jurisdictions` agree with those items.

## Central time layer

Per `(act_id, slug, language)`:

- slices satisfy `valid_from ≤ valid_to`, are numbered 1..n, and leave no overlap or gap;
- `text_status = unavailable` exactly when `full_text` is null;
- every slice after the first is opened by a known event, and every event has a source;
- no slice is `in_force` from a strike-down on, or during a stay.

## Extracted text

For State and Central supplement documents:

- every `extracted` document has section rows (ordinals 1..n: one `document` row, or a preamble and sections), and a document with any other `text_status` has none;
- the rows agree with the document's `segmentation` and `section_count`;
- the rows conserve the text: their `full_text` lengths sum to the document's `text_chars`, less at most one dropped space per cut, and never exceed it;
- `mirror_url` is the archive.org URL of the PDF named by `source_sha256` (null exactly when it is);
- a `state_gazette` work or document has an archive.org page as `source_url` and no `mirror_url` or `dspace_item`.

For subordinate texts, `text` is set, with `text_chars` its length, exactly when `text_status` is `extracted`.

That the section rows tile the extracted text exactly is checked by the build tests against the text records.
