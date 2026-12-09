"""Tests for scripts/extract_mirror_texts.py: tiny PDFs generated here are put in
a fixture mirror cache (meta/*.jsonl + http/bodies/{sha256}) and extracted with
the real poppler tools."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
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
