r"""Places where the code did not match the documentation (found in the 2026-10-30 review of the docs): failing tests first, then minimal code fixes.

1. In path globs, *, ?, [...], [!...] and [^...] all match within a single path segment and never match / (negated sets and
   ranges spanning / used to match /, so src/a[!x]b matched src/a/b and put the file in the wrong layer);
2. A pattern written as [], [!], [^] or with a reversed range must not cause an internal error: character sets within one segment follow
   fnmatch.fnmatchcase ([ or a ] right after [!, [^ is an ordinary member of the set; when there is no closing ], [ is an ordinary character), and [^...] is also treated as negation.

Items 3 to 8 are in tests/test_code_fixes_checkers_3_to_8.py.

Rework after the 2026-10-30 review (again with failing tests first):
- Section 2b: patterns in ignore_patterns without / match file names with the same character-set rules as path globs (only [! is negation; a leading ^
  is an ordinary character), which agree with fnmatch.fnmatchcase, reversed ranges included. Since 0.1.1 path globs and name patterns are matched
  without regular expressions (see test_glob_matcher_linear), so the comparisons below go through that matcher.
"""
import fnmatch
import json
import random
import sys
import warnings

import pytest

from headrace import Headrace, cli
from headrace.checkers import base as base_module
from headrace.checkers.base import compile_glob, glob_match
from headrace.checkers.dependency import DependencyChecker


