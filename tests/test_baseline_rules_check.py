"""Baseline, design ruling 10 and decisions "Batch 3, A10" point 1: headrace rules check validates the rules key
baseline and the baseline file (a reason it cannot be used is an error), names its size, and warns when it was taken
under other size limits or names files that no longer exist; a project without a baseline lints as before."""

import pytest

from _size_limits import CLASS, FILE, FUNCTION, limit
from headrace.baseline import render
from headrace.cli_commands import RULES_TOP_LEVEL_KEYS, lint_rules

ENTRY = {"file": "a.py", "type": "naming", "subject": "function name 'badName'", "severity": "warning"}
# the project's limits as a baseline records them: Python's built-in ones and the range (design A)
LIMITS = {"max_file_lines": limit("python", FILE), "max_function_lines": limit("python", FUNCTION),
          "max_class_methods": limit("python", CLASS), "warn_file_lines": None, "warn_function_lines": None,
          "range_percent": 10}


def _project(tmp_path, rules=None, entries=(ENTRY,), thresholds=LIMITS, text=None):
    (tmp_path / "a.py").write_text("def badName():\n    return 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    if rules is not None:
        (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if text is None:
        text = render(list(entries), dict(thresholds), "2026-11-13T00:00:00Z")
    if text is not False:
        (tmp_path / ".headrace" / "baseline.json").write_text(text, encoding="utf-8")
    return [(f["level"], f["message"]) for f in lint_rules(tmp_path)]


def test_the_key_is_known_and_a_usable_baseline_is_named(tmp_path):
    assert "baseline" in RULES_TOP_LEVEL_KEYS
    findings = _project(tmp_path, rules="baseline:\n  enabled: true\n  file: .headrace/baseline.json\n")
    assert ("info", "baseline: 1 finding in 1 file") in findings
    assert not [f for f in findings if f[0] != "info"]


@pytest.mark.parametrize("rules, message", [
    ("baseline: [x]\n", "the rules key baseline cannot be used: it should be a mapping"),
    ("baseline:\n  enabled: 1\n", "the rules key baseline cannot be used: baseline.enabled should be true or false"),
    ("baseline:\n  file: ../x.json\n",
     "the rules key baseline cannot be used: baseline.file should be a path inside the project"),
])
def test_a_key_that_cannot_be_used_is_an_error(tmp_path, rules, message):
    assert ("error", message) in _project(tmp_path, rules=rules)


def test_an_unknown_key_of_the_section_is_a_warning(tmp_path):
    findings = _project(tmp_path, rules="baseline:\n  path: x.json\n")
    assert any(level == "warning" and "'path'" in message and "baseline" in message for level, message in findings)


def test_a_baseline_file_that_cannot_be_used_is_an_error(tmp_path):
    findings = _project(tmp_path, text='{"headrace_baseline": 1, "findings": []}')
    assert ("error", ".headrace/baseline.json cannot be used: format version 1, this Headrace reads versions 2, 3 and 4; "
                     "every finding is counted") in findings


def test_other_size_limits_and_missing_files_are_warnings(tmp_path):
    gone = dict(ENTRY, file="old/gone.py")
    findings = _project(tmp_path, entries=(ENTRY, gone), thresholds=dict(LIMITS, max_function_lines=40))
    assert ("warning", "the baseline was taken under other size limits; headrace baseline --force takes a new one") \
        in findings
    assert ("warning", "the baseline names 1 file that no longer exists (old/gone.py); headrace baseline --update "
                       "moves or removes its entries") in findings


def test_a_switched_off_baseline_is_named_and_not_read(tmp_path):
    findings = _project(tmp_path, rules="baseline:\n  enabled: false\n", text="{")
    assert ("info", "baseline: switched off (baseline.enabled is false)") in findings
    assert not [f for f in findings if f[0] == "error"]


def test_without_a_baseline_the_findings_are_as_before(tmp_path):
    findings = _project(tmp_path, text=False)
    assert not any("baseline" in message for _, message in findings)
