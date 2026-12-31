"""Go function length, and the Go entries of the scan results.

- The scan takes the functions, types and imports of a Go file from the regex recognizer (go_symbols), with or
  without tree-sitter, so both give the same functions, classes, imports and top_level_functions: methods are
  functions but not top-level functions, and func literals (a closure, or a func assigned to a variable) are not
  functions at all. Tree-sitter only measures function_lines (from the func line to the closing brace), matching
  each function by name and line, as for JS/TS. Without tree-sitter every line count is 0.
- Go functions are all leaves: Go has no named nested functions, so a closure counts towards the lines of the function
  that holds it, and nested_functions / own_function_lines stay empty.
- The function length check of check_file / check_new_code applies to Go with tree-sitter (max_function_lines and
  warn_function_lines, as for Python and JS/TS); without it, or for a file larger than HEADRACE_TREE_SITTER_MAX_KB, the
  check is listed in skipped_checks with the Go version of the JS/TS note. A Go file without functions lists neither.
- suggest_refactoring (large_function) and the scan trend (functions_over_limit) cover Go.
- Entries of the scan caches written by the earlier Go extraction are parsed again.
"""
import os
import time

import pytest

from headrace import Headrace, trend, tree_sitter_parser
from headrace.scanner import FileInfo, ProjectScanner, build_project_map, function_sizes_by_file
from headrace.scanning import ProjectScanning

import _cache_tokens

