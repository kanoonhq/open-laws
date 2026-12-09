"""The India Code mirror fetcher (scripts/crawlers/mirror.py) against the local
fixture server of test_crawler.py: metadata at a pinned revision, PDFs behind
an archive.org-style redirect, each verified against its SHA-256 name."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from crawlers import mirror  # noqa: E402
import test_crawler  # noqa: E402
from test_crawler import FakeClock, FixtureServer, StubRng, make_client, ok  # noqa: E402

server = test_crawler.server  # the local fixture server, shared with the crawler tests

STATE_PDF, CENTRAL_PDF, RULE_PDF = b"%PDF state", b"%PDF central", b"%PDF rule"


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def record(body: bytes, kind: str | None, links: list[bytes] = ()) -> dict:
    return {
        "id": sha(body)[:8], "source_url": "https://www.indiacode.nic.in/handle/123456789/1",
        "metadata": {"Type": kind} if kind else {},
        "gcs_link": f"pdfs/{sha(body)}.pdf",
        "other_links": [{"section": "Rules", "gcs_link": f"pdfs/{sha(b)}.pdf"} for b in links],
    }


def serve_mirror(server: FixtureServer, pdfs: dict[str, bytes]) -> None:
    files = {"acts.jsonl": [record(STATE_PDF, "STATE", [RULE_PDF])],
             "acts_new.jsonl": [record(STATE_PDF, "State")],
             "central_acts.jsonl": [record(CENTRAL_PDF, None)]}
    for name, rows in files.items():
        body = "".join(json.dumps(r) + "\n" for r in rows).encode()
        server.script[f"/hf/metadata/{name}"] = ok(body)
    for digest, body in pdfs.items():
        server.script[f"/ia/pdfs-{digest[:2]}.zip/{digest}.pdf"] = [
            (302, {"Location": f"/node/view_archive.php?file={digest}.pdf&archive=x"}, b"")]
        server.script[f"/node/view_archive.php?file={digest}.pdf&archive=x"] = ok(body)


def run(server: FixtureServer, tmp_path: Path, *args: str) -> int:
    return mirror.main(["--cache-dir", str(tmp_path / "m"), *args], clock=FakeClock(),
                       rng=StubRng(), hf_base=server.base + "/hf/", ia_base=server.base + "/ia/")


def log(tmp_path: Path) -> list[dict]:
    return [json.loads(line) for line in (tmp_path / "m" / "pdfs.jsonl").read_text().splitlines()]


def test_selections_pick_state_central_and_subordinate_pdfs(tmp_path: Path) -> None:
    rows = [record(STATE_PDF, "STATE", [RULE_PDF]), record(STATE_PDF, "State"),
            record(CENTRAL_PDF, None)]
    assert mirror.select_pdfs(rows, "state") == [sha(STATE_PDF)]
    assert mirror.select_pdfs(rows, "central") == [sha(CENTRAL_PDF)]
    assert mirror.select_pdfs(rows, "subordinate") == [sha(RULE_PDF)]
    assert mirror.select_pdfs(rows, "all") == sorted(map(sha, (STATE_PDF, CENTRAL_PDF, RULE_PDF)))


def test_fetch_order_takes_one_pdf_per_shard_in_turn() -> None:
    shas = ["aa1", "aa2", "aa3", "bb1", "cc1", "cc2"]
    assert mirror.by_shard_round_robin(shas) == ["aa1", "bb1", "cc1", "aa2", "cc2", "aa3"]


def test_mirror_url_shards_by_hash_prefix() -> None:
    digest = "4c" + "0" * 62
    assert mirror.mirror_url(digest) == (
        f"https://archive.org/download/india-central-state-acts/pdfs-4c.zip/{digest}.pdf")


def test_fetches_metadata_and_verified_pdfs_through_the_redirect(server: FixtureServer,
                                                                 tmp_path: Path) -> None:
    serve_mirror(server, {sha(STATE_PDF): STATE_PDF})
    assert run(server, tmp_path, "--select", "state") == 0
    assert [e["sha256"] for e in log(tmp_path) if e["ok"]] == [sha(STATE_PDF)]
    assert mirror.cached_pdf(tmp_path / "m", sha(STATE_PDF)).read_bytes() == STATE_PDF
    assert (tmp_path / "m" / "meta" / "central_acts.jsonl").exists()
    # The datanode URL is sent as given: its query keeps its (signed) order.
    assert f"/node/view_archive.php?file={sha(STATE_PDF)}.pdf&archive=x" in server.paths()


def test_a_pdf_whose_bytes_do_not_match_its_name_fails(server: FixtureServer,
                                                       tmp_path: Path) -> None:
    serve_mirror(server, {sha(STATE_PDF): b"%PDF tampered"})
    assert run(server, tmp_path, "--select", "state") == 1
    [entry] = log(tmp_path)
    assert not entry["ok"] and "sha256" in entry["error"]
    assert mirror.cached_pdf(tmp_path / "m", sha(STATE_PDF)) is None


def test_rerun_fetches_no_pdf_again(server: FixtureServer, tmp_path: Path) -> None:
    serve_mirror(server, {sha(STATE_PDF): STATE_PDF})
    run(server, tmp_path, "--select", "state")
    before = len([p for p in server.paths() if p.startswith(("/ia/", "/node/"))])
    assert run(server, tmp_path, "--select", "state") == 0
    after = len([p for p in server.paths() if p.startswith(("/ia/", "/node/"))])
    assert after == before


def test_redirect_loop_is_an_error(server: FixtureServer, tmp_path: Path) -> None:
    server.script["/loop"] = [(302, {"Location": "/loop"}, b"")]
    client = make_client(tmp_path)
    try:
        mirror.follow(client, server.base + "/loop")
    except mirror.MirrorError as exc:
        assert "redirects" in str(exc)
    else:
        raise AssertionError("expected MirrorError")
