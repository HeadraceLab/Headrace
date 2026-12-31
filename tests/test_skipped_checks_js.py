"""JS/TS function length: with tree-sitter, functions recognized by the JS/TS rules whose length is known are checked
against size.max_function_lines (the same message as for Python); without tree-sitter, or for a file larger than
HEADRACE_TREE_SITTER_MAX_KB, the check is listed as skipped instead. Upper-case extensions (A.JS) are measured like
lower-case ones. The scan caches record the size limit, so after
it changes the scan's function_lines agree with the check again.

Split out of tests/test_skipped_checks.py (the skipped_checks field, layers, other languages, MCP tools and
the command line); the tests that need the real grammars skip when tree-sitter is not installed."""
import os
import time
from pathlib import Path

import pytest

from headrace import Headrace
from headrace import tree_sitter_parser
from headrace.scanning import ProjectScanning

from test_skipped_checks import (INSTALL_NOTE, INSTALL_BODY_NOTE, NO_LAYERS_NOTE, RULES_WITHOUT_LAYERS,
                                 RULES_WITH_LAYERS, LONG_JS, _project, _FakeTreeSitter, _use_parser)

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a)): unused imports for
# JS/TS, whose methods per class is off by default and says so after the size step's notes (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

TOO_LARGE_NOTE = "function length for JavaScript/TypeScript (file larger than HEADRACE_TREE_SITTER_MAX_KB)"
TOO_LARGE_BODY_NOTE = TOO_LARGE_NOTE.replace("function length for ", "duplicate bodies for ", 1)
LONG_FUNCTION_MESSAGE = "function 'longOne' exceeds 5 lines (8 lines)"


def _function_sizes(result):
    return [(v.line, v.message) for v in result.violations if v.type == "size" and v.message.startswith("function ")]


def _needs_grammar(module):
    pytest.importorskip("tree_sitter")
    pytest.importorskip(module)
    parser = tree_sitter_parser.TreeSitterParser()
    if not parser.is_available():
        pytest.skip("tree-sitter grammars cannot be loaded")


# ---------- JS/TS function length ----------

def test_js_without_tree_sitter_lists_function_length_as_skipped(tmp_path, monkeypatch):
    _use_parser(monkeypatch, _FakeTreeSitter([], supported=False))
    root = _project(tmp_path, files={"src/a.js": LONG_JS})
    guard = Headrace(str(root))
    for result in (guard.check_file("src/a.js"), guard.check_new_code("src/b.js", LONG_JS),
                   guard.check_bytes("src/c.ts", LONG_JS.encode("utf-8"))):
        assert result.skipped_checks == [INSTALL_NOTE, OFF, INSTALL_BODY_NOTE] + [NOT_MADE]
        assert _function_sizes(result) == []


def test_js_with_tree_sitter_reports_long_functions(tmp_path, monkeypatch):
    fake = _FakeTreeSitter([{"name": "longOne", "line": 1, "length": 8}, {"name": "shortOne", "line": 9, "length": 1}])
    _use_parser(monkeypatch, fake)
    root = _project(tmp_path, files={"src/a.js": LONG_JS})
    guard = Headrace(str(root))
    for result in (guard.check_file("src/a.js"), guard.check_new_code("src/b.ts", LONG_JS),
                   guard.check_bytes("src/c.jsx", LONG_JS.encode("utf-8"))):
        assert _function_sizes(result) == [(1, LONG_FUNCTION_MESSAGE)]
        assert result.skipped_checks == [OFF, NOT_MADE]
    violation = [v for v in guard.check_file("src/a.js").violations if v.type == "size"][0]
    assert (violation.severity, violation.file) == ("warning", "src/a.js")
    assert violation.suggestion == (
        "look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason")


def test_js_function_length_counts_only_functions_the_js_rules_recognize(tmp_path, monkeypatch):
    """The same matching as the scanner's function_lines: name and line must both match a recognized function"""
    fake = _FakeTreeSitter([{"name": "longOne", "line": 3, "length": 40}, {"name": "method", "line": 1, "length": 40}])
    _use_parser(monkeypatch, fake)
    root = _project(tmp_path, files={"src/a.js": LONG_JS})
    assert _function_sizes(Headrace(str(root)).check_file("src/a.js")) == []


