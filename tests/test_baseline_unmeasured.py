"""Rework B3-9 (recheck of B3, R-1): for the ratchet a file is "not fully checked" only when it has a parse error or a
note that something about this file could not be measured in this run. Those notes are decided by where they are
produced (skip_notes.Unmeasured: function_length_skip, content_tree_sitter_skip, the duplicate-body caps), not by
their text; a note that a check is off, not configured, or does not exist for the language does not freeze a file."""
import json
import sys

import pytest

from headrace import cli
from headrace.checkers.base import Violation
from headrace.cli_baseline import fully_checked
from headrace.core import CheckResult
from headrace.skip_notes import Unmeasured, content_tree_sitter_skip, function_length_skip, FUNCTION_LENGTH_LABELS


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


@pytest.mark.parametrize("rules", ["layers: []\n", "size:\n  max_file_lines: 500\n"])
def test_update_drops_a_paid_off_finding_when_no_layers_are_configured(tmp_path, monkeypatch, capsys, rules):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (tmp_path / "a.py").write_text("def badName():\n    return 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    _run(monkeypatch, capsys, "baseline")
    (tmp_path / "a.py").write_text("def good_name():\n    return 1\n", encoding="utf-8")
    code, out = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 1 fixed")
    assert "left the entries" not in out
    entries = json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    assert not any("badName" in entry["subject"] for entry in entries)


def _result(*notes, parse_error=False):
    violations = [Violation(type="parse_error", severity="error", message="x")] if parse_error else []
    return CheckResult(file="a.py", violations=violations, skipped_checks=list(notes))


@pytest.mark.parametrize("note", [
    "layer dependencies (no layers configured)", "layer dependencies (the file matches no layer)",
    "forbidden patterns (not checked for r)", "naming (not checked for cpp)", "function length (generated file)",
    "test file check (not checked for swift)",
    # A text equal to a "could not measure" note but not produced as one does not count either
    "function length for Go (tree-sitter extra not installed)",
])
def test_a_note_that_a_check_does_not_apply_leaves_the_file_fully_checked(note):
    assert fully_checked(_result(note))


def test_a_could_not_measure_note_or_a_parse_error_makes_it_partly_checked():
    from headrace.skip_notes import FUNCTION_LENGTH_SKIPS
    label = FUNCTION_LENGTH_LABELS["go"]
    reason = next(iter(FUNCTION_LENGTH_SKIPS[label]))
    for note in (function_length_skip(label, reason), content_tree_sitter_skip(label, reason)):
        assert isinstance(note, Unmeasured) and not fully_checked(_result(note))
    assert not fully_checked(_result(parse_error=True))


def test_the_duplicate_body_caps_are_could_not_measure_notes(tmp_path):
    from headrace.guard import Headrace
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        "duplication:\n  content:\n    enabled: true\n    min_lines: 2\n    min_tokens: 1\n", encoding="utf-8")
    body = "def f1():\n"
    for depth in range(2, 8):
        body += "    " * (depth - 1) + f"def f{depth}():\n"
    body += "    " * 7 + "return 1\n"
    (tmp_path / "a.py").write_text(body, encoding="utf-8")
    result = Headrace(str(tmp_path), baseline=False).check_file("a.py")
    notes = [n for n in result.skipped_checks if n.startswith("duplicate bodies for")]
    assert notes and all(isinstance(n, Unmeasured) for n in notes) and not fully_checked(result)
