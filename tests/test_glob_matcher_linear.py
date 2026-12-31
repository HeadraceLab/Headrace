"""Path globs and name patterns are matched without regular expressions, in time proportional to the length of the
pattern times the length of the name.

- A component with many * (for example '*a*a*a*a*a*[z-a]') against a 200-character name returns within 0.05 seconds,
  with the verdict of fnmatch.fnmatchcase (3.10 and later), through every entry point: glob_match (path globs and the
  path branch of ignore_patterns), name_glob_match, name_matches (the file-name branch of ignore_patterns,
  naming.ignore, duplication.ignore, and test_presence.patterns without /), CoreChecker._should_ignore and
  NamingChecker._ignored. Each timing runs in a child process with a time limit, so a slow matcher fails the test
  instead of stalling the run.
- Name matching does not depend on the interpreter's fnmatch, so every supported version gives the same verdict.
- Differential tests: thousands of random patterns and names, compared one by one with fnmatch.fnmatchcase (names
  without /, which fnmatch matches across), and random multi-component globs compared with a reference that applies
  fnmatch per component and lets ** stand for zero or more components.
"""

import fnmatch
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from headrace.checkers import base as base_module
from headrace.checkers.base import glob_match, name_glob_match, name_matches
from headrace.checkers.naming import NamingChecker
from headrace.core import CoreChecker

SRC = Path(base_module.__file__).resolve().parents[2]

LONG_NAME = "a" * 200
# Each of these takes the hand-rolled regex seconds to hours on a 200-character name
MANY_STARS = ["*a*a*a*a*a*[z-a]", "*a*a*a*a*a*b", "*a*a*a*a*a*b*a", "*a*a*a*a*a*a*a*a*a*a*[!a]", "*a*a*a*a*a*a"]

ENTRY_POINTS = {
    "name_glob_match": "base.name_glob_match(pattern, name)",
    "name_matches": "base.name_matches(pattern, name)",
    "glob_match_root_file": "base.glob_match(pattern, name)",
    "glob_match_in_directory": "base.glob_match('src/' + pattern, 'src/' + name)",
    "should_ignore": "CoreChecker(Path('.'), 'python', {'layers': []}, ignore_patterns=[pattern], gitignore=None)._should_ignore(name)",
    "naming_ignore": "NamingChecker({'ignore': [pattern]}, 'python')._ignored(name)",
}

CHILD = """
import json, sys, time
from pathlib import Path
from headrace.checkers import base
from headrace.checkers.naming import NamingChecker
from headrace.core import CoreChecker
pattern, name = sys.argv[1], sys.argv[2]
start = time.perf_counter()
result = {expression}
print(json.dumps({{"elapsed": time.perf_counter() - start, "result": bool(result)}}))
"""


