"""
Open Laws India — Hugging Face Hub Sync
=======================================
Uploads DATASET_CARD.md (as the Hub repo's README.md), CHANGELOG.md, data/manifest.json and
exactly the data files listed in the manifest to the Hugging Face dataset repo, in one commit.
The repository's own README.md is the GitHub README and is not uploaded.
The card's `configs` must name every Parquet table in the manifest; a table
the build partitioned ({stem}/{part}.parquet) is read through the glob
{stem}/*.parquet, which is written into the uploaded card.

Usage:
  HF_TOKEN=... python scripts/push_to_hub.py
  python scripts/push_to_hub.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Iterable
from pathlib import Path

from table_files import partition_dir, table_files

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
REPO_ID = "kanoonhq/open-laws"
DATA_FILES = re.compile(r"^(  data_files: )(\S+)$", re.MULTILINE)


def dataset_card(card: str, files: Iterable[str]) -> str:
    """The dataset card as uploaded: each config's data_files names its table's file,
    or the glob of its parts when the build partitioned it. Raises ValueError
    when a config's table is not in the manifest, or a manifest table has no config."""
    files = list(files)
    _, front, body = card.split("---\n", 2)
    covered: set[str] = set()

    def resolve(match: re.Match[str]) -> str:
        parts = table_files(files, match[2])
        if not parts:
            raise ValueError(f"dataset-card config file {match[2]} is not in the manifest")
        covered.update(parts)
        return match[1] + (match[2] if parts == [match[2]] else f"{partition_dir(match[2])}/*.parquet")

    front = DATA_FILES.sub(resolve, front)
    if missing := [f for f in files if f.endswith(".parquet") and f not in covered]:
        raise ValueError(f"{', '.join(missing)} has no dataset-card config")
    return f"---\n{front}---\n{body}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync the dataset to the Hugging Face Hub.")
    parser.add_argument("--repo-id", default=REPO_ID)
    parser.add_argument("--dry-run", action="store_true", help="List the upload without sending it")
    args = parser.parse_args()

    manifest = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
    # Data files sit at the Hub repo root (a partitioned table under its own
    # directory), matching the dataset card's configs. The dataset card links
    # CHANGELOG.md, so it ships alongside it.
    card = dataset_card((ROOT / "DATASET_CARD.md").read_text(encoding="utf-8"), manifest["files"])
    uploads: dict[str, Path | bytes] = {"README.md": card.encode("utf-8"), "CHANGELOG.md": ROOT / "CHANGELOG.md",
                                        "manifest.json": DATA_DIR / "manifest.json"}
    uploads |= {name: DATA_DIR / name for name in manifest["files"]}

    for path_in_repo, local in uploads.items():
        source = local.relative_to(ROOT) if isinstance(local, Path) else "DATASET_CARD.md (dataset card)"
        print(f"{source} -> {args.repo_id}/{path_in_repo}")
    if args.dry_run:
        return 0

    from huggingface_hub import CommitOperationAdd, HfApi

    api = HfApi(token=os.environ["HF_TOKEN"])
    api.create_repo(repo_id=args.repo_id, repo_type="dataset", exist_ok=True)
    api.create_commit(
        repo_id=args.repo_id,
        repo_type="dataset",
        operations=[
            CommitOperationAdd(path_in_repo=path_in_repo,
                               path_or_fileobj=local if isinstance(local, bytes) else str(local))
            for path_in_repo, local in uploads.items()
        ],
        commit_message=f"Sync {manifest['version']}",
    )
    print(f"Synced {manifest['version']} to https://huggingface.co/datasets/{args.repo_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
