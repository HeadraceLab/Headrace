"""The designer's answer Q12 of 2026-11-27 (B): a name the file system refuses (a component or the whole path longer
than it takes) is answered with the `path` finding at every verdict entry point. `Headrace.check_file` and the MCP tool
`check_file` give the error-level `path` violation `invalid path: <reason>` that `check_new_code` and the write tools
give (risk 100), no longer the `file` finding `cannot read file: <path> (<reason>)`; the table of tool arguments states
check_file's cell as the one derived for every verdict tool. A name the file system takes, and a file that cannot be
read for another reason, keep their `file` finding."""
import errno
import json
import os

import pytest

import _changelog
from conformance import tool_arguments as listed
from conformance.tool_calls import TOOLS, call
from headrace import Headrace
from headrace.tools import argument_kinds as kinds
from headrace.tools.argument_rows import BY_KEY, ROWS

REFUSED = {
    "a component longer than the limit": listed.REFUSED_PATH,
    "a component longer than the limit under a directory that does not exist": "nosuchdir/" + "x" * 300 + ".py",
    "a path longer than the limit (the conformance list's)": listed.OVER_LONG_PATH,
    "a path longer than the limit of long components": "/".join(["d" * 200] * 25) + "/x.py",
}


@pytest.fixture(scope="module")
def trial(tmp_path_factory):
    project, _ = listed.make_trial(tmp_path_factory.mktemp("q12"))
    return Headrace(str(project))


def _findings(violations) -> list:
    return [(v.type, v.severity, v.message, v.file, v.suggestion) for v in violations]


def _refused_here(guard, value: str) -> bool:
    """Whether this file system refuses the name (the whole path, or a component as a name in the project root)"""
    for candidate in [value] + [part for part in value.split("/") if part]:
        try:
            os.lstat(os.path.join(guard.project_path, candidate))
        except OSError as error:
            if error.errno == errno.ENAMETOOLONG:
                return True
    return False


@pytest.mark.parametrize("label", REFUSED)
def test_the_api_answers_a_refused_name_with_the_path_finding_check_new_code_gives(label, trial):
    value = REFUSED[label]
    if not _refused_here(trial, value):
        pytest.skip("this file system takes the name")
    found, written = trial.check_file(value), trial.check_new_code(value, "x = 1\n")
    assert [(v.type, v.severity) for v in found.violations] == [("path", "error")], found.violations
    assert found.violations[0].message.startswith("invalid path: "), found.violations
    assert _findings(found.violations) == _findings(written.violations)
    assert (found.risk_score, found.go_ahead, found.risk_level, found.score_points) == (100, False, "high", {"path": 100})
    assert found.summary == written.summary


@pytest.mark.parametrize("label", REFUSED)
def test_the_check_file_tool_gives_the_api_s_path_finding(label, trial):
    value = REFUSED[label]
    if not _refused_here(trial, value):
        pytest.skip("this file system takes the name")
    api = [(v.type, v.message) for v in trial.check_file(value).violations]
    response, escaped = call(trial, "check_file", {"file_path": value})
    answer = json.loads(response["result"]["content"][0]["text"])
    assert escaped is None and response["result"]["isError"] is False, response
    assert [(v["type"], v["message"]) for v in answer["violations"]] == api and api[0][0] == "path", answer
    assert answer["risk_score"] == 100 and answer["go_ahead"] is False
    direct = TOOLS["check_file"].execute(trial, {"file_path": value})
    assert [(v["type"], v["message"]) for v in direct["violations"]] == api


@pytest.mark.parametrize("value", [REFUSED["a component longer than the limit"], "x" * 300 + "/a.py",
                                   "src/" + "\u4e2d" * 256 + ".py"])
def test_a_component_over_the_limit_is_refused_by_its_length_whatever_the_platform_reports(value, trial, monkeypatch):
    """Some platforms report an over-long name as missing (Windows with long paths off): check_file judges a component
    over 255 characters by its length, as check_new_code does, so the finding does not depend on the platform"""
    def missing(target, *args, **kwargs):
        raise FileNotFoundError(errno.ENOENT, "No such file or directory")
    monkeypatch.setattr(os, "lstat", missing)
    found = trial.check_file(value)
    assert [(v.type, v.message) for v in found.violations] == [
        ("path", "invalid path: file name too long (a single path component exceeds 255 characters)")]


def test_a_name_the_file_system_takes_and_a_read_failure_keep_the_file_finding(trial):
    value = "src/" + "x" * 252 + ".py"
    assert [(v.type, v.message) for v in trial.check_file(value).violations] == [
        ("file", f"file does not exist: {value}")]


def test_check_file_s_cell_is_the_one_derived_for_every_verdict_tool():
    """The table states no file finding for a refused name any more: check_file's cell is path_cells' (the path
    violation 'invalid path: <reason>', made by CoreChecker._refused_name), and no row answers the case with the
    sentence 'cannot read file'"""
    row = BY_KEY["check_file.file_path"]
    assert row.answer(kinds.REFUSED_NAME) == kinds.path_cells(kinds.VERDICT, kinds.PROJECT_FILE)[kinds.REFUSED_NAME]
    assert row.answer(kinds.REFUSED_NAME).made_by == kinds.CORE_REFUSED
    assert not [r.key for r in ROWS if kinds.REFUSED_NAME in r.cases
                and r.answer(kinds.REFUSED_NAME).sentence == kinds.CANNOT_READ]


def test_the_documents_state_the_path_finding():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    unreleased = _changelog.since("internal 0.1.2")
    assert "`Headrace.check_file` answers a name the file system refuses" in unreleased
    assert "`score_points` reads `{\"path\": 100}` where it read `{\"file\": 100}`" in unreleased
    for name in ("README.md", "docs/GUIDE.md", "docs/API.md", "docs/CHANGELOG.md"):
        text = (root / name).read_text(encoding="utf-8")
        for old in ("a file name that is too long included", "also for a file name that is too long",
                    "a name the file system refuses is the `file` finding", "length limit the `file` finding"):
            assert old not in text, (name, old)
