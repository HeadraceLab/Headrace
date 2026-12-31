"""Rework B3-4 (review of batch 3, L1-4): the fingerprint parser is pinned to the checkers' real output. Each kind of
message the parser reads (file length, a leaf's length, a container's own lines, a container's span, class methods,
a duplicate name, a duplicate body) is produced by the real checker on a fixture, and the subject and measure the
parser gets are asserted, so a changed message text fails here instead of turning every such finding "new"."""
import re

import pytest

from headrace.baseline import fingerprint
from headrace.guard import Headrace

RULES = """size:
  max_file_lines: 30
  max_function_lines: 6
  max_class_methods: 2
duplication:
  content:
    enabled: true
    min_lines: 3
    min_tokens: 5
"""
BODY = "".join(f"    v{i} = {i} * 2\n" for i in range(6)) + "    return v0\n"
A = ("class Many:\n    def one(self):\n        return 1\n\n    def two(self):\n        return 2\n\n"
     "    def three(self):\n        return 3\n\n\n"
     "def leaf():\n" + "".join(f"    x{i} = {i}\n" for i in range(8)) + "    return x0\n\n\n"
     "def holder():\n" + "".join(f"    y{i} = {i}\n" for i in range(7)) +
     "    def inner():\n        return 1\n    return inner\n\n\n"
     "def shared():\n    return 0\n\n\n"
     "def copied():\n" + BODY)
B = "def shared():\n    return 1\n\n\ndef twin():\n" + BODY


@pytest.fixture(scope="module")
def findings(tmp_path_factory):
    root = tmp_path_factory.mktemp("real")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "a.py").write_text(A, encoding="utf-8")
    (root / "b.py").write_text(B, encoding="utf-8")
    return Headrace(str(root), baseline=False).check_file("a.py").violations


def _one(findings, kind, start):
    found = [v for v in findings if v.type == kind and v.message.startswith(start)]
    assert len(found) == 1, [v.message for v in findings]
    return found[0]


@pytest.mark.parametrize("kind, start, subject, measure", [
    ("size", "file exceeds", "file", A.count("\n")),
    ("size", "function 'leaf'", "function 'leaf'", 10),
    ("size", "function 'holder'", "function 'holder'", 9),
    ("size", "container function 'holder'", "container function 'holder'", 11),
    ("size", "class 'Many'", "class 'Many'", 3),
    ("duplication", "function name 'shared'", "function name 'shared'", None),
    ("duplicate_content", "function 'copied'", "function 'copied'", None),
])
def test_the_parser_reads_each_real_message(findings, kind, start, subject, measure):
    violation = _one(findings, kind, start)
    assert fingerprint(violation) == (subject, measure), violation.message
    # A subject holds no line number and no measured value
    assert not re.search(r"\d", subject)