def _timed_in_child(expression, pattern, name, limit=10):
    """(seconds, verdict) of the expression, run in a child process; None when it does not finish within limit seconds"""
    env = {"PYTHONPATH": str(SRC), "PATH": "/usr/bin:/bin"}
    try:
        done = subprocess.run([sys.executable, "-c", CHILD.format(expression=expression), pattern, name], env=env,
                              capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired:
        return None
    assert done.returncode == 0, done.stderr
    data = json.loads(done.stdout.strip().splitlines()[-1])
    return data["elapsed"], data["result"]


@pytest.mark.parametrize("entry", sorted(ENTRY_POINTS))
@pytest.mark.parametrize("pattern", MANY_STARS)
def test_many_stars_against_a_long_name_return_quickly(entry, pattern):
    outcome = _timed_in_child(ENTRY_POINTS[entry], pattern, LONG_NAME)
    assert outcome is not None, f"{entry}({pattern!r}) did not finish within the time limit"
    elapsed, verdict = outcome
    assert verdict is fnmatch.fnmatchcase(LONG_NAME, pattern), (entry, pattern)
    assert elapsed < 0.05, (entry, pattern, elapsed)


def test_name_matching_does_not_call_the_interpreters_fnmatch(monkeypatch):
    """The file-name branch of ignore_patterns, naming.ignore and duplication.ignore give the verdict of fnmatch from
    3.10 on without calling fnmatch, so the result is the same on every supported version"""
    def refuse(*_args, **_kwargs):
        raise AssertionError("fnmatch was called")

    monkeypatch.setattr(fnmatch, "fnmatchcase", refuse)
    monkeypatch.setattr(fnmatch, "fnmatch", refuse)
    assert name_matches("[a--c]*.py", "cat.py") is True
    assert name_matches("[z-a]*.py", "zoo.py") is False
    assert NamingChecker({"ignore": ["get*"]}, "python")._ignored("getX") is True
    assert CoreChecker(Path("."), "python", {"layers": []}, ignore_patterns=["*_pb2.py"], gitignore=None)._should_ignore("p/x_pb2.py")


# ---------- Differential tests against fnmatch.fnmatchcase ----------

# \u4e2d is a CJK character outside Latin-1, so ranges such as [\u00e9-\u4e2d] cross into the CJK block.
# Names never hold / here: fnmatch has no notion of components, whereas no wildcard of Headrace matches /
NAME_PATTERN_CHARS = "ab-z!^]\\[[*?*é\u4e2d"
NAME_CHARS = "ab-z!^]\\[é\u4e2d"


def _random_words(rng, chars, count, low, high):
    return ["".join(rng.choice(chars) for _ in range(rng.randint(low, high))) for _ in range(count)]


def _names(rng, chars):
    short = [""] + list(chars) + [a + b for a in chars for b in chars]
    return short + _random_words(rng, chars, 120, 3, 12)


@pytest.mark.parametrize("seed", range(3))
def test_name_matching_agrees_with_fnmatchcase(seed):
    rng = random.Random(20261102 + seed)
    patterns = _random_words(rng, NAME_PATTERN_CHARS, 1000, 1, 9)
    names = _names(rng, NAME_CHARS)
    compared = matched = 0
    for pattern in patterns:
        for name in names + [pattern]:
            want = fnmatch.fnmatchcase(name, pattern)
            assert name_glob_match(pattern, name) is want, (pattern, name, want)
            assert name_matches(pattern, name) is want, (pattern, name, want)
            compared += 1
            matched += want
    assert compared > 200000 and matched > 2000, (compared, matched)


# Path components: no / or \ (both separate components), no . (normalization would fold . and ..), no space (the
# pattern is stripped), no ^ ([^...] is negation in path globs, unlike fnmatch; covered in test_code_fixes_checkers)
SEGMENT_PATTERN_CHARS = "ab-z!][[*?*é\u4e2d"
SEGMENT_CHARS = "ab-z!][é\u4e2d"


@pytest.mark.parametrize("seed", range(2))
def test_path_component_matching_agrees_with_fnmatchcase(seed):
    rng = random.Random(4200 + seed)
    patterns = _random_words(rng, SEGMENT_PATTERN_CHARS, 1000, 1, 9)
    names = [name for name in _names(rng, SEGMENT_CHARS) if name]
    compared = matched = 0
    for pattern in patterns:
        for name in names + [pattern]:
            want = fnmatch.fnmatchcase(name, pattern)
            assert glob_match("p/" + pattern, "p/" + name) is want, (pattern, name, want)
            compared += 1
            matched += want
    assert compared > 100000 and matched > 1000, (compared, matched)


# fnmatch reads the negation sign once reversed ranges are gone: in '[b-a!c]' the reversed b-a is dropped together with
# its ends, which leaves the negated set [!c]. Random patterns rarely take this shape, so it is pinned here.
NEGATION_AFTER_REVERSED_RANGE = ["[b-a!c]", "[b-a!]", "[z-a!a-c]", "[]-!!]", "[b-a!c-e]", "[]-!z-a]", "x[b-a!c]*"]


@pytest.mark.parametrize("pattern", NEGATION_AFTER_REVERSED_RANGE)
def test_negation_sign_after_a_reversed_range_follows_fnmatch(pattern):
    names = ["x", "c", "!", "a", "b", "d", "-", "]", "xc", "xx", "xd", "xcc"]
    verdicts = {name: fnmatch.fnmatchcase(name, pattern) for name in names}
    assert any(verdicts.values()) and not all(verdicts.values()) or pattern == "[]-!z-a]", verdicts
    for name, want in verdicts.items():
        assert name_matches(pattern, name) is want, (pattern, name, want)
        assert glob_match("p/" + pattern, "p/" + name) is want, (pattern, name, want)


def _reference(segments, components):
    """Path glob reference: fnmatch per component; ** stands for zero or more components"""
    if not segments:
        return not components
    head, rest = segments[0], segments[1:]
    if head == "**":
        return _reference(rest, components) or bool(components) and _reference(segments, components[1:])
    return bool(components) and fnmatch.fnmatchcase(components[0], head) and _reference(rest, components[1:])


def _reference_glob(pattern, path):
    if not any(ch in pattern for ch in "*?["):
        return path == pattern or path.startswith(pattern + "/")
    return _reference(pattern.split("/"), path.split("/"))


GLOB_SEGMENTS = ["**", "**", "*", "a*", "*b", "?", "?b", "[ab]", "[!a]*", "a", "b", "ab", "*a*", "[a-c]?", "x"]
PATH_COMPONENTS = ["a", "b", "ab", "ba", "x", "abc", "bb"]


@pytest.mark.parametrize("seed", range(3))
def test_multi_component_globs_agree_with_reference(seed):
    rng = random.Random(77 + seed)
    patterns = ["/".join(rng.choice(GLOB_SEGMENTS) for _ in range(rng.randint(1, 5))) for _ in range(400)]
    patterns += ["/".join(rng.choice(["a", "b", "ab", "x"]) for _ in range(rng.randint(1, 3))) for _ in range(40)]
    paths = ["/".join(rng.choice(PATH_COMPONENTS) for _ in range(rng.randint(1, 6))) for _ in range(300)]
    compared = matched = 0
    for pattern in patterns:
        for path in paths:
            want = _reference_glob(pattern, path)
            assert glob_match(pattern, path) is want, (pattern, path, want)
            compared += 1
            matched += want
    assert compared > 100000 and matched > 3000, (compared, matched)
