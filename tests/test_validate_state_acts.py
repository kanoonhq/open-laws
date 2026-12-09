"""Validator checks for the v0.4.0 State Act and subordinate tables (ticket
#25; spec #20 Validator): corrupt the fixture build with corrupt_output() and
expect validate.py to exit non-zero naming the broken rule. One failing
fixture per rule; the section-row rules (a section's document exists,
text_status other than extracted means no rows, ordinals, segmentation) are in
test_state_act_sections.py."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import BuildOutput, Rows, corrupt_output, run_validator

WORKS = "indian_state_acts.parquet"
DOCUMENTS = "indian_state_act_documents.parquet"
SECTIONS = "indian_state_act_sections.parquet"
SUBORDINATE = "subordinate_legislation.parquet"
MH = "in-mh/act/2018/18"
MH_DOC = f"{MH}/doc/16371"
MH_RULES = f"{MH}~rules/a2a2a2a2a2a2a2a2"
IPC_NOTIFICATION = "in-central/act/1860/45~notifications/3434343434343434"
SHA = "ab" * 32


def rejects(broken: BuildOutput, message: str) -> None:
    result = run_validator(broken.dir)
    assert result.returncode == 1, result.stdout
    assert any(line.startswith("❌") and message in line for line in result.stdout.splitlines()), result.stdout


def update(key: str, value: str, **changes: object):
    def mutate(rows: Rows) -> Rows:
        assert any(r[key] == value for r in rows), value
        return [{**r, **changes} if r[key] == value else r for r in rows]
    return mutate


def duplicate(key: str, value: str):
    def mutate(rows: Rows) -> Rows:
        return [*rows, next(r for r in rows if r[key] == value)]
    return mutate


@pytest.mark.parametrize(("name", "mutate", "message"), [
    (WORKS, duplicate("work_id", MH), f"duplicate work_id {MH}"),
    (DOCUMENTS, duplicate("document_id", MH_DOC), f"duplicate document_id {MH_DOC}"),
    (SECTIONS, duplicate("id", f"{MH_DOC}/~preamble"), f"duplicate id {MH_DOC}/~preamble"),
    (SUBORDINATE, duplicate("id", MH_RULES), f"duplicate id {MH_RULES}"),
])
def test_rejects_a_repeated_id(built: BuildOutput, tmp_path: Path, name: str, mutate, message: str) -> None:
    rejects(corrupt_output(built, tmp_path / "bad", name, mutate), f"{name}: {message}")


def test_rejects_a_document_of_an_unknown_work(built: BuildOutput, tmp_path: Path) -> None:
    broken = corrupt_output(built, tmp_path / "bad", DOCUMENTS,
                            update("document_id", "in-ap/act/1960/2/doc/9000", work_id="in-ap/act/1960/99"))
    rejects(broken, "in-ap/act/1960/2/doc/9000: work_id in-ap/act/1960/99 is not a work of indian_state_acts.parquet")


@pytest.mark.parametrize(("name", "mutate", "message"), [
    (WORKS, update("work_id", MH, jurisdiction="IN-XX"), f"{MH}: jurisdiction IN-XX"),
    (WORKS, update("work_id", "in-ap/act/1960/2", enacting_jurisdiction="IN-HIST-ANDHRA"),
     "in-ap/act/1960/2: enacting_jurisdiction IN-HIST-ANDHRA"),
    (DOCUMENTS, update("document_id", MH_DOC, jurisdiction="IN-OR"), f"{MH_DOC}: jurisdiction IN-OR"),
    (SUBORDINATE, update("id", MH_RULES, parent_jurisdiction="IN-XX"), f"{MH_RULES}: parent_jurisdiction IN-XX"),
])
def test_rejects_an_unknown_jurisdiction_code(built: BuildOutput, tmp_path: Path, name: str, mutate,
                                              message: str) -> None:
    # IN-OR is Odisha's former ISO code: an alias, not a jurisdiction code.
    rejects(corrupt_output(built, tmp_path / "bad", name, mutate), f"{message} is not a jurisdiction code")


OTHER_MIRROR_URL = f"https://archive.org/download/india-central-state-acts/pdfs-ab.zip/{SHA}.pdf"


@pytest.mark.parametrize(("name", "mutate", "label"), [
    (WORKS, update("work_id", MH, source_sha256=None), MH),
    (WORKS, update("work_id", "in-mp/act/2011/259", mirror_url=OTHER_MIRROR_URL), "in-mp/act/2011/259"),
    (DOCUMENTS, update("document_id", MH_DOC, mirror_url=OTHER_MIRROR_URL), MH_DOC),
    (SUBORDINATE, update("id", MH_RULES, source_sha256=SHA), MH_RULES),
])
def test_rejects_a_mirror_url_that_disagrees_with_source_sha256(built: BuildOutput, tmp_path: Path, name: str,
                                                                 mutate, label: str) -> None:
    rejects(corrupt_output(built, tmp_path / "bad", name, mutate), f"{label}: mirror_url ")


@pytest.mark.parametrize(("mutate", "message"), [
    (update("id", MH_RULES, parent_work_id="in-mh/act/2018/99"),
     f"{MH_RULES}: parent_work_id in-mh/act/2018/99 is not a State work"),
    (update("id", IPC_NOTIFICATION, parent_act_id="A1860-99"),
     f"{IPC_NOTIFICATION}: parent_act_id A1860-99 is not a Central Act"),
    (update("id", MH_RULES, parent_work_id=None),
     f"{MH_RULES}: a State item (IN-MH) needs a parent_work_id and no parent_act_id"),
    (update("id", IPC_NOTIFICATION, parent_work_id=MH),
     f"{IPC_NOTIFICATION}: parent_work_id {MH} is not a Central supplement work of an unresolved parent"),
    (update("id", MH_RULES, parent_jurisdiction="IN-KL"),
     f"{MH_RULES}: parent_jurisdiction IN-KL but its work {MH} is IN-MH"),
])
def test_rejects_a_subordinate_item_whose_parent_does_not_resolve(built: BuildOutput, tmp_path: Path, mutate,
                                                                  message: str) -> None:
    rejects(corrupt_output(built, tmp_path / "bad", SUBORDINATE, mutate), message)
