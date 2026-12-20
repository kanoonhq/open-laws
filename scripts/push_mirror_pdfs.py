#!/usr/bin/env python3
"""
Open Laws India — Back up the India Code mirror PDFs and text records to the Hub
===============================================================================
The build reads text records only, but re-extraction (new OCR languages, a
better extractor) needs the PDFs, whose one public copy is the archive.org
mirror. This uploads every verified mirror PDF and its text record to a
dataset repo of its own:

  pdfs/{sha256[:2]}/{sha256}.pdf      the PDF (its Hub LFS SHA-256 is its name)
  texts/{sha256[:2]}/{sha256}.json    the text record extract_mirror_texts.py wrote

The files are hard-linked into a staging folder (no copy) and sent with
upload_large_folder, which resumes after an interruption. --verify lists the
repo and checks every PDF is there with the SHA-256 it is named by (for a PDF
stored as a plain git blob, not LFS, its blob id against the local body's).

--gazettes instead backs up the gazette PDFs from archive.org's Public Resource
gazette collection that the e-Gazette, State Gazette and regulator crawls fetched
(every `ok` record with a sha256), each checked against its SHA-256, to the same
pdfs/ layout. Scans read through archive.org's OCR text have no PDF here.

--prune-local then deletes local PDF bodies the Hub has verified and whose
text is usable (text_status extracted), keeping the rest for future OCR, and
the WARC files (a second copy of the same bodies) and the staging folder.

Needs a Hugging Face write token for the repo's owner (`hf auth login`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

from crawlers.client import PoliteClient
from enrich.state_act_documents import classify_text

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "kanoonhq/open-laws-pdfs"
CARD = """---
license: other
license_name: public-domain-and-government-works
pretty_name: Open Laws India source PDFs
tags: [legal, india, pdf]
---

# Open Laws India: source PDFs

