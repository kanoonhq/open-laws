#!/usr/bin/env python3
"""
Open Laws India — Upload gazette source PDFs to the Hugging Face Hub
===================================================================
The India Code mirror's PDFs stay public at the pinned mirror revision, but the
PRS-hosted Gazette of India copies and the Constitution PDF exist only where
they were fetched. This uploads each one the build used (an `ok` line of an
acts.jsonl in a --gazette-dir) to the dataset repo as pdfs/{sha256}.pdf, the
path the Central supplement's gcs_link already names, after checking its
SHA-256. Files already on the Hub are skipped by the Hub (same content).

Needs a Hugging Face token with write access (`hf auth login`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

from crawlers.client import PoliteClient

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "kanoonhq/open-laws"
DEFAULT_GAZETTE_DIRS = [ROOT / ".cache" / "prs", ROOT / ".cache" / "constitution"]


def gazette_pdfs(dirs: list[Path]) -> dict[str, Path]:
    """sha256 -> cached PDF body, for every ok line, each body verified."""
    pdfs = {}
    for d in dirs:
        for line in (d / "acts.jsonl").read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if not record.get("ok"):
                continue
            body = PoliteClient.body_path(d / "http", record["sha256"])
            if hashlib.sha256(body.read_bytes()).hexdigest() != record["sha256"]:
                raise ValueError(f"{body}: SHA-256 does not match {record['sha256']}")
            pdfs[record["sha256"]] = body
    return pdfs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--gazette-dir", type=Path, action="append")
    parser.add_argument("--repo-id", default=REPO_ID)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    pdfs = gazette_pdfs(args.gazette_dir or DEFAULT_GAZETTE_DIRS)
    size = sum(p.stat().st_size for p in pdfs.values())
    print(f"{len(pdfs)} gazette PDFs, {size / 1e6:.0f} MB")
    if args.dry_run:
        return 0
    from huggingface_hub import HfApi
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "pdfs"
        stage.mkdir()
        for sha, body in sorted(pdfs.items()):
            shutil.copyfile(body, stage / f"{sha}.pdf")
        HfApi().upload_folder(repo_id=args.repo_id, repo_type="dataset", folder_path=str(stage),
                              path_in_repo="pdfs", commit_message=f"Gazette source PDFs ({len(pdfs)})")
    print(f"uploaded to https://huggingface.co/datasets/{args.repo_id}/tree/main/pdfs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
