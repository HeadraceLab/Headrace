"""D4 (the designer, reply 6): no state of one call, such as a template, a configuration or a language, persists into
a later call or into a check of another language in the same session.

Generated from the table of tool arguments and from the Headrace signatures (tests/_no_state_leak.py, whose docstring
names the argument forms the derivation takes and when it needs an edit): every MCP tool argument that carries a
template, a rule choice or a language, and every Headrace method parameter that does, is called first with each of its
non-default values (each code file for a path); then every later call a leak could reach is made, in order, in the same
session. Each later answer must equal the answer the same call gets in a session of its own (MCP) or on an object of
its own (API) that makes no other call, so that state one call leaves for any later one shows, the first call's and a
later call's alike. Those references come from a fresh process per form and trial project (a subprocess, once per test
run), which makes the later calls in the reverse order, so that state of the process (a module global, a class
attribute, a cache) one later call leaves for the next shows too. The configuration path and the languages of a session (HEADRACE_CONFIG and HEADRACE_LANGUAGE, the Headrace
constructor's config_path and language; the rules file an absolute path in the trial project) are settings of a whole
session: a later session or object of the same process must answer as the references do.

Normalised before the comparison, and only these: the project root (each configuration writes its own trial project)
and the fields that record a moment (_no_state_leak.MOMENT_FIELDS: CheckResult.timestamp). API answers are compared as
JSON in their own key order; a set, which has no order, is sorted.

Headrace.skipped_checks on a fresh object and after a scanning call (AZL-56, repaired: the note of a file in no layer
is worked out from the scan results a check reads) has its own test besides the general comparison."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import _no_state_leak as leak
from _mcp_client import Client
from headrace.guard import Headrace

TESTS = Path(__file__).resolve().parent
SRC = TESTS.parent / "src"
PROJECTS = tuple(leak.PROJECTS)
_FRESH = {}


def fresh(form, project, directory):
    """The reference answers of form (mcp or api) for project: each later call in its own session or object, in a fresh
    process (one subprocess per form and project and test run)"""
    if (form, project) not in _FRESH:
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(TESTS), str(SRC)])}
        proc = subprocess.run([sys.executable, str(TESTS / "_no_state_leak.py"), form, project, str(directory)],
                              cwd=str(directory.parent), env=env, capture_output=True, text=True, timeout=600)
        assert proc.returncode == 0, proc.stderr[-4000:]
        _FRESH[form, project] = json.loads(proc.stdout)
    return _FRESH[form, project]


@pytest.fixture
def setup(tmp_path_factory, tmp_path, request):
    """(form, project name, the project's root in this test's directory, the reference answers)"""
    form, project = request.param
    expected = fresh(form, project, tmp_path_factory.mktemp("d4fresh") / "project")
    return form, project, leak.write_project(tmp_path / "project", project), expected


def _cases(form, calls):
    return [pytest.param((form, project), call, id=f"{project}: {call[0]}") for project in PROJECTS
            for call in calls(project)]


def _settings(form):
    return [pytest.param((form, project), index, id=f"{project}: {name}") for project in PROJECTS
            for index, name in enumerate(leak.SETTING_NAMES)]


def _mcp_session(root, monkeypatch, environment=None):
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    for name in ("HEADRACE_CONFIG", "HEADRACE_LANGUAGE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in (environment or {}).items():
        monkeypatch.setenv(name, value)
    return leak.McpAsker(Client())


def _same(got, expected):
    missing = leak.differences(got, expected)
    assert not missing, "\n".join(f"{name}:\n  this session: {got.get(name)}\n  its own session: {expected.get(name)}"
                                  for name in missing[:5])


def test_the_lists_are_derived_from_the_table_and_the_signatures():
    """The facts of the derivation, so that a change in the table or the signatures shows here (edit the sets for a new
    tool or method; see _no_state_leak's docstring for the argument forms the derivation takes)"""
    first = {tool for project in PROJECTS for _, tool, _ in leak.mcp_first_calls(project)}
    assert first == {"generate_rules", "check_new_code", "check_file", "pre_flight_check", "check_naming",
                     "check_dependency", "enforcement_check", "safe_write"}
    assert {name for name, _ in leak.api_entry_points()} == {
        "auto_check", "check_bytes", "check_file", "check_file_incremental", "check_naming", "check_new_code",
        "dependency_diagram", "directories_not_entered", "generate_rules", "in_scope", "is_gitignored", "left_out",
        "left_out_of_checks", "links_not_entered", "make_result", "naming_skips", "normalize_path", "rules_for", "rules_for_language",
        "skipped_checks", "unread_files"}


@pytest.mark.parametrize("setting", [index for index, name in enumerate(leak.SETTING_NAMES) if "configuration" in name],
                         ids=lambda index: leak.SETTING_NAMES[index])
def test_the_settings_load_the_rules_file(tmp_path, monkeypatch, setting):
    """The configuration-path settings read the trial project's second rules file (an absolute path), on both sides"""
    root = leak.write_project(tmp_path / "project", PROJECTS[0])
    _, environment, constructor = leak.session_settings(PROJECTS[0], root)[setting]
    config = Headrace(str(root), **constructor).config
    assert config["size"]["max_file_lines"] == 3 and config["naming"]["functions"] == "camelCase"
    asker = _mcp_session(root, monkeypatch, environment)
    try:
        answer = json.loads(asker.ask("check_file", {"file_path": "app/core.py"})["text"])
    finally:
        asker.close()
    assert answer["thresholds"]["max_file_lines"] == 3, answer["thresholds"]


@pytest.mark.parametrize("setup, first", _cases("mcp", leak.mcp_first_calls), indirect=["setup"])
def test_mcp_a_first_call_leaves_no_state_in_the_session(setup, monkeypatch, first):
    _, project, root, expected = setup
    _, tool, arguments = first
    asker = _mcp_session(root, monkeypatch)
    try:
        asker.ask(tool, arguments)
        got = leak.normalised(leak.mcp_later_answers(project, asker.ask), root)
    finally:
        asker.close()
    _same(got, expected)


@pytest.mark.parametrize("setup, setting", _settings("mcp"), indirect=["setup"])
def test_mcp_the_settings_of_a_session_do_not_reach_a_later_session(setup, monkeypatch, setting):
    _, project, root, expected = setup
    asker = _mcp_session(root, monkeypatch, leak.session_settings(project, root)[setting][1])
    try:
        for _, tool, arguments in leak.mcp_first_calls(project):
            asker.ask(tool, arguments)
    finally:
        asker.close()
    asker = _mcp_session(root, monkeypatch)
    try:
        got = leak.normalised(leak.mcp_later_answers(project, asker.ask), root)
    finally:
        asker.close()
    _same(got, expected)


@pytest.mark.parametrize("setup, first", _cases("api", leak.api_first_calls), indirect=["setup"])
def test_api_a_first_call_leaves_no_state_in_the_object_or_the_process(setup, first):
    _, project, root, expected = setup
    _, method, kwargs = first
    guard = Headrace(str(root))
    leak.api_call(guard, method, kwargs)
    _same(leak.normalised(leak.api_later_answers(project, guard), root), expected)
    _same(leak.normalised(leak.api_later_answers(project, Headrace(str(root))), root), expected)


@pytest.mark.parametrize("setup, setting", _settings("api"), indirect=["setup"])
def test_api_the_settings_of_an_object_do_not_reach_a_later_object(setup, setting):
    _, project, root, expected = setup
    configured = Headrace(str(root), **leak.session_settings(project, root)[setting][2])
    for _, method, kwargs in leak.api_first_calls(project):
        leak.api_call(configured, method, kwargs)
    leak.api_later_answers(project, configured)
    _same(leak.normalised(leak.api_later_answers(project, Headrace(str(root))), root), expected)


@pytest.mark.parametrize("project", PROJECTS)
def test_api_skipped_checks_is_that_of_a_fresh_object(tmp_path, project):
    """AZL-56: skipped_checks answers on a fresh object as on one that made a scanning call, and as the check does"""
    root = leak.write_project(tmp_path / "project", project)
    path, code = next(iter(leak.code_files(project).items()))
    fresh_answer = Headrace(str(root)).skipped_checks(path, code)
    guard = Headrace(str(root))
    checked = guard.check_new_code(path, code).skipped_checks
    assert guard.skipped_checks(path, code) == fresh_answer
    assert fresh_answer == checked  # docs/API.md: the skipped_checks that check_new_code lists