def _project(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- 1. glob wildcards do not cross / ----------

@pytest.mark.parametrize("pattern", ["src/a[!x]b", "src/a[^x]b", "src/a[!-z]b", "src/a[+-0]b", "src/a?b", "src/a*b"])
def test_wildcards_never_match_a_slash(pattern):
    """Negated sets and ranges spanning / (+-0 includes /) do not match /; * and ? never did"""
    assert not glob_match(pattern, "src/a/b")
    assert glob_match(pattern, "src/a.b")      # within a single segment they match as usual


def test_negated_set_does_not_put_a_nested_path_into_the_layer():
    checker = DependencyChecker([{"name": "flat", "pattern": "src/a[!x]b"}, {"name": "rest", "pattern": "src/**"}])
    assert checker.layer_of("src/ayb") == "flat"
    assert checker.layer_of("src/a/b") == "rest"


# ---------- 2. Character sets follow fnmatch.fnmatchcase and cause no internal error ----------

def _segment_matcher(pattern):
    """Headrace's matcher for a single path component (built without regular expressions; no warnings such as FutureWarning)"""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return base_module._Component(base_module._glob_tokens(pattern))


def _fnmatch_oracle(pattern):
    """The verdict of fnmatch.fnmatchcase"""
    return lambda name: fnmatch.fnmatchcase(name, pattern)


# Ranges, negation, ] first, - at either end, backslashes, empty sets, no closing ], [ inside a set, set-operation symbols, reversed ranges
# (when a set starts with ^ after its reversed ranges are removed, ^ is an ordinary character, as in fnmatch)
CURATED = [
    "[abc]", "[a-c]", "[!a-c]", "[]]", "[]a]", "[!]]", "[!]a]", "[]-a]", "[!]-a]",
    "[-a]", "[a-]", "[!-a]", "[!a-]", "[-]", "[!-]", "[--a]", "[---]", "[a-c-e]",
    "[\\]", "[a\\]", "[\\-a]", "[a-\\]", "[\\\\]", "a\\b",
    "[]", "[!]", "[", "[a", "[!", "a[b", "[]x", "[!]x", "[[]", "[[a]", "[![]", "[a[]",
    "[z-a]", "[!z-a]", "[a--c]", "[[--^^]", "[z-a^b]", "[a&&b]", "[a~~b]", "[a||b]", "[a^]", "[!^a]", "a^b",
    "*[]*", "?[!]]?", "[*]", "[?]", "[.]", "[!.]", "*", "?", "a*b", "*a*", "[a-z]*", "[!a-z]?",
]
# Names containing /: Headrace never matches them (fnmatch has no notion of path segments; negated sets, * and ? all match /)
NAME_CHARS = "ab-z!][\\^/"
# Without ^ (fnmatch does not treat [^ as negation; tested separately) and / (a segment never contains it); several [ to generate more sets
PATTERN_CHARS = "ab-z!]\\[[[*?"


def _names(seed):
    rng = random.Random(seed)
    short = [""] + list(NAME_CHARS) + [a + b for a in NAME_CHARS for b in NAME_CHARS]
    return short + ["".join(rng.choice(NAME_CHARS) for _ in range(rng.randint(3, 6))) for _ in range(150)]


def _compare(pattern, oracle_pattern, names):
    """(number of comparisons, number that should match); oracle_pattern is the form handed to fnmatch"""
    expected = _fnmatch_oracle(oracle_pattern)
    matcher = _segment_matcher(pattern)
    compared = matched = 0
    for name in names + [pattern]:
        want = "/" not in name and expected(name)
        assert matcher.match(name) is want, (pattern, name, want)
        compared += 1
        matched += want
    return compared, matched


def test_character_sets_agree_with_fnmatch():
    rng = random.Random(20261030)
    patterns = CURATED + ["".join(rng.choice(PATTERN_CHARS) for _ in range(rng.randint(1, 7))) for _ in range(2000)]
    names = _names(1)
    compared = matched = 0
    for pattern in patterns:
        count, hits = _compare(pattern, pattern, names)
        compared, matched = compared + count, matched + hits
    assert compared > 400000 and matched > 2000, (compared, matched)


def test_caret_negation_is_the_same_as_bang():
    """Headrace also treats [^...] as negation (fnmatch does not): the verdict matches fnmatch's for the [!...] form.
    The prefix and suffix contain no [ or ^, so the constructed [^ always starts the first set; the set has at least one character, so it is always closed
    (when [^] is not followed by ], the set is not closed, [ is an ordinary character, and [^ and [! become different literal text)"""
    rng = random.Random(7)
    outside, inside = "ab-z!]*?", "ab-z!][\\"
    names = _names(3)
    compared = matched = 0
    for _ in range(800):
        prefix = "".join(rng.choice(outside) for _ in range(rng.randint(0, 2)))
        body = "".join(rng.choice(inside) for _ in range(rng.randint(1, 4)))
        suffix = "".join(rng.choice(outside) for _ in range(rng.randint(0, 2)))
        pattern = prefix + "[^" + body + "]" + suffix
        count, hits = _compare(pattern, pattern.replace("[^", "[!", 1), names)
        compared, matched = compared + count, matched + hits
    assert compared > 150000 and matched > 1000, (compared, matched)


@pytest.mark.parametrize("pattern, matches, misses", [
    ("src/[]x", ["src/[]x"], ["src/x", "src/]x"]),            # no closing ]: [ is an ordinary character
    ("[!]", ["[!]"], ["a", "!"]),
    ("[^]", ["[^]"], ["a", "^"]),
    ("[]", ["[]"], ["a"]),
    ("src/[]x]", ["src/]", "src/x"], ["src/y", "src/]x]"]),   # a ] right after [ is an ordinary member of the set
    ("src/[!]x]", ["src/y"], ["src/]", "src/x"]),
    ("src/[^]x]", ["src/y"], ["src/]", "src/x"]),
    ("src/[z-a]", [], ["src/z", "src/a", "src/-"]),            # a reversed range matches no character
    ("src/[!z-a]", ["src/q", "src/-"], ["src/qq"]),            # negated, it matches any single character
])
def test_unusual_character_sets_compile_and_match(pattern, matches, misses):
    assert compile_glob(pattern) is not None
    assert [path for path in matches if not glob_match(pattern, path)] == []
    assert [path for path in misses if glob_match(pattern, path)] == []


ODD_LAYER_RULES = ("layers:\n"
                   "  - {name: odd, pattern: '%s', forbidden_dependencies: [views]}\n"
                   "  - {name: views, pattern: 'src/views/**', forbidden_dependencies: []}\n")


@pytest.mark.parametrize("pattern", ["src/[]x", "[!]"])
def test_odd_layer_patterns_do_not_cause_an_internal_error(tmp_path, monkeypatch, capsys, pattern):
    """End to end: with a layer pattern of src/[]x or [!] in rules.yaml, Headrace checks as usual and the CLI reports no internal error"""
    root = _project(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": ODD_LAYER_RULES % pattern,
                               "src/views/a.py": "import os\n"})
    assert Headrace(str(root)).check_file("src/views/a.py").file == "src/views/a.py"
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "."])
    code = cli.main()
    assert "internal error" not in capsys.readouterr().err
    assert code in (cli.EXIT_OK, cli.EXIT_FAILED)


# ---------- 2b. File-name matching in ignore_patterns: agrees with fnmatch.fnmatchcase ----------