The source PDFs behind [kanoonhq/open-laws](https://huggingface.co/datasets/kanoonhq/open-laws)'s
State Acts, Central supplement and subordinate legislation, from the India Code mirror at
[archive.org/details/india-central-state-acts](https://archive.org/details/india-central-state-acts)
(Public Domain Mark), each checked against the SHA-256 it is named by.

- `pdfs/{sha256[:2]}/{sha256}.pdf`: {pdfs} PDFs. A dataset row's `source_sha256` names its PDF.
- `texts/{sha256[:2]}/{sha256}.json`: the text record extracted from each (pdftotext, or tesseract
  OCR with its language and confidence), which the build reads.

The same `pdfs/` folder also holds the gazette PDFs behind the e-Gazette Central Acts, the State
Gazette Acts and the regulator instruments, from Public Resource's gazette collection on archive.org
([archive.org/details/gazetteofindia](https://archive.org/details/gazetteofindia)). Their text is in
the dataset rows, not under `texts/`.

The gazette PDFs of the Central supplement's `prs` and `constitution` rows are in
kanoonhq/open-laws under `pdfs/`.
"""


def mirror_pdfs(cache: Path) -> list[str]:
    return sorted({r["sha256"] for r in map(json.loads, (cache / "pdfs.jsonl").read_text().splitlines()) if r["ok"]})


GAZETTE_CACHES = {"egazette": "acts.jsonl", "state_gazettes": "acts.jsonl", "regulators": "items.jsonl"}


def gazette_pdfs(cache_root: Path) -> dict[str, Path]:
    """sha256 -> cached PDF body, for every ok gazette record with one, each body verified."""
    pdfs = {}
    for name, listing in GAZETTE_CACHES.items():
        d = cache_root / name
        for record in map(json.loads, (d / listing).read_text(encoding="utf-8").splitlines()):
            if not (record.get("ok") and record.get("sha256")):
                continue
            body = PoliteClient.body_path(d / "http", record["sha256"])
            if hashlib.sha256(body.read_bytes()).hexdigest() != record["sha256"]:
                raise ValueError(f"{body}: SHA-256 does not match {record['sha256']}")
            pdfs[record["sha256"]] = body
    return pdfs


def push_gazettes(cache_root: Path, stage_dir: Path, repo_id: str, upload: bool, verify: bool) -> int:
    pdfs = gazette_pdfs(cache_root)
    print(f"{len(pdfs)} gazette PDFs, {sum(p.stat().st_size for p in pdfs.values()) / 1e9:.2f} GB")
    if upload:
        from huggingface_hub import HfApi
        for sha, body in pdfs.items():
            dst = stage_dir / "pdfs" / sha[:2] / f"{sha}.pdf"
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.link(body, dst)
        HfApi().upload_large_folder(repo_id=repo_id, repo_type="dataset", folder_path=str(stage_dir))
    if verify:
        hub = hub_pdfs(repo_id)
        missing = [s for s, body in pdfs.items() if not on_hub(s, hub.get(s), body)]
        print(f"Hub: {len(hub)} PDFs; {len(missing)} of {len(pdfs)} gazette PDFs missing or with a different SHA-256")
        return 1 if missing else 0
    return 0


def stage(cache: Path, shas: list[str], out: Path) -> None:
    for sha in shas:
        for src, dst in [(PoliteClient.body_path(cache / "http", sha), out / "pdfs" / sha[:2] / f"{sha}.pdf"),
                         (cache / "texts" / f"{sha}.json", out / "texts" / sha[:2] / f"{sha}.json")]:
            if src.exists() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.link(src, dst)
    (out / "README.md").write_text(CARD.replace("{pdfs}", f"{len(shas):,}"), encoding="utf-8")


def hub_pdfs(repo_id: str) -> dict[str, tuple[str, str]]:
    """Each Hub PDF's name -> ("lfs", its SHA-256) or, stored as a plain git blob, ("blob", its blob id)."""
    from huggingface_hub import HfApi
    return {Path(f.path).stem: (("lfs", f.lfs.sha256) if getattr(f, "lfs", None) else ("blob", f.blob_id))
            for f in HfApi().list_repo_tree(repo_id, repo_type="dataset", path_in_repo="pdfs",
                                            recursive=True, expand=True) if f.path.endswith(".pdf")}


def git_blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def on_hub(sha: str, entry: tuple[str, str] | None, body: Path) -> bool:
    """The Hub copy is this PDF: its LFS SHA-256 is the name, or its git blob id is the local body's."""
    if entry is None:
        return False
    kind, digest = entry
    if kind == "lfs":
        return digest == sha
    return body.exists() and digest == git_blob_id(body.read_bytes())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".cache" / "mirror")
    parser.add_argument("--stage-dir", type=Path, default=ROOT / ".cache" / "hub_mirror")
    parser.add_argument("--repo-id", default=REPO_ID)
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--prune-local", action="store_true", help="after --verify passes")
    parser.add_argument("--gazettes", action="store_true",
                        help="back up the e-Gazette, State Gazette and regulator PDFs instead")
    args = parser.parse_args(argv)
    if args.gazettes:
        return push_gazettes(ROOT / ".cache", ROOT / ".cache" / "hub_gazettes", args.repo_id,
                             args.upload, args.verify)
    shas = mirror_pdfs(args.cache_dir)
    present = [s for s in shas if PoliteClient.body_path(args.cache_dir / "http", s).exists()]
    print(f"{len(shas)} mirror PDFs, {len(present)} cached locally")
    if args.upload:
        from huggingface_hub import HfApi
        api = HfApi()
        api.create_repo(args.repo_id, repo_type="dataset", exist_ok=True, private=False)
        stage(args.cache_dir, present, args.stage_dir)
        api.upload_large_folder(repo_id=args.repo_id, repo_type="dataset", folder_path=str(args.stage_dir))
    if args.verify or args.prune_local:
        hub = hub_pdfs(args.repo_id)
        missing = [s for s in shas
                   if not on_hub(s, hub.get(s), PoliteClient.body_path(args.cache_dir / "http", s))]
        print(f"Hub: {len(hub)} PDFs; {len(missing)} of {len(shas)} missing or with a different SHA-256")
        if missing:
            return 1
    if args.prune_local:
        freed = kept = 0
        for sha in present:
            path = args.cache_dir / "texts" / f"{sha}.json"
            record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            if classify_text(record)["text_status"] != "extracted":
                kept += 1
                continue
            body = PoliteClient.body_path(args.cache_dir / "http", sha)
            freed += body.stat().st_size
            body.unlink()
        shutil.rmtree(args.stage_dir, ignore_errors=True)  # its hard links would keep the bodies on disk
        warc = args.cache_dir / "http" / "warc"
        for f in warc.glob("*.warc.gz"):
            freed += f.stat().st_size
            f.unlink()
        print(f"pruned: kept {kept} PDFs without usable text; freed {freed / 1e9:.1f} GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
