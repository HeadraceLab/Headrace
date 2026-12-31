"""The dependency_cycle step of code about to be written, where the checks read the content and the scan cannot (ledger
row N-17; design K3, line R1): the entry of the new content has a parse_error and no import, so the step compared the
project without the file's own edges, and the check passed with no word. It now hands one record (cause error), whose
line and record stand once in every answer of a check of new code, and so in Headrace.skipped_checks, the list of that check. The stand-in
raises a ValueError, a type the scan records (file_info.PARSE_ERRORS)."""
import json

import pytest

from headrace import Headrace
from headrace.scanner import ProjectScanner

from cycle_projects import path, project, source

ERROR = "ValueError: refused by the test"
MARK = {"python": "REFUSED = {}\n", "go": "var REFUSED = {}\n"}
FAMILIES = tuple(MARK)


@pytest.fixture(autouse=True)
def _the_scan_refuses_the_mark(monkeypatch):
    original = ProjectScanner._extract_symbols

    def refusing(self, info, content):
        if "REFUSED" in content:
            raise ValueError("refused by the test")
        return original(self, info, content)
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", refusing)


def _line(rel):
    return (f"{rel}: the scan cannot read this content ({ERROR}); a dependency cycle that writing it would close is "
            "not found")


def _content(family, number=1):
    return source(family, "alpha", extra=MARK[family].format(number))


def _held(tmp_path, family, state, rules=""):
    """A project whose alpha the scan reads (readable), cannot read, with the words of the new content (same error),
    or does not have (new file)"""
    root = project(tmp_path / "p", family, {"beta": []} if state == "new file" else {"alpha": [], "beta": []}, rules)
    if state == "same error":
        (root / path(family, "alpha")).write_text(_content(family, 0), encoding="utf-8")
    return root


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _said(notes):
    return [note for note in notes if "the scan cannot read this content" in note]


def _record(rel):
    return {"cause": "error", "rule": "scan entry", "words": f"the scan cannot read this content ({ERROR})",
            "consequence": "a dependency cycle that writing it would close is not found",
            "checks": ["dependency_cycle"], "file": rel, "source": "", "covers": "", "at": None, "limit": None,
            "measure": None, "note": _line(rel)}


# ---------- the line and its record, once, on every road ----------

@pytest.mark.parametrize("state", ["readable", "same error", "new file"])
@pytest.mark.parametrize("family", FAMILIES)
def test_the_check_and_its_list_say_it_once(tmp_path, family, state):
    root, rel = _held(tmp_path, family, state), path(family, "alpha")
    result = Headrace(str(root)).check_new_code(rel, _content(family))
    assert _said(result.skipped_checks) == [_line(rel)]
    assert [(cut.cause, cut.rule, cut.file, cut.checks, cut.note()) for cut in result.skips] == [
        ("error", "scan entry", rel, ("dependency_cycle",), _line(rel))]
    assert _said(Headrace(str(root)).skipped_checks(rel, _content(family))) == [_line(rel)]  # a fresh object
    used = Headrace(str(root))
    used.project_map
    assert _said(used.skipped_checks(rel, _content(family))) == [_line(rel)]  # and one that has scanned


@pytest.mark.parametrize("tool, content", [("check_new_code", "code"), ("pre_flight_check", "code"),
                                           ("enforcement_check", "content")])
def test_every_tool_that_checks_new_code_gives_the_line_and_the_record(tmp_path, tool, content):
    root, rel = _held(tmp_path, "python", "readable"), path("python", "alpha")
    answer = _tool(tool).execute_tool(Headrace(str(root)), {"file_path": rel, content: _content("python")})
    assert _said(answer["skipped_checks"]) == [_line(rel)]
    assert answer["skips"] == [_record(rel)] and answer["skips_count"] == 1


def test_a_blocked_safe_write_gives_the_line_and_the_record(tmp_path):
    """Eight naming warnings of 10 points each reach the threshold of 60"""
    root, rel = _held(tmp_path, "python", "readable"), path("python", "alpha")
    code = _content("python") + "".join(f"\n\ndef badName{number}():\n    return {number}\n" for number in range(8))
    answer = _tool("safe_write").execute_tool(Headrace(str(root)), {"file_path": rel, "content": code})
    assert answer["action"] == "blocked", json.dumps(answer)
    assert _said(answer["skipped_checks"]) == [_line(rel)] and answer["skips"] == [_record(rel)]