# No / (the file-name branch matches file names only with patterns without /); includes ], -, ^, !, backslash, [ and non-ASCII characters
# CJK fixture: U+4E2D is a three-byte UTF-8 character outside Latin-1, so ranges such as [é-U+4E2D] cross from Latin-1 into the CJK block
FILE_NAME_PATTERN_CHARS = "ab-z!^]\\[[[*?é中😀"
FILE_NAME_CHARS = "ab-z!^]\\[é中😀"
FILE_NAME_CURATED = [p for p in CURATED if "/" not in p] + [
    "[^a]", "[^]a]", "[^-a]", "[a^]", "^", "[^]", "[^!]", "[!^]", "[!^a]", "[é-中]", "[中-é]", "[!中-é]", "*[😀]?",
    "[z-a]*.py", "[a--c]*.py", "[!z-a].py",
]


def _name_glob(pattern, name):
    return base_module.name_glob_match(pattern, name)


def test_name_glob_agrees_with_fnmatchcase():
    """File-name branch matching is compared one by one with the current interpreter's fnmatch.fnmatchcase (no warnings such as FutureWarning when compiling)"""
    rng = random.Random(20261031)
    patterns = FILE_NAME_CURATED + ["".join(rng.choice(FILE_NAME_PATTERN_CHARS) for _ in range(rng.randint(1, 7)))
                                    for _ in range(1500)]
    short = [""] + list(FILE_NAME_CHARS) + [a + b for a in FILE_NAME_CHARS for b in FILE_NAME_CHARS]
    names = short + ["".join(rng.choice(FILE_NAME_CHARS) for _ in range(rng.randint(3, 6))) for _ in range(150)]
    compared = matched = 0
    for pattern in patterns:
        expected = _fnmatch_oracle(pattern)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            _name_glob(pattern, "")
        for name in names + [pattern]:
            want = expected(name)
            assert _name_glob(pattern, name) is want, (pattern, name, want)
            compared += 1
            matched += want
    assert compared > 300000 and matched > 3000, (compared, matched)


@pytest.mark.parametrize("pattern, matches, misses", [
    ("[z-a]*.py", [], ["zoo.py", "a.py", "-.py"]),           # a reversed range matches no character
    ("[a--c]*.py", ["cat.py"], ["a.py", "b.py", "-.py"]),    # with the reversed a-- removed, only c is left in the set
    ("[!z-a].py", ["a.py", "-.py"], ["ab.py"]),              # with the reversed range removed, only negation is left: matches any single character
    ("[^a]", ["^", "a"], ["b"]),                             # a leading ^ is an ordinary character (in path globs, [^a] is negation)
    ("[^]a]", ["^a]"], ["b", "^", "]"]),
])
def test_name_glob_follows_fnmatch_on_reversed_ranges_and_carets(pattern, matches, misses):
    """The verdict is the same as fnmatch.fnmatchcase"""
    assert [name for name in matches if not _name_glob(pattern, name)] == []
    assert [name for name in misses if _name_glob(pattern, name)] == []


@pytest.mark.parametrize("pattern, rel, exempt", [
    ("[a--c]*.py", "pkg/cat.py", True), ("[!z-a].py", "pkg/a.py", True), ("[z-a]*.py", "pkg/zoo.py", False),
])
def test_reversed_ranges_in_ignore_patterns(tmp_path, monkeypatch, capsys, pattern, rel, exempt):
    """End to end: with reversed ranges in ignore_patterns, every entry point checks as usual and exempts files as fnmatch.fnmatchcase matches them,
    and the CLI reports no internal error"""
    root = _project(tmp_path, {"pyproject.toml": "", rel: "x = 1\n",
                               ".headrace/enforcement.json": json.dumps({"enforcement": {"ignore_patterns": [pattern]}})})
    guard = Headrace(str(root))
    results = [guard.check_file(rel), guard.check_new_code(rel, "x = 1\n"), guard.check_bytes(rel, b"x = 1\n")]
    assert [("exempted from checks by ignore_patterns" in r.summary) for r in results] == [exempt] * 3, [r.summary for r in results]
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "."])
    code = cli.main()
    assert "internal error" not in capsys.readouterr().err
    assert code in (cli.EXIT_OK, cli.EXIT_FAILED)


# ---------- Added at merge: file-name matching in ignore_patterns must not be orders of magnitude slower than fnmatch ----------

def test_name_pattern_with_many_stars_stays_fast_for_nested_files(tmp_path):
    """The file-name branch matches without regular expressions (checkers.base.name_matches), in time proportional to the pattern length times the
    name length. For a pattern with several * in one segment and a long file name it takes under 1 ms; a backtracking regex would take seconds."""
    import time
    from headrace.core import CoreChecker
    checker = CoreChecker.__new__(CoreChecker)
    checker.ignore_patterns = ["*a*a*a*a*a*b"]
    name = "sub/" + "a" * 120 + ".py"
    start = time.perf_counter()
    assert checker._should_ignore(name) is False
    assert time.perf_counter() - start < 0.5