def test_js_function_length_respects_max_function_lines(tmp_path, monkeypatch):
    _use_parser(monkeypatch, _FakeTreeSitter([{"name": "longOne", "line": 1, "length": 8}]))
    rules = RULES_WITH_LAYERS.replace("max_function_lines: 5", "max_function_lines: 8")
    root = _project(tmp_path, rules=rules, files={"src/a.js": LONG_JS})
    assert _function_sizes(Headrace(str(root)).check_file("src/a.js")) == []


def test_js_file_without_functions_is_not_parsed_and_skips_nothing(tmp_path, monkeypatch):
    fake = _FakeTreeSitter([])
    _use_parser(monkeypatch, fake)
    root = _project(tmp_path, files={"src/a.js": "export const LIMIT = 3;\n"})
    assert Headrace(str(root)).check_file("src/a.js").skipped_checks == [OFF, NOT_MADE]
    assert fake.parsed == []


def test_js_file_larger_than_the_tree_sitter_limit_is_listed_not_misreported(tmp_path, monkeypatch):
    fake = _FakeTreeSitter([{"name": "longOne", "line": 1, "length": 8}])
    _use_parser(monkeypatch, fake)
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    big = LONG_JS + "// padding\n" * 120
    root = _project(tmp_path, files={"src/a.js": big})
    guard = Headrace(str(root))
    for result in (guard.check_file("src/a.js"), guard.check_new_code("src/b.js", big)):
        assert result.skipped_checks == [TOO_LARGE_NOTE, OFF, TOO_LARGE_BODY_NOTE] + [NOT_MADE]
        assert _function_sizes(result) == []
    assert fake.parsed == []


def test_function_length_note_comes_after_the_layer_note(tmp_path, monkeypatch):
    _use_parser(monkeypatch, _FakeTreeSitter([], supported=False))
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"a.js": LONG_JS})
    assert Headrace(str(root)).check_file("a.js").skipped_checks == [NO_LAYERS_NOTE, INSTALL_NOTE, OFF, INSTALL_BODY_NOTE] + [NOT_MADE]


@pytest.mark.parametrize("ext, module", [(".js", "tree_sitter_javascript"), (".ts", "tree_sitter_typescript"),
                                         (".tsx", "tree_sitter_typescript"), (".mjs", "tree_sitter_javascript")])
def test_real_tree_sitter_reports_long_js_ts_functions(tmp_path, ext, module):
    _needs_grammar(module)
    root = _project(tmp_path, files={f"src/a{ext}": LONG_JS})
    guard = Headrace(str(root))
    for result in (guard.check_file(f"src/a{ext}"), guard.check_new_code(f"src/b{ext}", LONG_JS)):
        assert _function_sizes(result) == [(1, LONG_FUNCTION_MESSAGE)]
        assert result.skipped_checks == [OFF, NOT_MADE]


UPPER_CASE_FILES = [("A.JS", "tree_sitter_javascript"), ("b.TS", "tree_sitter_typescript"),
                    ("c.Mjs", "tree_sitter_javascript")]


@pytest.mark.parametrize("name, module", UPPER_CASE_FILES)
def test_real_tree_sitter_measures_files_with_upper_case_extensions(tmp_path, name, module):
    """The grammar is chosen by the lower-case extension, so A.JS is measured like a.js"""
    _needs_grammar(module)
    root = _project(tmp_path, files={f"src/{name}": LONG_JS})
    guard = Headrace(str(root))
    for result in (guard.check_file(f"src/{name}"), guard.check_new_code(f"src/new_{name}", LONG_JS)):
        assert _function_sizes(result) == [(1, LONG_FUNCTION_MESSAGE)]
        assert result.skipped_checks == [OFF, NOT_MADE]
    assert guard.skipped_checks(f"src/new_{name}", LONG_JS) == [OFF, NOT_MADE]


@pytest.mark.parametrize("name", [name for name, _ in UPPER_CASE_FILES])
def test_supports_file_compares_the_extension_in_lower_case(name):
    """Without the grammar libraries: a parser with JavaScript and TypeScript loaded supports A.JS, b.TS and c.Mjs"""
    parser = tree_sitter_parser.TreeSitterParser(use_worker=False)  # this side alone: the worker process reports its own grammars
    parser._parsers = {"javascript": object(), "typescript": object()}
    assert parser.supports_file(f"src/{name}")


