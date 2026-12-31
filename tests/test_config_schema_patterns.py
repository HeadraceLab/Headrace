"""Two patterns of the schema against the loader's own functions, over every string of a small alphabet (AZL-40, the
leftovers (a) and (d) of the review of the schema): the kind packages (forbidden_packages) and the kind project path
(layers[].allowed_dependencies[].from, and the part of baseline.file a path inside the project is), and the kind
baseline path (baseline.file: the line R-B of 2026-12-12). The probes of tests/test_config_schema_probes.py hold single cells through rules check; here the
pattern and the function that judges the value are compared directly, so that a blank or a separator in any place of
a short value is tried. Each pattern is read as Python's re reads it and as ECMA-262 does (the dialect of JSON Schema
patterns, conformance.schema_dialects), over characters on which the two differ (the lead's ruling F7)."""
import functools
from itertools import product

import pytest

from conformance.schema_dialects import in_ecma
from conformance.schema_subset import errors
from headrace.config_keys import ROWS
from headrace.config_schema_kinds import KIND_SCHEMAS

# Z a name, the PHP and Rust separators, a no-break space and a line separator (blanks to str.strip that are no ASCII),
# U+0085 (a blank to str.strip and Python's \s, not to ECMA-262's) and U+FEFF (the reverse), a space, a dot, a comma
PACKAGE_ALPHABET = "Z\\\u00a0\u2028\x85\ufeff .:,"
# a name, the separators, a dot, a drive letter with its colon, a space, a line break, U+0085 and U+FEFF
PATH_ALPHABET = "a./\\C: \n\x85\ufeff"


@functools.lru_cache(maxsize=None)
def _schemas(kind):
    """The schema of the kind, and the same with its patterns read as ECMA-262 reads them"""
    schema = KIND_SCHEMAS[kind](next(key for key in ROWS if key.kind == kind), None)
    return schema, in_ecma(schema)


def _refused(kind, value) -> bool:
    """Whether the kind's schema refuses value, read in Python and read in ECMA-262 alike (an AssertionError when the
    two readings differ)"""
    schema, ecma_schema = _schemas(kind)
    python, ecma = bool(errors(schema, value)), bool(errors(ecma_schema, value))
    assert python == ecma, (value, python, ecma)
    return python


def _strings(alphabet, longest):
    return ("".join(chars) for size in range(longest + 1) for chars in product(alphabet, repeat=size))


def _loader_refuses_packages(value) -> bool:
    from headrace.config_enforcement import normalize_forbidden_packages
    said = []
    normalize_forbidden_packages(value, "", said.append)
    return bool(said)


@pytest.mark.parametrize("form", ["a list of one item", "one string"])
def test_the_packages_pattern_refuses_exactly_what_the_loader_refuses(form):
    """A blank is what str.strip takes from the ends of an item, a no-break space and a line separator among them: the
    loader strips an item before it reads the name, so Z, a backslash and a no-break space is the name Z\\ and refused,
    while a PHP name holds such a character between its ends (review of the schema, second look, point 2)"""
    differ = [text for text in _strings(PACKAGE_ALPHABET, 5)
              for value in [[text] if form.startswith("a list") else text]
              if _refused("packages", value) != _loader_refuses_packages(value)]
    assert differ == []


@pytest.mark.parametrize("value, refused", [(["Z\\\u00a0"], True), (["Z\\\u2028"], True), ("a\\\u00a0, b", True),
                                             (["\u00a0\\\u00a0x"], True), (["\u00a0Z\\Z\u2028"], False),
                                             (["Z\\\u00a0Z"], False), (["\\\u00a0Z\\Z"], False)])
def test_a_blank_that_is_no_ascii_at_the_end_of_a_package_is_stripped_and_inside_a_php_name_kept(value, refused):
    assert _refused("packages", value) is refused
    assert _loader_refuses_packages(value) is refused


def _loader_refuses_path(text) -> bool:
    """The loader's reading of a path inside the project: baseline.inside_project, the first rule baseline.baseline_path
    applies (the kind project path is that rule alone)"""
    from headrace.baseline import inside_project
    return inside_project(text) is None


def _needs_counting(text) -> bool:
    """Whether a .. follows a named part: only counting the parts says where such a path ends"""
    import re
    parts = [part for part in re.split(r"[/\\]+", text) if part not in ("", ".")]
    named = next((index for index, part in enumerate(parts) if part != ".."), len(parts))
    return ".." in parts[named:]


def test_the_project_path_pattern_refuses_what_the_loader_refuses_but_a_path_that_needs_counting():
    """An absolute path, the project itself, a path that begins with .. and a drive letter are refused by the pattern
    as by baseline.baseline_setting, behind any ./ at the start; the pattern never refuses what the loader takes, and
    takes what the loader refuses only where a .. follows a named part (a/../../x)"""
    wrong = []
    for text in _strings(PATH_ALPHABET, 5):
        by_schema, by_loader = _refused("project path", text), _loader_refuses_path(text)
        if by_schema != by_loader and not (by_loader and _needs_counting(text)):
            wrong.append((text, by_schema, by_loader))
    assert wrong == []


