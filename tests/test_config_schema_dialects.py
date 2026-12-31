"""The schema's patterns mean the same in Python's re, which the loaders and the tests use, and in ECMA-262, the dialect
of JSON Schema patterns that an editor's validator uses (the lead's ruling F7 on the review of AZL-40): no pattern the
generator emits uses a class or an anchor whose set differs between the two (\\s, \\w, \\d, \\b and the like, the
dot, $), a blank is written out as the set the loader strips (str.strip), and each pattern is held to rules check, in
both readings, with values that hold the characters on which the two dialects differ."""
import functools
import re

import pytest

from conformance.key_samples import doc_with, good
from conformance.schema_dialects import ecma_reading, in_ecma, neutral_problems, patterns_of
from conformance.schema_subset import errors
from headrace.config_keys import FAMILIES, ROWS
from headrace.config_schema_kinds import KIND_SCHEMAS
from test_config_schema_probes import _RULE_NAME, _SILENT
from test_config_schema_truth import loader_errors, targets, write_project


def _documents():
    from headrace.config_schema import enforcement_schema, family_schema, rules_schema
    return {"rules": rules_schema(), "enforcement": enforcement_schema(),
            **{f"family {family}": family_schema(family) for family in FAMILIES}}


def test_no_pattern_the_generator_emits_reads_differently_in_python_and_in_ecma_262():
    found = {(name, pattern, problem) for name, schema in _documents().items() for pattern in patterns_of(schema)
             for problem in neutral_problems(pattern)}
    assert sorted(found) == []
    assert sum(len(patterns_of(schema)) for schema in _documents().values()) > 100  # the walk reaches them


@pytest.mark.parametrize("pattern", [r"\S", r"[^,\s]", r"\s*$", r"\w", r"\W", r"\d", r"\D", r"\bx", r"\Bx", r"x\Z",
                                     r"\Ax", r"\p{L}", r"\:", "a.b", "a$", "(?i)a", "(?P<n>a)", "(?<=a)b", "[]a]",
                                     "[^]", "[a[b]", "a]", "a{", "a}", "a{,2}"])
def test_the_check_of_the_dialects_names_each_part_that_reads_differently(pattern):
    assert neutral_problems(pattern)


@pytest.mark.parametrize("pattern", [r"\.", r"\$", "[.$]", r"[^\x00-\x7f]", r"[\t-\r\u2028]", r"[a\-z]", r"\\",
                                     r"(?:a|b)", r"(?=a)", r"(?!a)", r"a{2}", r"a{1,}", r"a{1,3}", r"^\{\{", "[^{}]",
                                     r"\n|[^\n]", r"[/\\]"])
def test_the_check_of_the_dialects_takes_what_reads_alike(pattern):
    assert neutral_problems(pattern) == []


@pytest.mark.parametrize("pattern, text, python, ecma", [
    (r"^\s$", "\x85", True, False), (r"^\s$", "\x1c", True, False), (r"^\s$", "\ufeff", False, True),
    (r"^\s$", "\xa0", True, True), (r"^\S$", "\ufeff", True, False), (r"^[^,\s]$", "\x85", False, True),
    (r"^[\s\S]$", "\x85", True, True), (r"^[^a\S]$", "\ufeff", False, True), (r"^.$", "\u2028", True, False),
    (r"^.$", "\r", True, False), (r"^a$", "a\n", True, False), (r"^\d$", "\u0663", True, False),
    (r"^\w$", "\xe9", True, False),
])
def test_the_reading_of_ecma_262_is_its_own_where_the_dialects_differ(pattern, text, python, ecma):
    """The facts of ECMA-262 (with the u flag) the tests read patterns by, each against Python's re"""
    assert (re.search(pattern, text) is not None, re.search(ecma_reading(pattern), text) is not None) == (python, ecma)


def test_the_blank_of_the_patterns_is_what_str_strip_removes():
    from headrace.config_schema_kinds import BLANK
    blank = re.compile(f"[{BLANK}]")
    assert neutral_problems(f"[{BLANK}]") == [] and neutral_problems(f"[^{BLANK}]") == []
    assert [code for code in range(0x110000) if (blank.fullmatch(chr(code)) is None) != bool(chr(code).strip())] == []


# The characters on which the dialects differ (U+001C to U+001F and U+0085 are blanks to Python and str.strip only,
# U+FEFF to ECMA-262 only), and two blanks of both that are no ASCII (the review's cells)
DIFFER = {"U+001C": "\x1c", "U+0085": "\x85", "U+FEFF": "\ufeff", "U+00A0": "\xa0", "U+2028": "\u2028"}
# Where the character goes in each string of the key's good sample; and a sample that ends in a line feed ($ of Python)
PLACES = {"alone": lambda text, char: char, "around": lambda text, char: char + text + char,
          "inside": lambda text, char: text[:1] + char + text[1:]}