class _LowerCaseTreeSitter(_FakeTreeSitter):
    """Like the real parser: supports a file by its lower-case extension, and parse_file picks the grammar from the
    extension as given, so it parses only paths with a lower-case JS/TS extension"""

    SUFFIXES = (".js", ".ts", ".mjs")

    def supports_file(self, file_path):
        return Path(file_path).suffix.lower() in self.SUFFIXES

    def parse_file(self, file_path, content):
        if Path(file_path).suffix not in self.SUFFIXES:
            return None
        return super().parse_file(file_path, content)


@pytest.mark.parametrize("name", [name for name, _ in UPPER_CASE_FILES])
def test_upper_case_extensions_reach_the_parser_in_lower_case(tmp_path, monkeypatch, name):
    fake = _LowerCaseTreeSitter([{"name": "longOne", "line": 1, "length": 8},
                                 {"name": "shortOne", "line": 9, "length": 1}])
    _use_parser(monkeypatch, fake)
    root = _project(tmp_path, files={f"src/{name}": LONG_JS})
    guard = Headrace(str(root))
    for result in (guard.check_file(f"src/{name}"), guard.check_new_code(f"src/new_{name}", LONG_JS)):
        assert _function_sizes(result) == [(1, LONG_FUNCTION_MESSAGE)]
        assert result.skipped_checks == [OFF, NOT_MADE]
    assert fake.parsed and all(Path(path).suffix in _LowerCaseTreeSitter.SUFFIXES for path in fake.parsed)


def test_real_tree_sitter_over_the_size_limit_lists_the_skip(tmp_path, monkeypatch):
    _needs_grammar("tree_sitter_javascript")
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.5")
    big = LONG_JS + "// padding\n" * 60
    root = _project(tmp_path, files={"src/a.js": big})
    result = Headrace(str(root)).check_file("src/a.js")
    assert result.skipped_checks == [TOO_LARGE_NOTE, OFF, TOO_LARGE_BODY_NOTE] + [NOT_MADE]
    assert _function_sizes(result) == []


def _function_lines(project_map, rel):
    return next(entry for entry in project_map["files"] if entry["path"] == rel)["function_lines"]


@pytest.mark.parametrize("mode", ["warm-start", "parallel"])
def test_scan_caches_follow_the_tree_sitter_size_limit(tmp_path, monkeypatch, mode):
    """A file over the limit (4 KB here) has function_lines 0; after raising HEADRACE_TREE_SITTER_MAX_KB, a new scan
    (which reads the cache written under the old limit) measures it, in agreement with check_file"""
    _use_parser(monkeypatch, _FakeTreeSitter([{"name": "longOne", "line": 1, "length": 8}]))
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "4")
    big = LONG_JS + "// padding\n" * 400  # over 4 KB, under 16 KB
    root = _project(tmp_path, files={"src/a.js": big})
    old = time.time() - 3600
    os.utime(root / "src" / "a.js", (old, old))

    def scan():
        if mode == "parallel":
            return ProjectScanning(root, gitignore=None).scan_parallel()
        return Headrace(str(root)).project_map

    assert _function_lines(scan(), "src/a.js") == {"longOne": 0, "shortOne": 0}
    assert _function_lines(scan(), "src/a.js") == {"longOne": 0, "shortOne": 0}
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "16")
    assert _function_lines(scan(), "src/a.js") == {"longOne": 8, "shortOne": 0}
    assert _function_sizes(Headrace(str(root)).check_file("src/a.js")) == [(1, LONG_FUNCTION_MESSAGE)]
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "4")
    assert _function_lines(scan(), "src/a.js") == {"longOne": 0, "shortOne": 0}


def test_declared_function_lengths_entry_reuses_the_scanner_matching(monkeypatch):
    _use_parser(monkeypatch, _FakeTreeSitter([{"name": "a", "line": 1, "length": 3}, {"name": "a", "line": 7, "length": 9},
                                              {"name": "b", "line": 2, "length": 4}], error_lines=[[5, 5]]))
    lengths, reason = tree_sitter_parser.declared_function_lengths("x.js", "code", [("a", 1), ("a", 7), ("c", 5)])
    # c, which the parser has no record of, on a line with an error node, is a function tree-sitter could not read
    # (ruling D11.2, rework RJ5)
    assert reason == tree_sitter_parser.UNREADABLE
    assert lengths == {("a", 1): 3, ("a", 7): 9}