@pytest.mark.parametrize("text", ["/abs.json", ".", "C:\\x.json", "../x.json", "..", "./", "./../x.json", ".\\C:x",
                                  "\\abs.json", " "])
def test_the_project_path_pattern_refuses_the_cells_of_the_review(text):
    assert _refused("project path", text) and _loader_refuses_path(text)


@pytest.mark.parametrize("text", [".headrace/baseline.json", "a/../x.json", "..x", ".x", "C/x", "./x", "ab:x", ".\n", "c:/../a"])
def test_the_project_path_pattern_takes_a_path_inside_the_project(text):
    assert not _refused("project path", text) and not _loader_refuses_path(text)


def _loader_refuses_baseline(text) -> bool:
    from headrace import baseline
    decide = getattr(baseline, "baseline_path", None)
    assert decide is not None, "baseline.baseline_path decides where the baseline file may be"
    return decide({"file": text})[1] is not None


# The rule's own names (the lead's ruling 1 of 2026-12-12), each both ways: the pattern of the kind baseline path and
# baseline.baseline_path, the one place that decides, agree on every name of the list
BASELINE_NAMES = {
    ".headrace/baseline.json": False, "debt/known.json": False, "kept/BASE.JSON": False, "a.Json": False,
    ".json": False, "x.json/": False, "x.json/.": False, ".\\debt\\known.json": False, "a/.gitx/k.json": False,
    "a/x.git/k.json": False, ".github/k.json": False, "git/k.json": False, "a/git~2/k.json": False,
    ".git/hooks/post-commit": True, ".git/config": True, ".git/k.json": True, ".GIT/k.json": True,
    "a/.Git/b/k.json": True, "sub/.git/hooks/k.json": True, "git~1/k.json": True, "a/GIT~1/k.json": True,
    ".git./k.json": True, ".git /k.json": True, ".git": True, "a\\.git\\k.json": True,
    "src/app.py": True, "Makefile": True, ".githooks/pre-commit": True, "known.jso": True, "known.json.sh": True,
    "x.json/..": True, "x.json ": True, "x.j\u017fon": True, "../x.json": True, "/abs.json": True, "C:\\x.json": True,
    # a Git directory deeper than the second part (the look of 2026-12-17, L2)
    "a/b/.git/k.json": True, "a/b/git~1/k.json": True, "a/b/c/.GIT./k.json": True,
    # Headrace's own enforcement file (the lead's ruling on the look's M1, 2026-12-17), and names beside it
    ".headrace/enforcement.json": True, "./.HEADRACE/Enforcement.JSON": True, ".headrace. /enforcement.json": True,
    ".headrace//./enforcement.json/": True, ".headrace\\enforcement.json": True,
    ".headrace/enforcement2.json": False, "sub/.headrace/enforcement.json": False, "enforcement.json": False,
    ".headrace/x/enforcement.json": False, ".headracex/enforcement.json": False,
}


@pytest.mark.parametrize("text, refused", sorted(BASELINE_NAMES.items()))
def test_the_baseline_path_pattern_and_baseline_path_agree_on_the_rule_s_names(text, refused):
    assert "baseline path" in KIND_SCHEMAS
    assert _loader_refuses_baseline(text) is refused
    assert _refused("baseline path", text) is refused


# The alphabet of the baseline path: the names of the rule's two parts, a separator of each kind, a dot, a blank and
# a format character (which baseline_path drops from a name before it compares it, as safe_io._component_key does)
BASELINE_ALPHABET = ["a", ".", "/", "\\", ".git", "git~1", ".json", " ", "\ufeff"]


def _baseline_strings(longest):
    return ("".join(parts) for size in range(1, longest + 1) for parts in product(BASELINE_ALPHABET, repeat=size))


def test_the_baseline_path_pattern_refuses_what_baseline_path_refuses_but_where_a_pattern_cannot_tell():
    """Over every string of up to four parts of the alphabet: the pattern refuses what baseline_path refuses and takes
    what it takes, but where a .. follows a named part (a/../x needs counting) and where a format character stands in
    a name (baseline_path drops it; a pattern does not), the two cases config_schema_kinds._baseline_path names"""
    assert "baseline path" in KIND_SCHEMAS
    wrong = []
    for text in _baseline_strings(4):
        by_schema, by_loader = _refused("baseline path", text), _loader_refuses_baseline(text)
        if by_schema != by_loader and not _needs_counting(text) and "\ufeff" not in text:
            wrong.append((text, by_schema, by_loader))
    assert wrong == []