# The rows whose blanks the loader reads otherwise than the other keys of their kind (test_config_schema_probes.py)
# _BLANKS_TAKEN counts the rows whose blanks the loader reads otherwise than the schema, each held as a strict expected
# failure; an entry is added only by the lead, with a reason, seen by an independent look (L2).
_BLANKS_TAKEN = {"enforcement.rules[].name": _RULE_NAME, "enforcement.ignore_patterns": _SILENT}
# The rows whose value must name something the rules file defines, which no pattern can check: a value that is no
# longer the good sample once stripped names nothing, and the loader skips the entry (an allowance whose to names no
# layer is skipped, the first such message of a load listing the layers: the lead's design of 2026-11-28,
# design-rules-forms section 1, as repair line R-E changed it; the designer's answer 39 does not speak of the listing)
# _REFERENCES counts the rows whose value names something no pattern can check, each held as a strict expected failure;
# an entry is added only by the lead, with a reason, seen by an independent look (L2).
_REFERENCES = {"layers[].allowed_dependencies[].to": "to names a layer of the rules file, which a pattern cannot check"}


def _placed(value, place):
    if isinstance(value, list):
        return [_placed(item, place) for item in value]
    return place(value) if isinstance(value, str) else value


def _pattern_rows():
    return [key for key in ROWS if key.kind != "family rules"
            and patterns_of(KIND_SCHEMAS[key.kind](key, None, lambda family: {}))]


def _cells():
    for key in _pattern_rows():
        for file, _ in targets(key):
            values = [(f"{name}-{where}", _placed(good(key.path), lambda text, c=char, p=place: p(text, c)))
                      for name, char in DIFFER.items() for where, place in PLACES.items()]
            values.append(("line-feed-end", _placed(good(key.path), lambda text: text + "\n")))
            for label, value in values:
                reason = _BLANKS_TAKEN.get(key.path) if label.endswith("alone") and label[:6] != "U+FEFF" else None
                if key.path in _REFERENCES and value.strip() not in ("", good(key.path)):
                    reason = _REFERENCES[key.path]
                marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
                yield pytest.param(key.path, file, value, id=f"{file}-{key.path}-{label}", marks=marks)


@functools.lru_cache(maxsize=None)
def _schemas(file):
    """The schema of the file (a rules file, enforcement.json, a family file) and the same read as ECMA-262 reads it"""
    schema = dict(targets(next(key for key in _pattern_rows() if file in dict(targets(key)))))[file]
    return schema, in_ecma(schema)


def _readings(path, value, file):
    doc = doc_with(path, value)
    schema, ecma_schema = _schemas(file)
    return bool(errors(schema, doc)), bool(errors(ecma_schema, doc)), doc


@pytest.mark.parametrize("path, file, value", [pytest.param(*cell.values, id=cell.id) for cell in _cells()])
def test_python_and_ecma_262_read_each_pattern_alike(path, file, value):
    python, ecma, _ = _readings(path, value, file)
    assert python == ecma


# What only the loader can refuse, since the schema judges one value and the rule reads another key: a forbidden name
# that names no layer of the file (design K1, C03-1); the schema may take more than the loader, never less (N-45). And a
# root that is not there, which the loader asks of the disk (row C07-5)
_LOADER_ONLY = {"layers[].forbidden_dependencies", "import_roots"}


def _loader_only(path, value) -> bool:
    """Whether the loader alone refuses value of path by a rule the schema says in words only
    (config_schema_kinds.LOADER_ONLY): the keys of _LOADER_ONLY, and a baseline path holding a NUL, which is no path,
    or a format character, which is no part of a name (design K1, line A2, C05b-18 and N-45; the lead's ruling on
    k1a2-3)"""
    import unicodedata
    from headrace.config_keys import row
    return path in _LOADER_ONLY or (row(path).kind == "baseline path" and isinstance(value, str)
                                    and any(char == "\0" or unicodedata.category(char) == "Cf" for char in value))


@pytest.mark.parametrize("path, file, value", list(_cells()))
def test_each_pattern_refuses_what_rules_check_refuses_in_both_readings(path, file, value, tmp_path):
    python, ecma, doc = _readings(path, value, file)
    found = loader_errors(write_project(tmp_path, {file: doc}))
    if _loader_only(path, value) and found and python == ecma:
        return
    assert (python, ecma) == (bool(found), bool(found)), found


def test_every_kind_with_a_pattern_has_cells():
    kinds = {key.kind for key in _pattern_rows()}
    assert kinds == {"text", "layer pattern", "layer names", "packages", "style", "glob", "test patterns", "globs",
                     "checks", "names", "language names", "project path", "extensions", "globs with exclusions",
                     "baseline path",  # baseline.file: inside the project, outside .git, a .json name (R-B)
                     "source name",  # the name of a second opinion (answer 40)
                     "level or kinds",  # the project's own keys beside the kinds of size.severity (unknown-keys)
                     "import roots", "first names"}  # row C07-5
