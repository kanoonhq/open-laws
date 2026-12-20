# Sources and provenance

Every row names where its text came from. This page lists the sources, how each is reached, and how text is extracted.

## Sources

| Source | Reached through | Used for |
| :--- | :--- | :--- |
| India Code structured data | The frozen v0.1.1 release of this dataset (`data/` at commit `7222593`) | The verbatim Central corpus: `indian_central_acts`, sections, footnotes, and everything derived from them |
| India Code (`indiacode.nic.in`) | A public, checksummed mirror (below) | State Acts to mid-2024, the 105 mirror works of the Central supplement, and the subordinate legislation catalogue and its PDFs |
| Gazette of India copies hosted by [PRS Legislative Research](https://prsindia.org/acts/parliament) | `scripts/crawlers/prs.py`, at PRS's 10-second crawl delay | 337 Central supplement works (`source = prs`), 2004–2026 |
| The Constitution of India, Ministry of Law and Justice text as on 1 May 2026 | The Hugging Face dataset `GSMS-B/constitution-of-india-json`, which republishes the India Code PDF unchanged, at a pinned revision verified against its SHA-256 (`scripts/crawlers/constitution.py`). Only the PDF is used. | `in-central/constitution/1950/1` |
| Gazette of India and State Gazettes | [Public Resource](https://public.resource.org)'s mirror on archive.org (collection `gazetteofindia`) | State Acts after mid-2024 (`source = state_gazette`), Acts of Parliament from the Extraordinary Gazette (`source = egazette`), `regulator_instruments`, `commencement_notifications` |
| Curated inputs | [`curated/`](../curated/), one `source_url` per row | Jurisdictions and ISO codes, judicial events, the criminal law crosswalk, State Gazette series, regulators, gazette Act numbers the OCR garbles |

## Provenance columns

- `source_url`: the page that lists the item (India Code handle, PRS listing, archive.org item).
- `pdf_url`: the source's own file.
- `mirror_url`: the same bytes on the archive.org India Code mirror (null for Gazette rows).
- `source_sha256`: the SHA-256 of the PDF. It names the PDF in both backup repos (below).
- `extractor`: the extractor and its version.

## Why India Code is not crawled directly

India Code (behind Akamai), its successor `indiacode.gov.in` (whose robots.txt answers HTTP 500, which the crawl policy reads as "disallow everything") and legislative.gov.in answer this project's crawler with HTTP 403. The crawler always sends an honest User-Agent and never spoofs a browser, so it cannot crawl them. The India Code tables are instead built from a public, checksummed mirror:

- **Metadata**: the Hugging Face dataset [`RUDXLABS/india-central-state-acts`](https://huggingface.co/datasets/RUDXLABS/india-central-state-acts), pinned at revision `a2d267184d66fc260a712e4c4eea1aa40f0af5b2`: India Code's own per-Act metadata, crawled in mid-2024 (34,524 records).
- **PDFs**: the Internet Archive item [`india-central-state-acts`](https://archive.org/details/india-central-state-acts), whose PDFs are named `{sha256}.pdf` inside 256 zip shards. Every fetched byte is verified against its SHA-256 name.

Every mirror row still cites India Code as its primary source (`source_url`, `pdf_url`); the mirror is only how the bytes were retrieved (`mirror_url`, `source_sha256`). The mirror is a mid-2024 snapshot, so later Acts come from the Gazettes.

## Gazettes

| Crawler | Reads | Gives |
| :--- | :--- | :--- |
| `scripts/crawlers/state_gazettes.py` | The State Gazette series in [`curated/state_gazettes.csv`](../curated/state_gazettes.csv) | State Acts after the India Code mirror |
| `scripts/crawlers/egazette.py` | The Extraordinary Gazette of India (`in.gazette.central.e.*`, and `in.gazette.e.*` before 2017) | Acts of Parliament the corpus, the mirror and PRS lack |
| `scripts/crawlers/regulators.py` | Gazette of India items whose Ministry, Department or Office names a regulator in [`curated/regulators.csv`](../curated/regulators.csv) | `regulator_instruments` |
| `scripts/crawlers/commencements.py` | Gazette of India notifications appointing the date an Act comes into force | `commencement_notifications` |

A Gazette publishes an Act when its text carries the publication formula ("The following Act of the Legislature … received the assent of the Governor on … and is hereby published …") and the Act's own number, in its assent year or the next. Bills, Ordinances and Central Acts a State Gazette republishes are left out. A Gazette of several Acts gives one work per Act, cut at each Act's header.

For PRS and Extraordinary Gazette Acts, the number, assent date and short title are read from the gazette header; [`curated/gazette_act_numbers.csv`](../curated/gazette_act_numbers.csv) supplies numbers the overprinted Bill text garbles. An assent date whose year is not the Act's number year is a misreading and is left null. Ordinances and Constitution amendment Acts in PRS's list are not works (an Ordinance is temporary law, numbered apart from Acts; an amendment Act has no Act number and its text is in the Constitution). Where PRS lists an Act twice, the first PDF by SHA-256 stands for it.

## Text extraction and OCR

All text outside the verbatim Central corpus is **machine-extracted and not proofread**: expect OCR errors, margin notes interleaved with the text, and broken words. Check the PDF before relying on any wording.

1. **Text layer.** `pdftotext` (poppler) reads the PDF's text layer. `text_source` is `born_digital`, or `ocr_layer` when the PDF's producer or creator names OCR software (the uploader's OCR).
2. **archive.org OCR.** A Gazette scan that archive.org has OCR'd uses that text (`archive_org_ocr`).
3. **Our OCR.** A PDF whose text layer has under 200 non-space characters is OCR'd with tesseract at 300 dpi (`tesseract_ocr`), in English first; a scan English cannot read gets tesseract's script detection and is OCR'd again in that script with English (Hindi and nine more Indian scripts). The text is used only when tesseract's mean word confidence is at least 70; otherwise the PDF stays `no_text_layer`. `extractor` names the engine and languages.
4. **Not converted.** Poor OCR layers are not re-OCR'd, and pre-Unicode Devanagari fonts (`legacy_font`) are not converted.

`language` is assigned from letter counts. Text is whitespace-normalised and otherwise not rewritten.

## Source PDF backups

The build reads text records only, so PDFs are needed only to re-extract text.

- [`kanoonhq/open-laws`](https://huggingface.co/datasets/kanoonhq/open-laws) holds the `prs` and `constitution` PDFs as `pdfs/{sha256}.pdf` (`scripts/push_gazette_pdfs.py`).
- [`kanoonhq/open-laws-pdfs`](https://huggingface.co/datasets/kanoonhq/open-laws-pdfs) backs up the India Code mirror's PDFs and their text records as `pdfs/{sha256[:2]}/{sha256}.pdf` and `texts/{sha256[:2]}/{sha256}.json` (`scripts/push_mirror_pdfs.py`), and, in the same `pdfs/` layout, the 6,275 e-Gazette, State Gazette and regulator PDFs the crawlers fetched from archive.org (`--gazettes`; their text is in the dataset rows). Commencement notices and scans read through archive.org's OCR text have no PDF there.

A row's `source_sha256` names its PDF in either place.