INSTALL_NOTE = ("function length for Go "
                "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
TOO_LARGE_NOTE = "function length for Go (file larger than HEADRACE_TREE_SITTER_MAX_KB)"

SOURCE = (
    "package server\n"                              # 1
    "\n"                                            # 2
    "import (\n"                                    # 3
    "\t\"fmt\"\n"                                   # 4
    "\t\"net/http\"\n"                              # 5
    ")\n"                                           # 6
    "\n"                                            # 7
    "type Server struct {\n"                        # 8
    "\tname string\n"                               # 9
    "}\n"                                           # 10
    "\n"                                            # 11
    "type Handler interface {\n"                    # 12
    "\tServe() error\n"                             # 13
    "}\n"                                           # 14
    "\n"                                            # 15
    "var Global = func() int {\n"                   # 16
    "\treturn 1\n"                                  # 17
    "}\n"                                           # 18
    "\n"                                            # 19
    "func (s *Server) String() string {\n"          # 20
    "\treturn s.name\n"                             # 21
    "}\n"                                           # 22
    "\n"                                            # 23
    "func Run(addr string) error {\n"               # 24
    "\th := func() {\n"                             # 25
    "\t\tfmt.Println(addr)\n"                       # 26
    "\t}\n"                                         # 27
    "\th()\n"                                       # 28
    "\treturn http.ListenAndServe(addr, nil)\n"     # 29
    "}\n"                                           # 30
    "\n"                                            # 31
    "func Map[T any](xs []T) []T {\n"               # 32
    "\treturn xs\n"                                 # 33
    "}\n"                                           # 34
)
SYMBOLS = {
    "functions": ["String", "Run", "Map"],
    "classes": ["Server", "Handler"],
    "top_level_functions": ["Run", "Map"],
    "nested_functions": {},
    "own_function_lines": {},
}
MEASURED = {"String": 3, "Run": 7, "Map": 3}


class _NoTreeSitter:
    """Stands in for a tree-sitter parser that is not installed"""

    def is_available(self):
        return False

    def get_supported_languages(self):
        return []

    def supports_file(self, file_path):
        return False

    def grammar_installed(self, file_path):
        return False

    def parse_file(self, file_path, content):
        raise AssertionError("tree-sitter is not installed")


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


@pytest.fixture
def go_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_go")
    if "go" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Go cannot be loaded")


def _project(tmp_path, files, rules="size:\n  max_function_lines: 50\n  range_percent: 0\ntest_presence:\n  enabled: false\n"):  # the hard edge: lengths are measured (design A)
    root = tmp_path / "proj"
    root.mkdir()
    (root / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        # Only a file whose mtime lies well in the past is reused from the scan caches
        os.utime(path, (past, past))
    return root


def _entry(project_map, path):
    return next(entry for entry in project_map["files"] if entry["path"] == path)


def _symbols(entry):
    return {key: entry[key] for key in SYMBOLS}


def _go_function(name, lines, receiver=""):
    """A Go function of the given number of lines, from the func line to the closing brace"""
    return f"func {receiver}{name}() {{\n" + "\tx++\n" * (lines - 2) + "}\n"


def _with_closure(name, lines, closure_lines):
    """A Go function of the given number of lines whose body holds a closure of closure_lines lines"""
    closure = "\th := func() {\n" + "\t\tx++\n" * (closure_lines - 2) + "\t}\n"
    return (f"func {name}() {{\n" + closure + "\th()\n" + "\tx++\n" * (lines - closure_lines - 3) + "}\n")


def _sizes(result):
    return [(v.line, v.message, v.severity) for v in result.violations
            if v.type == "size" and v.message.startswith("function ")]


def test_samples_have_the_sizes_they_claim():
    assert len(SOURCE.splitlines()) == 34
    assert len(_go_function("Run", 60).splitlines()) == 60
    assert len(_with_closure("Run", 60, 30).splitlines()) == 60


# ---------- 1. Scan entries ----------

def test_scan_without_tree_sitter_takes_the_go_symbols_from_the_regex_rules(tmp_path, no_tree_sitter):
    root = _project(tmp_path, {"server.go": SOURCE})
    entry = _entry(ProjectScanner(root, "go", gitignore=None).scan(), "server.go")
    assert _symbols(entry) == SYMBOLS
    assert entry["function_lines"] == {"String": 0, "Run": 0, "Map": 0}


def test_scan_with_tree_sitter_gives_the_same_symbols_and_measures_the_functions(tmp_path, go_grammar):
    root = _project(tmp_path, {"server.go": SOURCE})
    entry = _entry(ProjectScanner(root, "go", gitignore=None).scan(), "server.go")
    assert _symbols(entry) == SYMBOLS
    assert entry["function_lines"] == MEASURED


def test_scan_imports_are_the_go_import_paths(tmp_path, no_tree_sitter):
    root = _project(tmp_path, {"server.go": SOURCE})
    assert ProjectScanner(root, "go", gitignore=None).scan()["imports"]["server.go"] == ["fmt", "net/http"]


def test_scan_imports_are_the_same_with_tree_sitter(tmp_path, go_grammar):
    root = _project(tmp_path, {"server.go": SOURCE})
    assert ProjectScanner(root, "go", gitignore=None).scan()["imports"]["server.go"] == ["fmt", "net/http"]


def test_scan_records_go_functions_as_leaves(tmp_path, go_grammar):
    root = _project(tmp_path, {"run.go": "package run\n\n" + _with_closure("Run", 60, 30)})
    project_map = ProjectScanner(root, "go", gitignore=None).scan()
    entry = _entry(project_map, "run.go")
    assert entry["function_lines"] == {"Run": 60}
    assert entry["nested_functions"] == {} and entry["own_function_lines"] == {}
    assert project_map["functions"]["Run"]["function_kind"] == "leaf"


def test_a_name_declared_twice_is_judged_by_its_longest_function(tmp_path, go_grammar):
    code = "package p\n\n" + _go_function("Close", 4, "(a *A) ") + "\n" + _go_function("Close", 9, "(b *B) ")
    root = _project(tmp_path, {"p.go": code})
    entry = _entry(ProjectScanner(root, "go", gitignore=None).scan(), "p.go")
    assert entry["functions"] == ["Close", "Close"] and entry["top_level_functions"] == []
    assert entry["function_lines"] == {"Close": 9}


def test_the_longer_of_two_same_name_methods_is_measured_whichever_comes_first(tmp_path, go_grammar):
    """String on two types in one file: function_lines holds the longer one's length when it comes first as well"""
    code = ("package p\n\ntype A struct{}\ntype B struct{}\n\n" + _go_function("String", 9, "(a *A) ") + "\n"
            + _go_function("String", 4, "(b *B) "))
    root = _project(tmp_path, {"p.go": code})
    entry = _entry(ProjectScanner(root, "go", gitignore=None).scan(), "p.go")
    assert entry["functions"] == ["String", "String"] and entry["top_level_functions"] == []
    assert entry["function_lines"] == {"String": 9}


@pytest.mark.parametrize("longer_first", [True, False])
def test_a_long_method_sharing_its_name_with_a_short_one_is_reported_once(tmp_path, go_grammar, longer_first):
    long, short = _go_function("String", 55, "(a *A) "), _go_function("String", 4, "(b *B) ")
    first, second = (long, short) if longer_first else (short, long)
    code = "package p\n\ntype A struct{}\ntype B struct{}\n\n" + first + "\n" + second
    line = 6 if longer_first else 11
    guard = Headrace(str(_project(tmp_path, {"p.go": code})))
    for result in (guard.check_file("p.go"), guard.check_new_code("p.go", code)):
        assert _sizes(result) == [(line, "function 'String' exceeds 50 lines (55 lines)", "warning")]


def test_func_literals_have_no_tree_sitter_function_records(go_grammar):
    """func literals are not named functions: neither a func assigned to a package-level variable nor a closure
    inside a function has a function record of its own, so nothing can match them"""
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("server.go", SOURCE)
    assert [(f["name"], f["line"], f["length"]) for f in result.functions] == [
        ("String", 20, 3), ("Run", 24, 7), ("Map", 32, 3)]


def test_generic_function_records_start_on_the_func_line(go_grammar):
    code = "package p\n\n// Map maps.\nfunc Map[K comparable, V any](\n\tm map[K]V,\n) []V {\n\treturn nil\n}\n"
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("p.go", code)
    assert [(f["name"], f["line"], f["length"]) for f in result.functions] == [("Map", 4, 5)]


def test_upper_case_extension_is_measured_like_a_lower_case_one(go_grammar):
    code = "package p\n\n" + _go_function("Run", 6)
    lengths, reason = tree_sitter_parser.declared_function_lengths("P.GO", code, [("Run", 3)])
    assert (lengths, reason) == ({("Run", 3): 6}, None)


# ---------- 2. Scan caches ----------


def test_entries_of_the_earlier_go_extraction_are_parsed_again(tmp_path, no_tree_sitter):
    root = _project(tmp_path, {"server.go": SOURCE})
    original = FileInfo.to_entry

    def earlier_extraction(self):
        # The earlier extraction listed the methods among the top-level functions
        entry = original(self)
        entry["top_level_functions"] = list(entry["functions"])
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier_extraction)
        ProjectScanning(root, "go", gitignore=None).project_map
        ProjectScanning(root, "go", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "go", gitignore=None).project_map, ProjectScanning(root, "go", gitignore=None).scan_parallel()):
        assert _entry(project_map, "server.go")["top_level_functions"] == ["Run", "Map"]


