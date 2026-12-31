"""Baseline, design rulings 1 to 3 (decisions "Batch 3, A10" points 2 and 3): the fingerprint of a finding, its
subject and measure, and the matching of a file's findings against the baseline's entries (known, new, worsened,
fixed)."""
import pytest

from _size_limits import FUNCTION, over
from headrace.baseline import Baseline, finding_entry, fingerprint, match_file
from headrace.checkers.base import Violation
from headrace.guard import Headrace


def _v(type_, message, severity="warning", line=1, file="a.py"):
    return Violation(type=type_, severity=severity, message=message, line=line, file=file)


@pytest.mark.parametrize("message, subject, measure", [
    ("file exceeds 500 lines (2947 lines)", "file", 2947),
    ("file exceeds 400 lines (450 lines); the limit is 500", "file", 450),
    ("function 'get_form' exceeds 50 lines (55 lines)", "function 'get_form'", 55),
    ("function 'run' has 60 lines of its own (90 lines in all, 2 nested functions) and exceeds 50 lines",
     "function 'run'", 60),
    ("container function 'run' spans 90 lines and defines 2 nested functions", "container function 'run'", 90),
    ("class 'Walk' exceeds 20 methods (34 methods)", "class 'Walk'", 34),
    ("function 'f' exceeds 50 lines (61 lines); set by size.overrides 'src/**'", "function 'f'", 61),
])
def test_size_subjects_and_measures(message, subject, measure):
    assert fingerprint(_v("size", message)) == (subject, measure)


def test_a_duplicate_name_subject_ignores_the_other_files():
    one = _v("duplication", "function name 'helper' is already defined in other files: b.py")
    two = _v("duplication", "function name 'helper' is already defined in other files: b.py, c.py, d.py")
    assert fingerprint(one) == fingerprint(two) == ("function name 'helper'", None)


def test_a_duplicate_body_subject_is_the_function_that_has_it_whatever_its_partners():
    """Design "what the baseline takes a finding to be", ruling 1: which other functions share the body, where they
    are and how many is no part of the subject; nor is the cap's tail"""
    one = _v("duplicate_content", "function 'f' (lines 3-20, 18 lines) has the same body as 'g' in b.py:7")
    moved = _v("duplicate_content", "function 'f' (lines 9-26, 18 lines) has the same body as 'g' in b.py:40, "
                                    "'h' in c.py:2")
    other = _v("duplicate_content", "function 'f' (lines 9-26, 18 lines) has the same body as 'k' in z.py:2 and "
                                    "others (12 in all) (2 more functions of this file have the same body as others)")
    assert fingerprint(one) == fingerprint(moved) == fingerprint(other) == ("function 'f'", None)


def test_a_parse_error_subject_is_empty_whatever_the_interpreter():
    a = _v("parse_error", "cannot parse Python code (current interpreter Python 3.12): invalid syntax", "error")
    b = _v("parse_error", "cannot parse Python code (current interpreter Python 3.9): invalid syntax", "error")
    assert fingerprint(a) == fingerprint(b) == ("", None)


def test_a_test_file_finding_has_one_subject_whatever_its_message():
    # Rework RW6 of 2026-11-20: a file has at most one test-file finding, known by its file and type alone
    from headrace.baseline import TEST_FILE_SUBJECT
    assert fingerprint(_v("test_presence", "no test file found")) == (TEST_FILE_SUBJECT, None)
    assert fingerprint(_v("test_presence", "no test file matching test_presence.patterns was found")) == (
        TEST_FILE_SUBJECT, None)


@pytest.mark.parametrize("type_, message", [
    ("naming", "function name 'badName' should be snake_case"),
    ("dependency", "layer 'models' must not depend on layer 'views' (from app.views import x)"),
])
def test_every_other_type_keeps_its_message_as_subject(type_, message):
    assert fingerprint(_v(type_, message)) == (message, None)


LONG = over("python", FUNCTION)  # past the range of Python's function limit (design A)


def _project(tmp_path, body_lines=LONG, above=0):
    body = "\n".join(f"    x{i} = {i}" for i in range(body_lines - 1))
    (tmp_path / "a.py").write_text("\n" * above + f"def long_one():\n{body}\n", encoding="utf-8")
    return Headrace(str(tmp_path))


def _fingerprints(result):
    return sorted((v.type, *fingerprint(v)) for v in result.violations)


def test_a_fingerprint_survives_lines_inserted_above_and_a_changed_measure(tmp_path):
    before = _fingerprints(_project(tmp_path).check_file("a.py"))
    after = _fingerprints(_project(tmp_path, body_lines=LONG + 8, above=5).check_file("a.py"))
    assert [(t, s) for t, s, _ in before] == [(t, s) for t, s, _ in after]
    assert ("size", "function 'long_one'", LONG) in before and ("size", "function 'long_one'", LONG + 8) in after


def _baseline(*violations, file="a.py"):
    return Baseline([finding_entry(v, file) for v in violations])


def test_matching_marks_known_new_worsened_and_counts_fixed():
    base = _baseline(_v("size", "function 'f' exceeds 50 lines (55 lines)", line=10),
                     _v("naming", "function name 'badName' should be snake_case", line=3),
                     _v("naming", "function name 'gone' should be snake_case", line=4))
    known = _v("naming", "function name 'badName' should be snake_case", line=30)
    worse = _v("size", "function 'f' exceeds 50 lines (63 lines)", line=40)
    new = _v("naming", "function name 'otherName' should be snake_case", line=50)
    counts = match_file(base, "a.py", [new, worse, known])
    assert (known.baseline, worse.baseline, new.baseline) == ("known", "worsened", "new")
    assert worse.was == 55 and "was" not in known.__dict__
    assert counts == {"known": 1, "new": 1, "worsened": 1, "fixed": 1}


def test_a_lower_measure_is_known_and_a_raised_severity_is_worsened_with_the_old_severity():
    base = _baseline(_v("size", "function 'f' exceeds 50 lines (55 lines)"),
                     _v("size", "function 'g' exceeds 40 lines (45 lines); the limit is 50", severity="info"))
    lower = _v("size", "function 'f' exceeds 50 lines (52 lines)")
    raised = _v("size", "function 'g' exceeds 40 lines (45 lines); the limit is 50", severity="warning")
    match_file(base, "a.py", [lower, raised])
    assert lower.baseline == "known" and raised.baseline == "worsened" and raised.was == "info"


def test_findings_of_one_fingerprint_pair_in_line_order():
    base = _baseline(_v("size", "function '__init__' exceeds 50 lines (60 lines)", line=10),
                     _v("size", "function '__init__' exceeds 50 lines (70 lines)", line=90))
    first = _v("size", "function '__init__' exceeds 50 lines (60 lines)", line=15)
    second = _v("size", "function '__init__' exceeds 50 lines (71 lines)", line=95)
    third = _v("size", "function '__init__' exceeds 50 lines (51 lines)", line=200)
    counts = match_file(base, "a.py", [third, second, first])
    assert (first.baseline, second.baseline, third.baseline) == ("known", "worsened", "new")
    assert second.was == 70 and counts["fixed"] == 0


def test_a_file_absent_from_the_baseline_has_only_new_findings():
    base = _baseline(_v("naming", "function name 'badName' should be snake_case"))
    finding = _v("naming", "function name 'badName' should be snake_case", file="b.py")
    assert match_file(base, "b.py", [finding]) == {"known": 0, "new": 1, "worsened": 0, "fixed": 0}
    assert finding.baseline == "new"
