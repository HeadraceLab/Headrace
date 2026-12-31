"""rules_problems in enforcement_status (the designer's answer 11 of 2026-11-27; the lead's rulings of 2026-11-28): the
errors and warnings `headrace rules check` prints, in its order, each {level, message, file}, right after config_path,
present only when there is at least one; one source (config_lint.rules_problems), run on each call with objects of
its own, its capture of the loaders' warnings per call: two calls in two threads each answer their own project's
problems only."""
import json
import logging
import threading

import pytest

from headrace import Headrace
from headrace.cli_rules import lint_rules, rules_check
from headrace.tools.check_tools import CheckFileTool
from headrace.tools.enforcement_tools import EnforcementStatusTool
from test_config_lint_problems import (BAD_BASELINE, BROKEN_GATE, EVERY_KIND, PROBE_Q11, PY, STALE_BASELINE_KEY,
                                       _write)

MAIN_STATUS_KEYS = ["enabled", "project_path", "rules_count", "rules", "config_path"]
PROBLEM_PROJECTS = [EVERY_KIND, BROKEN_GATE, BAD_BASELINE, STALE_BASELINE_KEY, PROBE_Q11]
IDS = ["every-kind", "broken-gate", "bad-baseline", "baseline-key", "probe-q11"]


def _status(root):
    return EnforcementStatusTool().execute_tool(Headrace(str(root)), {})


@pytest.mark.parametrize("files", PROBLEM_PROJECTS, ids=IDS)
def test_rules_problems_is_the_list_rules_check_prints_less_its_infos(tmp_path, capsys, files):
    root = _write(tmp_path / "p", PY, files)
    rules_check(root, format_type="json")
    printed = json.loads(capsys.readouterr().out)
    expected = [finding for finding in printed if finding["level"] in ("error", "warning")]
    status = _status(root)
    assert expected and status["rules_problems"] == expected
    keys = list(status)
    assert keys[keys.index("config_path") + 1] == "rules_problems"


def test_the_gate_s_fallback_problems_are_there_on_every_call(tmp_path):
    root = _write(tmp_path / "p", PY, BROKEN_GATE)
    guard, tool = Headrace(str(root)), EnforcementStatusTool()
    first, second = tool.execute_tool(guard, {}), tool.execute_tool(guard, {})
    assert first["rules_problems"] == second["rules_problems"]
    assert any(p["file"] == ".headrace/enforcement.json" and p["level"] == "error" for p in second["rules_problems"])


@pytest.mark.parametrize("files", [{}, {".headrace/rules.yaml": "size: {max_file_lines: 300}\n"},
                                   {".headrace/enforcement.json": json.dumps({"enforcement": {"enabled": True}})}],
                         ids=["no-rules-file", "clean-rules-file", "clean-enforcement"])
def test_a_project_without_errors_or_warnings_gets_main_s_answer(tmp_path, files):
    root = _write(tmp_path / "p", PY, files)
    assert not [f for f in lint_rules(root) if f["level"] in ("error", "warning")]
    deviations = ["deviations"] if ".headrace/rules.yaml" in files else []
    assert list(_status(root)) == MAIN_STATUS_KEYS + deviations


def test_a_call_leaves_the_session_s_scanning_as_it_was(tmp_path):
    root = _write(tmp_path / "p", PY, EVERY_KIND, {"web/app.js": "export const a = 1;\n"})
    guard = Headrace(str(root))
    scanner = guard._scanner
    state = (scanner, list(guard.languages), guard.language, getattr(scanner, "reach_language", None),
             list(scanner.languages), scanner.language)
    check = CheckFileTool()
    before = check.execute_tool(guard, {"file_path": "src/a.py"})
    # A marker on the session's scanner: a lint that took the session's objects would write its reach over it
    reach, marker = getattr(scanner, "reach_language", None), object()
    scanner.reach_language = marker
    assert "rules_problems" in EnforcementStatusTool().execute_tool(guard, {})
    assert scanner.reach_language is marker
    scanner.reach_language = reach
    assert check.execute_tool(guard, {"file_path": "src/a.py"}) == before
    assert (guard._scanner, list(guard.languages), guard.language, getattr(guard._scanner, "reach_language", None),
            list(guard._scanner.languages), guard._scanner.language) == state


