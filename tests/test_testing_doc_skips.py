"""The section "Skipped tests" of docs/TESTING.md: the kinds of skip the suite has, with no counts and no list of
reasons, which `pytest -rs` prints from a run (the designer's answer 3 of 2026-12-05; the lead's ruling of round 3 of
hygiene-1b: the document claims no completeness, and no test claims that every skip is of a named kind).

Two guards, each of something it reads:
- No count. In the section, no number stands outside a code span (`...`), except a Python version written 3.NN
  (3.10 to 3.15 name behaviour that differs by version). Inside a code span a number is code, not a count, and is
  not read: a lane `ts3.12`, a full version `3.12.16`, even a bare `2410` in backticks pass. A number that follows a
  letter, a digit, a dot or a hyphen (py3.12, UTF-8) is not read either. So "2410 are skipped in py3.12" fails, and
  "from 3.12 on" does not.
- One kind's sentence against a run: the section says the tests that need the tree-sitter extra skip where it is not
  installed. tests/test_multilang_duplicate_bodies.py is run with `-rs` and every tree_sitter module hidden: the file
  skips whole at import, so pytest collects nothing and ends with exit 5 (0 is accepted too), and it must print at
  least one skip of that file whose reason names tree-sitter."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TESTING = ROOT / "docs" / "TESTING.md"
# A number that is not part of a word (UTF-8) or of a longer number, and is not a Python version 3.NN
NUMBER = re.compile(r"(?<![\w.\-])(?!3\.\d\d?(?![\d,.]*\d))\d[\d,.]*")
SAMPLE = "tests/test_multilang_duplicate_bodies.py"
TREE_SITTER_SENTENCE = ("skipped where the extra or the grammar is not installed (in the matrix, every lane but "
                        "`ts3.12` and `linuxts3.12`)")
# Runs pytest with every tree_sitter module hidden, as in an installation without the extra
HIDE_TREE_SITTER = """
import importlib.abc, sys
class _Hide(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0].startswith("tree_sitter"):
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
sys.meta_path.insert(0, _Hide())
import pytest
sys.exit(pytest.main(sys.argv[1:]))
"""


def _section() -> str:
    text = TESTING.read_text(encoding="utf-8")
    start = text.index("\n## Skipped tests\n")
    return text[start:text.index("\n## ", start + 1)]


def counts(text: str) -> list:
    """The numbers of text that stand outside a code span and are not a Python version 3.NN"""
    return NUMBER.findall(re.sub(r"`[^`]*`", "", text))


def test_the_section_says_the_run_is_the_source_of_counts_and_reasons():
    section = " ".join(_section().split())
    assert ("The section gives no counts and no list of reasons: `pytest -rs` prints every skipped test with its "
            "reason, and the run is the source of both.") in section


def test_the_section_holds_no_number_outside_a_code_span_but_a_python_version():
    assert counts(_section().replace("\n## Skipped tests\n", "")) == []


# The first look's sentence and the five of the second look (L1) that the guard of round 2 let through
@pytest.mark.parametrize("trial", ["A plain run skips 2410 tests in `py3.12` and 11 in `ts3.12`.",
                                   "2410 are skipped in py3.12", "A plain run in py3.12 leaves 2,410 out",
                                   "Skipped in py3.12: 2410", "About 1,300 of the suite skip in py3.12",
                                   "(over 2000)"])
def test_a_count_is_found(trial):
    assert counts(trial)


@pytest.mark.parametrize("text", ["from 3.12 on", "3.10 and 3.11", "a name that is not UTF-8",
                                  # inside a code span a number is code: these fail if the spans are read as prose
                                  "a bare count in a code span, `2410`", "the full version `3.12.16` alone"])
def test_a_version_a_code_span_and_a_word_are_not_counts(text):
    assert counts(text) == []


def test_the_tree_sitter_tests_skip_where_the_extra_is_not_installed():
    assert TREE_SITTER_SENTENCE in " ".join(_section().split())
    env = {**os.environ}
    env.pop("HEADRACE_NO_TIMED", None)
    result = subprocess.run([sys.executable, "-c", HIDE_TREE_SITTER, "-q", "-p", "no:cacheprovider", "-rs", SAMPLE],
                            cwd=ROOT, capture_output=True, text=True, timeout=300, env=env)
    # the file skips as a whole at import without the extra, so pytest ends with 5 (nothing ran) rather than 0
    assert result.returncode in (0, 5), result.stdout[-3000:] + result.stderr[-3000:]
    skipped = re.findall(rf"^SKIPPED \[\d+\] {re.escape(SAMPLE)}:\d+: (.*)$", result.stdout, re.MULTILINE)
    assert [reason for reason in skipped if "tree-sitter" in reason], result.stdout[-3000:]
