"""The frozen MCP instructions of three real projects whose instructions fill the budget, plain and roots (the
designer's answer of 2026-12-10, lines 92-96; re-frozen by his answer 1 of 2026-12-12): each text is made again and
compared byte for byte, so a change of which pieces fit shows here; and the superseded texts are held by their
digests, so that they are never edited in place ("Mark the old frozen texts as superseded; do not edit them in
place"). tests/conformance/instructions_frozen/README.md says what each file is."""
import hashlib
import json

import pytest

from conformance.instructions_frozen_texts import DIR, SESSIONS, build, file_name, projects, text
from headrace import Headrace, mcp_server

CASES = [(name, session) for name in projects() for session in SESSIONS]


@pytest.mark.parametrize("name, session", CASES)
def test_each_frozen_text_is_made_again_byte_for_byte(tmp_path, name, session):
    frozen = (DIR / "texts" / file_name(name, session)).read_text(encoding="utf-8")
    assert text(build(name, tmp_path / name), session) == frozen


@pytest.mark.parametrize("name, session", CASES)
def test_each_project_fills_the_budget(tmp_path, monkeypatch, name, session):
    """The projects are those whose instructions do not fit whole in the budget, so that what is kept shows"""
    root = build(name, tmp_path / name)
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 9)
    whole = mcp_server.server_instructions(Headrace(str(root)), session == "roots")
    monkeypatch.undo()
    assert len(whole) > mcp_server.INSTRUCTIONS_MAX_CHARS
    assert text(root, session) != whole


def test_there_are_three_projects_each_in_both_sessions():
    assert len(projects()) >= 3
    assert sorted(path.name for path in (DIR / "texts").iterdir()) == sorted(file_name(*case) for case in CASES)


def test_the_superseded_texts_are_unchanged():
    record = json.loads((DIR / "superseded.json").read_text(encoding="utf-8"))["superseded"]
    held = {item["file"]: item["sha256"] for entry in record for item in entry["files"]}
    on_disk = {str(path.relative_to(DIR)).replace("\\", "/") for path in (DIR / "superseded").rglob("*")
               if path.is_file()}
    assert set(held) == on_disk
    for rel, digest in held.items():
        assert hashlib.sha256((DIR / rel).read_bytes()).hexdigest() == digest, f"{rel} was edited in place"
