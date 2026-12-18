"""Tests for scripts/extract_mirror_texts.py: tiny PDFs generated here are put in
a fixture mirror cache (meta/*.jsonl + http/bodies/{sha256}) and extracted with
the real poppler tools."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import extract_mirror_texts  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (shutil.which("pdftotext") and shutil.which("pdfinfo")),
    reason="poppler (pdftotext, pdfinfo) is not installed")


def make_pdf(pages: list[str], producer: str = "Test Producer", creator: str = "Test Creator") -> bytes:
    """A minimal valid PDF: one Helvetica text line per page, with an Info dict."""
    n = len(pages)
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Kids [{kids}] /Count {n} >>"]
    font = 3 + 2 * n
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                       f"/Resources << /Font << /F1 {font} 0 R >> >> /Contents {4 + 2 * i} 0 R >>")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream.decode()}\nendstream")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(f"<< /Producer ({producer}) /Creator ({creator}) >>")
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info {len(objects)} 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def mirror_cache(tmp_path: Path, state: list[bytes], central: list[bytes] = (),
                 uncached: list[bytes] = ()) -> Path:
    """A cache dir whose metadata lists the given PDFs; all but `uncached` are cached."""
    cache = tmp_path / "mirror"
    (cache / "meta").mkdir(parents=True)
    (cache / "http" / "bodies").mkdir(parents=True)

    def row(body: bytes, kind: str | None) -> str:
        return json.dumps({"metadata": {"Type": kind} if kind else {},
                           "gcs_link": f"pdfs/{sha(body)}.pdf", "other_links": []}) + "\n"
    rows = {"acts.jsonl": "".join(row(b, "STATE") for b in [*state, *uncached]),
            "acts_new.jsonl": "",
            "central_acts.jsonl": "".join(row(b, None) for b in central)}
    for name, text in rows.items():
        (cache / "meta" / name).write_text(text, encoding="utf-8")
    for body in [*state, *central]:
        (cache / "http" / "bodies" / sha(body)).write_bytes(body)
    return cache


def run(cache: Path, *args: str) -> int:
    return extract_mirror_texts.main(["--cache-dir", str(cache), "--workers", "2", *args])


def text_record(cache: Path, body: bytes) -> dict:
    return json.loads((cache / "texts" / f"{sha(body)}.json").read_text(encoding="utf-8"))


def test_writes_a_text_record_per_selected_pdf(tmp_path: Path) -> None:
    pdf = make_pdf(["Section one text", "Section two text"], producer="OmniPage CSDK 18")
    cache = mirror_cache(tmp_path, [pdf])
    assert run(cache, "--select", "state") == 0
    record = text_record(cache, pdf)
    assert record["sha256"] == sha(pdf)
    assert record["pages"] == 2
    assert record["producer"] == "OmniPage CSDK 18"
    assert record["creator"] == "Test Creator"
    assert re.fullmatch(r"pdftotext \d+\.\d+\.\d+", record["extractor"])
    # one form feed ends each page
    assert [page.strip() for page in record["text"].split("\f")] == [
        "Section one text", "Section two text", ""]
    assert "error" not in record


def test_a_second_run_extracts_nothing(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    first, second = make_pdf(["First Act"]), make_pdf(["Second Act"])
    cache = mirror_cache(tmp_path, [first, second])
    assert run(cache) == 0
    (cache / "texts" / f"{sha(first)}.json").write_text('{"kept": true}\n', encoding="utf-8")
    capsys.readouterr()
    assert run(cache) == 0
    assert "2 selected, 2 already extracted; extracted 0" in capsys.readouterr().out
    assert text_record(cache, first) == {"kept": True}


def test_a_corrupt_pdf_gives_null_text_and_an_error(tmp_path: Path) -> None:
    corrupt = b"%PDF-1.4\nthis is not a pdf body\n"
    cache = mirror_cache(tmp_path, [corrupt])
    assert run(cache) == 0
    record = text_record(cache, corrupt)
    assert record["sha256"] == sha(corrupt)
    assert record["text"] is None
    assert record["error"].startswith("pdfinfo")


def test_a_selected_pdf_missing_from_the_cache_fails_the_run(
        tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    cached, absent = make_pdf(["Cached Act"]), make_pdf(["Absent Act"])
    cache = mirror_cache(tmp_path, [cached], uncached=[absent])
    assert run(cache) == 1
    assert "missing from cache 1" in capsys.readouterr().out
    assert text_record(cache, cached)["text"].startswith("Cached Act")
    assert not (cache / "texts" / f"{sha(absent)}.json").exists()


def test_limit_extracts_at_most_n_pdfs(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    pdfs = [make_pdf([f"Act {n}"]) for n in range(3)]
    cache = mirror_cache(tmp_path, pdfs)
    assert run(cache, "--limit", "1") == 0
    assert len(list((cache / "texts").iterdir())) == 1
    assert "3 selected, 0 already extracted; extracted 1" in capsys.readouterr().out


def test_select_chooses_which_pdfs_are_extracted(tmp_path: Path) -> None:
    state, central = make_pdf(["State Act"]), make_pdf(["Central Act"])
    cache = mirror_cache(tmp_path, [state], central=[central])
    assert run(cache, "--select", "central") == 0
    assert sorted(p.name for p in (cache / "texts").iterdir()) == [f"{sha(central)}.json"]


def test_a_body_that_is_not_a_pdf_is_flagged_without_running_poppler(tmp_path: Path) -> None:
    # The mirror stores India Code's error page under a PDF name for some records.
    page = b"<html><b><center>The Problem may be due to 500 Server Error/404 Page Not Found.</center></b></html>"
    cache = mirror_cache(tmp_path, [page])
    assert run(cache) == 0
    record = text_record(cache, page)
    assert (record["text"], record["not_pdf"]) == (None, True)
    assert record["error"].startswith("not a PDF: b'<html>")


# --- OCR (--ocr): tesseract for PDFs without a usable text layer -------------

needs_tesseract = pytest.mark.skipif(not (shutil.which("tesseract") and shutil.which("pdftoppm")),
                                     reason="tesseract or pdftoppm is not installed")
LINES = ["THE IMAGINARY FEES ACT, 1999", "1. Short title and commencement.", "This Act may be called the",
         "Imaginary Fees Act, 1999.", "2. Levy of fees. There shall be levied", "a fee on every imaginary service",
         "at the rates the Government may specify."]


def scanned_pdf(lines: list[str], font_path: str | None = None) -> bytes:
    """An image-only PDF (no text layer) of the lines, as a scanner makes."""
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("L", (1700, 2200), 255)
    font = ImageFont.truetype(font_path, 56) if font_path else ImageFont.load_default(size=44)
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((120, 150 + 80 * i), line, fill=0, font=font)
    out = BytesIO()
    image.save(out, "PDF", resolution=200)
    return out.getvalue()


def test_tsv_text_joins_words_lines_and_paragraphs() -> None:
    header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = [(1, 1, 1, 1, 1, 96.0, "Short"), (1, 1, 1, 1, 2, 90.0, "title."), (1, 1, 1, 2, 1, 80.0, "This"),
            (1, 2, 1, 1, 1, 70.0, "2."), (1, 2, 1, 1, 2, -1.0, " ")]
    tsv = "\n".join([header, "1\t1\t0\t0\t0\t0\t0\t0\t0\t0\t-1\t",
                     *(f"5\t{p}\t{b}\t{a}\t{li}\t{w}\t0\t0\t0\t0\t{c}\t{t}" for p, b, a, li, w, c, t in rows)])
    assert extract_mirror_texts.tsv_text(tsv) == ("Short title.\nThis\n\n2.\n", [96.0, 90.0, 80.0, 70.0])


@needs_tesseract
def test_ocr_replaces_an_empty_text_layer_when_confident(tmp_path: Path) -> None:
    scan = scanned_pdf(LINES)
    cache = mirror_cache(tmp_path, [scan])
    assert run(cache, "--ocr") == 0
    record = text_record(cache, scan)
    assert record["ocr"]["used"] is True and record["ocr"]["confidence"] >= 70
    assert (record["ocr"]["lang"], record["ocr"]["dpi"]) == ("eng", 300)
    assert record["ocr"]["engine"].startswith("tesseract ")
    assert "Imaginary Fees Act, 1999" in record["text"] and record["text"].endswith("\f")


@needs_tesseract
def test_a_blank_scan_keeps_its_text_layer_and_records_the_attempt(tmp_path: Path) -> None:
    blank = scanned_pdf([])
    cache = mirror_cache(tmp_path, [blank])
    assert run(cache, "--ocr") == 0
    record = text_record(cache, blank)
    assert record["ocr"]["used"] is False and record["ocr"]["confidence"] is None
    assert not record["text"].strip()


@needs_tesseract
def test_ocr_redoes_only_records_without_a_text_layer_or_an_attempt(
        tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    scan, digital = scanned_pdf(LINES), make_pdf(["Born digital text"] * 20)
    cache = mirror_cache(tmp_path, [scan, digital])
    run(cache)  # without --ocr: the scan's record has no text and no attempt
    assert "ocr" not in text_record(cache, scan)
    capsys.readouterr()
    run(cache, "--ocr")
    assert "1 already extracted; extracted 1" in capsys.readouterr().out
    assert text_record(cache, scan)["ocr"]["used"] is True and "ocr" not in text_record(cache, digital)
    run(cache, "--ocr")
    assert "2 already extracted; extracted 0" in capsys.readouterr().out


DEVANAGARI_FONTS = ["/System/Library/Fonts/Kohinoor.ttc",
                    "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
                    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"]
DEVANAGARI_FONT = next((f for f in DEVANAGARI_FONTS if Path(f).exists()), None)
# Words without vowel signs that need reordering (PIL lays out text without shaping here).
HINDI_LINES = ["भारत सरकार का राजपत्र", "असाधारण भाग दो खंड एक", "सरकार का आदेश", "भारत सरकार का राजपत्र",
               "सरकार का आदेश सभा", "असाधारण भाग दो खंड एक"]


def has_hindi_ocr() -> bool:
    run = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=False)
    return "hin" in run.stdout.split()


@needs_tesseract
@pytest.mark.skipif(DEVANAGARI_FONT is None, reason="no Devanagari font to draw the scan")
def test_a_devanagari_scan_english_cannot_read_is_read_in_hindi(tmp_path: Path) -> None:
    if not has_hindi_ocr():
        pytest.skip("tesseract has no hin language data")
    scan = scanned_pdf(HINDI_LINES * 3, DEVANAGARI_FONT)  # over MIN_TEXT_CHARS
    cache = mirror_cache(tmp_path, [scan])
    assert run(cache, "--ocr") == 0
    record = text_record(cache, scan)
    assert (record["ocr"]["lang"], record["ocr"]["script"], record["ocr"]["used"]) == ("hin+eng", "Devanagari", True)
    assert "सरकार" in record["text"]
    from enrich.state_act_documents import classify_text
    assert classify_text(record)["language"] == "hi"


def test_ocr_text_is_classified_as_tesseract_ocr_with_its_engine_as_extractor() -> None:
    from enrich.state_act_documents import classify_text, extractor_of
    record = {"text": "1. Short title. This Act may be called the Imaginary Fees Act. " * 5,
              "producer": "Canon iR-ADV", "extractor": "pdftotext 26.11.0",
              "ocr": {"engine": "tesseract 5.5.4", "lang": "eng", "dpi": 300, "confidence": 91.2, "used": True}}
    assert classify_text(record)["text_source"] == "tesseract_ocr"
    assert classify_text(record)["text_status"] == "extracted"
    assert extractor_of(record) == "tesseract 5.5.4 (eng, 300 dpi)"
    assert extractor_of({**record, "ocr": {**record["ocr"], "used": False}}) == "pdftotext 26.11.0"


def test_a_script_found_before_its_language_had_a_model_is_retried() -> None:
    record = {"text": "", "ocr": {"lang": "eng", "used": False, "confidence": 30.0, "script": "Kannada"}}
    assert extract_mirror_texts.needs_script_ocr(record)
    unknown = {**record, "ocr": {**record["ocr"], "script": "Cyrillic"}}
    assert not extract_mirror_texts.needs_script_ocr(unknown)


def test_a_legacy_font_text_layer_needs_ocr_once() -> None:
    legacy = {"text": "ÁÍÚ ÇÈé àüö " * 40}
    assert extract_mirror_texts.needs_legacy_ocr(legacy)
    assert not extract_mirror_texts.needs_legacy_ocr({**legacy, "ocr": {"lang": "hin+eng", "used": False}})
    assert not extract_mirror_texts.needs_legacy_ocr({"text": "The Act " * 60})
    assert not extract_mirror_texts.needs_legacy_ocr({"text": "अधिनियम ÁÍÚ ÇÈé " * 40})


def test_each_indic_script_and_urdu_gives_its_language() -> None:
    from enrich.state_act_documents import classify_text
    samples = {"ಕರ್ನಾಟಕ ಅಧಿನಿಯಮ ": "kn", "കേരള നിയമം ": "ml", "قانون جموں و کشمیر ": "ur",
               "தமிழ்நாடு சட்டம் ": "ta", "অসম আইন ": "bn", "The Act ": "en"}
    for text, language in samples.items():
        assert classify_text({"text": text * 60})["language"] == language
    assert classify_text({"text": "ಕರ್ನಾಟಕ ಅಧಿನಿಯಮ The Act of the State " * 30})["language"] == "mixed"
