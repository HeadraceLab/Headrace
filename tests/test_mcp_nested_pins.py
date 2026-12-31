"""Ruling W30 of 2026-11-15, the other side: a file of the outer project and a plain ignored path answer byte for byte
as on main 6cb3bd28, also after calls into nested checkouts in the same session (item 3: a plain ignored path keeps
ruling D8); check_dependency's not-checked mark (item 2) is the one addition, and without it its answer is main's."""
import hashlib
import json

import pytest

from _mcp_client import close_all
from _nested_session import SESSIONS, TOOLS, Session, arguments, as_before_points
from _nested_tree import KINDS, VIEW, build

OUTER_FILE = "src/views/bad_ctrl.py"
IGNORED = "ignored/src/views/bad.py"
# The mark check_dependency adds for a source no check covers (item 2), as the other tools give it
MARK = {"skipped_checks": ["file ignored by .gitignore"],
        "summary": "⏭️ not checked, ignored by .gitignore: ignored/src/views/bad.py", "risk_level": "not_checked"}
# sha256 of the answers' texts on main 6cb3bd28, in the order _answers asks (OUTER_FILE then IGNORED, each tool of
# TOOLS), check_dependency's answer for IGNORED without MARK and with main's recommendation; the same in both
# kinds of session. The texts name the rules file's directory, so the digest is of main's texts read under the
# product's name of today (taken again from main's own program at a rename, never from the renamed one)
# Design A (size limits by language, 2026-12-12) changed the thresholds every answer carries (Python's limits and
# range_percent): the digest was taken again from the head's answers, which hold nothing else new (main 5fb29c31's was
# ea08efb353805478a9f3b71eb4eee7f585636b42161b0be174714c9d12c2133f)
MAIN = "ba0e1348897fd8d71d7ac984a9b0e0eeda7705a50cf5d34b29c39401290af34d"


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def _main_wording(text):
    """The text with the test-file finding in main's wording (reworded by W14a, ruling C1 of 2026-11-20) and name,
    and the file-size suggestion in main's words"""
    return text.replace("no test file named after this file was found (the check goes by file name)",
                        "no corresponding test file found").replace(
        "), or name the project's test files in test_presence.patterns", ")").replace(
        "test_presence", "test_coverage").replace(  # the kind's name on main (the designer's answer 32)
        "look at whether the file holds more than one responsibility; if it is one unit, say so in overrides with a "
        "reason", "consider splitting it into several files")  # the file-size sentence (size-words), main's words


def _answers(client):
    texts = []
    for path in (OUTER_FILE, IGNORED):
        for tool in TOOLS:
            text = as_before_points(client.text(tool, arguments(tool, path, written=path.rsplit("/", 1)[0] + "/pinned.py")))
            if tool == "check_dependency" and path == IGNORED:
                payload = json.loads(text)
                assert {key: payload.pop(key, None) for key in MARK} == MARK
                # Follow-up (a): the recommendation says what the mark says, not "follows the layer rules"
                assert payload["recommendation"] == MARK["summary"]
                payload["recommendation"] = "the dependency follows the layer rules"
                text = json.dumps(payload, indent=2, ensure_ascii=False)
            texts.append(_main_wording(text))
    return texts


def _digest(texts):
    return hashlib.sha256("\n\x00\n".join(texts).encode("utf-8")).hexdigest()


@pytest.mark.parametrize("session", SESSIONS)
def test_outer_and_ignored_answers_are_mains_before_and_after_nested_calls(tmp_path, monkeypatch, session):
    outer = build(tmp_path / "t")
    client = Session(session, outer, monkeypatch, tmp_path / "start")
    before = _answers(client)
    for kind in KINDS.values():
        for tool in TOOLS:
            if tool != "safe_write":
                client.ask(tool, arguments(tool, f"{kind}/{VIEW}"))
    after = _answers(client)
    client.close()
    assert after == before
    assert _digest(before) == MAIN


@pytest.mark.parametrize("rules,summary,note", [
    ("scope: ['src/models/**']\n", "⏭️ not checked, outside the scope of the rules file: src/views/a.py",
     "file outside scope"),
    ("exemptions:\n  - pattern: 'src/views/**'\n    reason: generated\n", "⏭️ exempt from checks: src/views/a.py "
     "(generated)", "file exempt: generated"),
    ("", "⏭️ exempted from checks by ignore_patterns: src/views/a.py", "file exempted by ignore_patterns"),
], ids=["scope", "exempt", "ignore_patterns"])
def test_check_dependency_marks_every_kind_of_source_left_unchecked(tmp_path, monkeypatch, rules, summary, note):
    from headrace.guard import Headrace
    from headrace.tools.check_tools import CheckDependencyTool
    (tmp_path / "p/.headrace").mkdir(parents=True)
    (tmp_path / "p/.headrace/rules.yaml").write_text(rules, encoding="utf-8")
    if not rules:
        (tmp_path / "p/.headrace/enforcement.json").write_text('{"enforcement": {"ignore_patterns": ["src/views/*"]}}',
                                                             encoding="utf-8")
    (tmp_path / "p/src/views").mkdir(parents=True)
    (tmp_path / "p/src/views/a.py").write_text("import os\n", encoding="utf-8")
    payload = CheckDependencyTool().execute(Headrace(str(tmp_path / "p")), {"source": "src/views/a.py",
                                                                           "target": "os"})
    assert (payload["summary"], payload["skipped_checks"], payload["risk_level"]) == (summary, [note], "not_checked")
    assert payload["recommendation"] == summary


def test_check_dependency_of_a_checked_source_carries_no_mark(tmp_path):
    from headrace.guard import Headrace
    from headrace.tools.check_tools import CheckDependencyTool
    (tmp_path / "p/src/views").mkdir(parents=True)
    (tmp_path / "p/src/views/a.py").write_text("import os\n", encoding="utf-8")
    payload = CheckDependencyTool().execute(Headrace(str(tmp_path / "p")), {"source": "src/views/a.py", "target": "os"})
    assert list(payload) == ["source", "target", "source_layer", "target_layer", "is_forbidden", "recommendation"]
