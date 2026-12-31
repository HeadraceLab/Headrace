"""The designer's notes on readings 13 and 26 of 2026-11-30: two changes of text every project sees stand under
Changed in the CHANGELOG's [Unreleased] section, each as a line of its own (R26: the kind `second_opinion` in the
description and the answers of `explain_violation`; R13: no advice and no count from a generated file's length)."""
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parent.parent


def _changed_entries() -> list:
    changed = _changelog.subsection("internal 0.1.3", "Changed")
    return [line for line in changed.splitlines() if line.startswith("- ")]


def test_r26_the_kind_in_explain_violation_has_its_line_under_changed():
    lines = [line for line in _changed_entries()
             if "`second_opinion`" in line and "`explain_violation`" in line and "every project" in line]
    assert len(lines) == 1, lines
    line = lines[0]
    assert "description" in line and "answers" in line
    assert "name no second opinion" in line


def test_r13_the_generated_length_advice_has_its_line_under_changed():
    lines = [line for line in _changed_entries()
             if line.startswith("- No advice and no count is made from the length of a generated file")]
    assert len(lines) == 1, lines
