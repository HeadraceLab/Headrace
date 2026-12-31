"""The version ranges of the tree-sitter extra (the designer's note v2; the lead's decision L4).

Every requirement of the `tree-sitter` extra in pyproject.toml names a range: a lower bound, the version the test
matrix's tree-sitter lane installs, and an upper bound below the next version where the package's interface (the
grammar ABI or the Python API) may change: `<next-minor` for a 0.x package (0.23.4 -> <0.24), `<next-major` for a
package at 1.0 or later (1.0.3 -> <2). A grammar that fails to load drops its files to the regex path without a
failure, so a breaking release must not reach an installation unannounced. The matrix script installs the same list,
and the versions installed in the running interpreter, when the extra is there, lie inside the ranges.

Named in EXCEPTIONS, three packages. `tree-sitter` itself spans two tested minor versions, from 0.25 to below 0.27 (the
program states the ABI-15 fact "tree-sitter 0.25 or newer", and the matrix ran under 0.25 before 0.26.1 was
installed). `tree-sitter-swift` is held at its tested patch, 0.7.4: a newer patch, 0.7.6, reads some Swift sources
otherwise, and every recorded reading and every Swift test was made with 0.7.4 (seen on 2026-12-28 in the matrix's
Linux tree-sitter lane, which installs fresh). `tree-sitter-kotlin` is held at its tested patch, 1.1.0: 1.2.0 was
published on 2026-12-29, and every recorded reading and the comparison on the reference repositories were made with
1.1.0. With 1.2.0, in the Linux tree-sitter lane on 2026-12-30, the whole suite passed but this file's comparison with
the floor; the reference repositories have not been compared under it. The installed version of each of the two held
grammars is compared with its floor as any other's is.
"""
import re
import sys
from pathlib import Path

import pytest

import _changelog

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - 3.10 uses tomli
    tomllib = pytest.importorskip("tomli")

ROOT = Path(__file__).resolve().parents[1]
# A package whose range departs from the rule: name -> (lower bound, upper bound, reason)
EXCEPTIONS = {"tree-sitter": ((0, 25), (0, 27), "two tested minor versions, 0.25 and 0.26"),
              "tree-sitter-swift": ((0, 7, 4), (0, 7, 5), "a newer patch reads some Swift sources otherwise"),
              "tree-sitter-kotlin": ((1, 1, 0), (1, 1, 1),
                                     "the reference repositories have not been compared under a newer version")}
# The exception whose floor is the older of two tested minors, and so not the version installed
TWO_MINORS = "tree-sitter"
REQUIREMENT = re.compile(r"(?P<name>tree-sitter[a-z0-9-]*)>=(?P<low>\d+(?:\.\d+)*),<(?P<high>\d+(?:\.\d+)*)")