def test_scan_caches_keep_the_go_entries(tmp_path, go_grammar):
    root = _project(tmp_path, {"server.go": SOURCE})
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, "go", gitignore=None).project_map, ProjectScanning(root, "go", gitignore=None).scan_parallel()):
            entry = _entry(project_map, "server.go")
            assert _symbols(entry) == SYMBOLS and entry["function_lines"] == MEASURED


# ---------- 3. The function length check ----------

def test_long_go_function_is_reported(tmp_path, go_grammar):
    code = "package run\n\n" + _go_function("Run", 60)
    guard = Headrace(str(_project(tmp_path, {"run.go": code})))
    for result in (guard.check_file("run.go"), guard.check_new_code("run.go", code)):
        assert _sizes(result) == [(3, "function 'Run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
        assert "function length (not checked for go)" not in result.skipped_checks


def test_long_go_method_is_reported(tmp_path, go_grammar):
    code = "package run\n\ntype T struct{}\n\n" + _go_function("Serve", 55, "(t *T) ")
    guard = Headrace(str(_project(tmp_path, {"run.go": code})))
    assert _sizes(guard.check_file("run.go")) == [(5, "function 'Serve' exceeds 50 lines (55 lines)", "warning")]


def test_a_closure_counts_towards_the_function_that_holds_it(tmp_path, go_grammar):
    code = "package run\n\n" + _with_closure("Run", 60, 30)
    guard = Headrace(str(_project(tmp_path, {"run.go": code})))
    assert _sizes(guard.check_file("run.go")) == [(3, "function 'Run' exceeds 50 lines (60 lines)", "warning")]
    assert not any(v.message.startswith("container function") for v in guard.check_file("run.go").violations)


def test_a_long_func_literal_assigned_to_a_variable_is_not_a_function(tmp_path, go_grammar):
    code = "package run\n\nvar Handler = func() {\n" + "\tx++\n" * 60 + "}\n"
    guard = Headrace(str(_project(tmp_path, {"run.go": code})))
    assert _sizes(guard.check_file("run.go")) == []


def test_short_go_functions_pass(tmp_path, go_grammar):
    guard = Headrace(str(_project(tmp_path, {"server.go": SOURCE})))
    result = guard.check_file("server.go")
    assert _sizes(result) == [] and INSTALL_NOTE not in result.skipped_checks


def test_warn_function_lines_applies_to_go(tmp_path, go_grammar):
    rules = "size:\n  max_function_lines: 100\n  warn_function_lines: 50\ntest_presence:\n  enabled: false\n"
    code = "package run\n\n" + _go_function("Run", 60)
    guard = Headrace(str(_project(tmp_path, {"run.go": code}, rules=rules)))
    assert _sizes(guard.check_file("run.go")) == [
        (3, "function 'Run' exceeds 50 lines (60 lines); the limit is 100", "info")]


def test_without_tree_sitter_the_go_function_length_check_is_listed_as_skipped(tmp_path, no_tree_sitter):
    code = "package run\n\n" + _go_function("Run", 60)
    guard = Headrace(str(_project(tmp_path, {"run.go": code})))
    for result in (guard.check_file("run.go"), guard.check_new_code("run.go", code)):
        assert _sizes(result) == []
        assert INSTALL_NOTE in result.skipped_checks
        assert "function length (not checked for go)" not in result.skipped_checks
    assert guard.skipped_checks("run.go", code) == guard.check_new_code("run.go", code).skipped_checks


def test_the_real_parser_measures_go_or_lists_the_install_note(tmp_path, monkeypatch):
    """Whatever this environment has installed: with the Go grammar the function is measured, without it the
    install note is listed"""
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    code = "package run\n\n" + _go_function("Run", 60)
    guard = Headrace(str(_project(tmp_path, {"run.go": code})))
    result = guard.check_file("run.go")
    if "go" in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        assert _sizes(result) == [(3, "function 'Run' exceeds 50 lines (60 lines)", "warning")]
        assert INSTALL_NOTE not in result.skipped_checks
    else:
        assert _sizes(result) == [] and INSTALL_NOTE in result.skipped_checks


def test_a_go_file_larger_than_the_tree_sitter_limit_lists_the_size_note(tmp_path, go_grammar, monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    code = "package run\n\n" + _go_function("Run", 60) + "// padding\n" * 120
    guard = Headrace(str(_project(tmp_path, {"run.go": code})))
    result = guard.check_new_code("run.go", code)
    assert _sizes(result) == [] and TOO_LARGE_NOTE in result.skipped_checks
    assert guard.skipped_checks("run.go", code) == result.skipped_checks


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "go_grammar"])
def test_a_go_file_without_functions_lists_no_function_length_note(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    code = "package model\n\ntype User struct {\n\tName string\n}\n"
    guard = Headrace(str(_project(tmp_path, {"model.go": code})))
    for notes in (guard.check_file("model.go").skipped_checks, guard.skipped_checks("model.go", code)):
        assert not any(note.startswith("function length") for note in notes)


@pytest.mark.parametrize("fixture", ["no_tree_sitter", "go_grammar"])
def test_guard_skipped_checks_match_the_check_for_go(tmp_path, request, fixture):
    request.getfixturevalue(fixture)
    code = "package run\n\n" + _go_function("Run", 60)
    guard = Headrace(str(_project(tmp_path, {})))
    assert guard.skipped_checks("run.go", code) == guard.check_new_code("run.go", code).skipped_checks


def test_methods_per_class_stay_a_python_check(tmp_path, go_grammar):
    rules = "size:\n  max_class_methods: 1\ntest_presence:\n  enabled: false\n"
    code = "package p\n\ntype T struct{}\n\n" + "".join(_go_function(n, 3, "(t T) ") for n in ("A", "B", "C"))
    guard = Headrace(str(_project(tmp_path, {"p.go": code}, rules=rules)))
    assert [v for v in guard.check_file("p.go").violations if "method" in v.message] == []


# ---------- 4. Suggestions and the trend ----------

def test_suggest_refactoring_lists_long_go_functions_as_leaves(tmp_path, go_grammar):
    code = "package run\n\n" + _with_closure("Run", 60, 30)
    guard = Headrace(str(_project(tmp_path, {"run.go": code})))
    large = [s for s in guard.suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function"], s["file"], s["lines"], s["function_kind"], s["nested_functions"], s["own_lines"])
            for s in large] == [("Run", "run.go", 60, "leaf", 0, 60)]
    assert large[0]["suggestion"] == "function 'Run' exceeds 50 lines (60 lines), look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"


def test_function_sizes_cover_go_entries():
    project_map = build_project_map([FileInfo(path="cmd/main.go", language="go", lines=100, functions=["Run"],
                                              top_level_functions=["Run"], function_lines={"Run": 80})])
    assert function_sizes_by_file(project_map) == [("cmd/main.go", "Run", 80, 0, 80)]


def test_old_format_results_take_the_go_language_from_the_extension():
    project_map = {"files": [{"path": "cmd/main.go", "lines": 100}],
                   "functions": {"Run": {"file": "cmd/main.go", "lines": 80}}, "imports": {}}
    assert function_sizes_by_file(project_map) == [("cmd/main.go", "Run", 80, 0, 80)]


def test_trend_counts_long_go_functions():
    project_map = {"files": [
        {"path": "cmd/main.go", "language": "go", "lines": 120, "functions": ["Run", "Stop"],
         "function_lines": {"Run": 80, "Stop": 5}},
    ]}
    snapshot = trend.build_snapshot(project_map, max_file_lines=500, max_function_lines=50, now=0.0)
    assert snapshot["functions_over_limit"] == 1


# ---------- 5. The wording of the notes ----------

def test_go_notes_read_as_the_js_ts_notes_with_the_language_changed():
    from headrace.core import GO_FUNCTION_LENGTH_SKIPS, JS_FUNCTION_LENGTH_SKIPS, function_length_skip
    # Both count the functions tree-sitter could not read (ruling D11.2; the designer's rule 3)
    assert set(GO_FUNCTION_LENGTH_SKIPS) == set(JS_FUNCTION_LENGTH_SKIPS)
    assert function_length_skip("Go", tree_sitter_parser.UNREADABLE, 1) == (
        "function length for Go (tree-sitter could not read 1 function of this file)")
    for reason, note in JS_FUNCTION_LENGTH_SKIPS.items():
        if reason == tree_sitter_parser.UNREADABLE:
            continue
        expected = note.replace("function length for JavaScript/TypeScript (", "function length for Go (", 1)
        assert GO_FUNCTION_LENGTH_SKIPS[reason] == expected
        assert function_length_skip("Go", reason) == expected
        assert function_length_skip("JavaScript/TypeScript", reason) == note
    assert GO_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.NOT_INSTALLED] == INSTALL_NOTE
    assert GO_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.TOO_LARGE] == TOO_LARGE_NOTE


def test_every_long_method_of_one_name_counts_in_the_trend(tmp_path, go_grammar):
    """Close on two types in one file, both over the limit: the entry records both lengths and the trend counts both,
    as the function length check reports both"""
    code = ("package p\n\ntype A struct{}\ntype B struct{}\n\n" + _go_function("Close", 60, "(a *A) ") + "\n"
            + _go_function("Close", 70, "(b *B) ") + "\n" + _go_function("Open", 4))
    root = _project(tmp_path, {"p.go": code})
    project_map = ProjectScanner(root, "go", gitignore=None).scan()
    assert _entry(project_map, "p.go")["function_definition_lines"] == {"Close": [60, 70]}
    assert trend.build_snapshot(project_map, max_function_lines=50)["functions_over_limit"] == 2