def test_a_safe_write_that_wrote_gives_the_line_and_the_record(tmp_path):
    """The answer carries what the check before the write named and the check after it cannot (ledger row N-285)"""
    root, rel = _held(tmp_path, "python", "readable"), path("python", "alpha")
    answer = _tool("safe_write").execute_tool(Headrace(str(root)), {"file_path": rel, "content": _content("python")})
    assert answer["action"] == "written", json.dumps(answer)
    assert _said(answer["skipped_checks"]) == [_line(rel)] and answer["skips"] == [_record(rel)]


# ---------- the twins: nothing to say ----------

@pytest.mark.parametrize("family", FAMILIES)
def test_content_the_scan_reads_has_no_line_and_its_new_cycle_is_found(tmp_path, family):
    root = project(tmp_path / "p", family, {"alpha": [], "beta": ["alpha"]})
    rel, code = path(family, "alpha"), source(family, "alpha", ["beta"])
    result = Headrace(str(root)).check_new_code(rel, code)
    assert _said(result.skipped_checks) == [] and [v.type for v in result.violations].count("dependency_cycle") == 1
    assert _said(Headrace(str(root)).skipped_checks(rel, code)) == []


@pytest.mark.parametrize("family", FAMILIES)
def test_the_bytes_the_scan_holds_have_no_line(tmp_path, family):
    """They can close no new cycle; the check of a file on disk is that check"""
    root, rel = _held(tmp_path, family, "same error"), path(family, "alpha")
    assert _said(Headrace(str(root)).check_new_code(rel, _content(family, 0)).skipped_checks) == []
    assert _said(Headrace(str(root)).skipped_checks(rel, _content(family, 0))) == []
    assert _said(Headrace(str(root)).check_file(rel).skipped_checks) == []


def test_a_file_whose_bytes_are_not_the_utf_8_of_its_text_has_no_line_on_disk_either(tmp_path):
    """The check of a file hands the scan the file's own bytes, which the scan holds (ledger row N-286); the same text
    about to be written is other bytes, the UTF-8 of it, and has the line"""
    root, rel = _held(tmp_path, "python", "readable"), path("python", "alpha")
    code = "# coding: latin-1\nREFUSED = '\xe9'\n"
    (root / rel).write_bytes(code.encode("latin-1"))
    assert _said(Headrace(str(root)).check_file(rel).skipped_checks) == []
    assert _said(Headrace(str(root)).check_new_code(rel, code).skipped_checks) == [_line(rel)]


OFF = "dependency_cycles:\n  enabled: false\n"
EXEMPT = "exemptions:\n  - pattern: app/alpha.py\n    reason: test\n    checks: [dependency_cycle]\n"


@pytest.mark.parametrize("rules", [OFF, EXEMPT], ids=["off", "exempt"])
def test_a_step_that_is_off_or_that_the_file_is_exempt_from_has_neither_line_nor_record(tmp_path, rules):
    root, rel = _held(tmp_path, "python", "readable", rules), path("python", "alpha")
    result = Headrace(str(root)).check_new_code(rel, _content("python"))
    assert _said(result.skipped_checks) == [] and list(result.skips) == []
    assert _said(Headrace(str(root)).skipped_checks(rel, _content("python"))) == []


def test_content_at_which_the_checks_stop_has_no_line(tmp_path):
    """A syntax error is the check's own finding: no step ran after it"""
    root, rel = _held(tmp_path, "python", "readable"), path("python", "alpha")
    code = _content("python") + "def f(:\n"
    result = Headrace(str(root)).check_new_code(rel, code)
    assert [v.type for v in result.violations].count("parse_error") == 1 and _said(result.skipped_checks) == []
    assert _said(Headrace(str(root)).skipped_checks(rel, code)) == []


def test_the_verdict_and_the_score_do_not_move(tmp_path):
    """The same code in a project with the step off: only the line differs"""
    answers = []
    for name, rules in (("on", ""), ("off", OFF)):
        root = _held(tmp_path / name, "python", "readable", rules)
        result = Headrace(str(root)).check_new_code(path("python", "alpha"), _content("python"))
        answers.append((result.go_ahead, result.risk_score, result.risk_level, result.summary))
    assert answers[0] == answers[1]