# Two projects whose loaders each warn (an error of the rules file's own words), and whose unknown keys differ
ALPHA = {".headrace/rules.yaml": "alpha_key: 1\nsize:\n  max_file_lines: -5\n",
         ".headrace/enforcement.json": "{not json"}
BETA = {".headrace/rules.yaml": "beta_key: 1\nsize:\n  max_function_lines: -7\nexemptions:\n  - pattern: 'b/**'\n"}


def _own(name: str, problems) -> bool:
    """Whether every problem belongs to the project name (the other's key and loader errors never appear)"""
    other = "beta" if name == "alpha" else "alpha"
    text = json.dumps(problems)
    return f"{other}_key" not in text and ("max_function_lines" in text) == (name == "beta") and (
        ("enforcement layer configuration" in text) == (name == "alpha"))


def test_two_calls_in_two_threads_each_answer_their_own_project(tmp_path):
    roots = {"alpha": _write(tmp_path / "alpha", PY, ALPHA), "beta": _write(tmp_path / "beta", PY, BETA)}
    guards = {name: Headrace(str(root)) for name, root in roots.items()}
    alone = {name: EnforcementStatusTool().execute_tool(guard, {})["rules_problems"] for name, guard in guards.items()}
    assert all(_own(name, problems) for name, problems in alone.items())
    answers, start = {name: [] for name in guards}, threading.Barrier(2)

    def calls(name):
        for _ in range(15):
            start.wait()
            answers[name].append(EnforcementStatusTool().execute_tool(guards[name], {})["rules_problems"])

    threads = [threading.Thread(target=calls, args=(name,)) for name in guards]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    assert all(problems == alone[name] for name, got in answers.items() for problems in got)
    assert [len(got) for got in answers.values()] == [15, 15]


# The review of q11 (2026-11-28): the capture keyed on the thread of a log record, so a host that sets
# logging.logThreads to False (no thread on its records) turned it off: the warnings went to the handlers and out of
# the lint. The capture now holds without that field; a host that leaves it on sees the same output as before
@pytest.mark.parametrize("files", PROBLEM_PROJECTS, ids=IDS)
def test_the_capture_holds_when_the_host_turns_off_the_thread_of_log_records(tmp_path, capsys, monkeypatch, files):
    root = _write(tmp_path / "p", PY, files)
    rules_check(root, format_type="json")
    capsys.readouterr()  # a note printed once per process (.gitignore's long patterns) is no part of the comparison
    rules_check(root, format_type="json")
    with_threads = capsys.readouterr()
    status = _status(root)
    capsys.readouterr()  # what building the status prints is no part of the comparison
    monkeypatch.setattr(logging, "logThreads", False)
    rules_check(root, format_type="json")
    without = capsys.readouterr()
    assert (without.out, without.err) == (with_threads.out, with_threads.err)
    assert _status(root) == status


# The review of tail-3 (low 2): the two threads at once with logging.logThreads off, the answers taken with it on.
# Mutant: the filter keyed on record.thread again (None for every record) captures nothing, so the problems leak to
# the headrace logger's handlers and are missing from both answers
def test_two_calls_in_two_threads_each_answer_their_own_project_with_the_thread_of_records_off(tmp_path, monkeypatch):
    roots = {"alpha": _write(tmp_path / "alpha", PY, ALPHA), "beta": _write(tmp_path / "beta", PY, BETA)}
    guards = {name: Headrace(str(root)) for name, root in roots.items()}
    alone = {name: EnforcementStatusTool().execute_tool(guard, {})["rules_problems"] for name, guard in guards.items()}
    assert all(problems and _own(name, problems) for name, problems in alone.items())
    leaked = []

    class _Seen(logging.Handler):
        def emit(self, record):
            leaked.append(record.getMessage())

    seen = _Seen(logging.WARNING)
    logging.getLogger("headrace").addHandler(seen)
    monkeypatch.setattr(logging, "logThreads", False)
    answers, start = {name: [] for name in guards}, threading.Barrier(2)

    def calls(name):
        for _ in range(15):
            start.wait()
            answers[name].append(EnforcementStatusTool().execute_tool(guards[name], {})["rules_problems"])

    try:
        threads = [threading.Thread(target=calls, args=(name,)) for name in guards]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=120)
    finally:
        logging.getLogger("headrace").removeHandler(seen)
    assert [len(got) for got in answers.values()] == [15, 15]
    assert all(problems == alone[name] for name, got in answers.items() for problems in got)
    assert leaked == []