def _extra():
    with open(ROOT / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["optional-dependencies"]["tree-sitter"]


def _release(text):
    """The release numbers of a version (a suffix such as rc1 or .post1 after them is left out)"""
    return tuple(int(part) for part in re.match(r"\d+(?:\.\d+)*", text).group(0).split("."))


def _expected_upper(low):
    return (0, low[1] + 1) if low[0] == 0 else (low[0] + 1,)


def _ranges():
    ranges = {}
    for requirement in _extra():
        match = REQUIREMENT.fullmatch(requirement)
        assert match, f"{requirement!r} is not of the form name>=low,<high"
        ranges[match.group("name")] = (_release(match.group("low")), _release(match.group("high")))
    return ranges


def test_every_requirement_of_the_extra_has_both_bounds():
    requirements = _extra()
    assert len(requirements) == 11
    assert all(r.startswith("tree-sitter") for r in requirements)
    assert len(_ranges()) == len(requirements)


@pytest.mark.parametrize("name", sorted(_ranges()))
def test_the_upper_bound_follows_the_rule(name):
    low, high = _ranges()[name]
    if name in EXCEPTIONS:
        assert (low, high) == EXCEPTIONS[name][:2], f"{name}: the range its exception names"
        if name == TWO_MINORS:
            assert high == (0, low[1] + 2), "the exception spans exactly two minor versions"
        else:
            assert high == (*low[:-1], low[-1] + 1), "the exception holds the package at its tested patch"
        return
    assert len(low) >= 2, f"{name}: the lower bound names at least a minor version"
    assert high == _expected_upper(low), (
        f"{name}: the upper bound is the next minor for a 0.x package and the next major from 1.0 on")


def test_the_rule_on_examples():
    assert _expected_upper((0, 23, 4)) == (0, 24)
    assert _expected_upper((0, 7, 4)) == (0, 8)
    assert _expected_upper((1, 1, 0)) == (2,)
    assert _expected_upper((2, 0)) == (3,)


def test_the_exceptions_are_requirements_of_the_extra():
    assert set(EXCEPTIONS) <= set(_ranges())
    assert set(EXCEPTIONS) == {"tree-sitter", "tree-sitter-swift", "tree-sitter-kotlin"}


def test_the_matrix_installs_the_same_requirements():
    script = (ROOT / "scripts" / "test-matrix.sh").read_text(encoding="utf-8")
    start = script.index("TS_DEPS=(")
    deps = [item.strip('"') for item in script[start + len("TS_DEPS=("):script.index(")", start)].split()]
    assert deps == _extra()


@pytest.mark.parametrize("name", sorted(_ranges()))
def test_the_installed_version_lies_in_the_range(name):
    """The installed version lies in the range and is the floor itself: the floor is the tested patch (only the floor
    of `tree-sitter` itself is not compared: it is the older tested minor)"""
    pytest.importorskip("tree_sitter")  # the extra is absent: the kind "tree-sitter" of docs/TESTING.md's skips
    from importlib import metadata
    try:
        installed = metadata.version(name)
    except metadata.PackageNotFoundError:
        pytest.skip(f"{name} is not installed (a partial installation of the extra)")
    low, high = _ranges()[name]
    version = _release(installed)
    assert low <= version and version[:len(high)] < high, f"{name} {installed} lies outside >={low},<{high}"
    if name != TWO_MINORS:
        assert version == low, f"{name}: the floor {low} is not the tested version {installed}"


# ---------- the documents state the same ranges ----------

NAMED = re.compile(r"`(tree-sitter[a-z0-9-]*>=[^`]+)`")


def _dated_ranges_line():
    """The line of 0.1.3 that gave every package its range; a dated section stays as its tag shipped it
    (tests/test_changelog_dated_sections.py)"""
    return _changelog.entry("Every package of the `tree-sitter` extra has a version range", "internal 0.1.3")


def _by_package(named):
    """package -> its requirement; the first named wins, as the newest section stands first in the file"""
    return {REQUIREMENT.fullmatch(requirement).group("name"): requirement for requirement in reversed(named)}


def test_the_changelog_names_exactly_the_requirements_of_the_extra():
    """The ranges 0.1.3 gave, each replaced by the one a section above it says it became"""
    since = _by_package(NAMED.findall(_changelog.since("internal 0.1.3")))
    dated = NAMED.findall(_dated_ranges_line())
    assert len(dated) == len(_by_package(dated)), dated  # each package once
    ranges = {**_by_package(dated), **since}
    assert sorted(ranges.values()) == sorted(_extra())


TWO_MINORS_WORDS = "it spans two tested minor versions, from 0.25 to below 0.27"
# The exceptions in the words of the GUIDE and of the comment in pyproject.toml; the GUIDE names no patch version
README_WORDS = ("with three exceptions: `tree-sitter` itself spans two tested minor versions, from 0.25 to below 0.27; "
                "`tree-sitter-swift` is held at the version the tests run with, because a newer version of that grammar "
                "reads some Swift sources otherwise; and `tree-sitter-kotlin` is held at the version the tests run with, "
                "because the results on the reference repositories have not been compared under a newer version of that "
                "grammar")
PYPROJECT_WORDS = ("Three exceptions: `tree-sitter` itself spans two tested minor versions, from 0.25 to below 0.27; "
                   "`tree-sitter-swift` is held at its tested patch, 0.7.4, below 0.7.5")
PYPROJECT_KOTLIN_WORDS = "`tree-sitter-kotlin` is held at its tested patch, 1.1.0, below 1.1.1"


def _bound(name, which):
    return ".".join(map(str, EXCEPTIONS[name][which]))


def test_the_words_of_the_exceptions_name_their_bounds():
    spans = f"from {_bound('tree-sitter', 0)} to below {_bound('tree-sitter', 1)}"
    assert spans in TWO_MINORS_WORDS and spans in README_WORDS and spans in PYPROJECT_WORDS
    assert f"{_bound('tree-sitter-swift', 0)}, below {_bound('tree-sitter-swift', 1)}" in PYPROJECT_WORDS
    assert f"{_bound('tree-sitter-kotlin', 0)}, below {_bound('tree-sitter-kotlin', 1)}" in PYPROJECT_KOTLIN_WORDS
    for name in EXCEPTIONS:
        assert f"`{name}`" in README_WORDS and f"`{name}`" in PYPROJECT_WORDS + PYPROJECT_KOTLIN_WORDS


def test_the_readme_states_the_exceptions_and_no_patch_version():
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    sentences = [s for s in readme.split(". ") if "Each package of the extra has a version range" in s]
    assert len(sentences) == 1, sentences
    assert README_WORDS in sentences[0]
    assert not re.search(r"\b\d+\.\d+\.\d+\b", sentences[0])


def test_pyproject_states_the_exceptions_with_their_bounds():
    comment = (ROOT / "pyproject.toml").read_text(encoding="utf-8").replace("\n# ", " ")
    assert PYPROJECT_WORDS in comment and PYPROJECT_KOTLIN_WORDS in comment


@pytest.mark.parametrize("name, reason", [
    ("tree-sitter-swift", "reads some Swift sources otherwise"),
    ("tree-sitter-kotlin", "the results on the reference repositories have not been compared under it")])
def test_the_changelog_states_each_held_grammar_where_it_was_held(name, reason):
    """0.1.3 had one exception and keeps its words; the held grammars stand above it, each with its reason"""
    assert f"`tree-sitter` itself is the one exception: {TWO_MINORS_WORDS}" in _dated_ranges_line()
    entries = [item for item in _changelog.entries(_changelog.since("internal 0.1.3", "Changed"))
               if item.startswith(f"- The `tree-sitter` extra holds {name} at ")]
    assert len(entries) == 1, entries
    assert "a named exception to the rule of the ranges" in entries[0]
    assert reason in entries[0]
