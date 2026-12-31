"""Go and Java functions the grammar could not read (the designer's rule 3: no kind of tool explains a difference
between languages): a Go or Java function whose node holds an error node that is not confined to one line of a body
that closes (ts_visit._error_is_local) gets no record and is not measured, and the file says so in the words the six
other grammar languages (Kotlin, Rust, PHP, C#, Swift, C++) use: the scan warning and the function length, nesting
depth and duplicate body notes. A one-line error inside a body that closes keeps the function's length, as there."""
import os
import time

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanning import ProjectScanning

UNREAD_NOTES = {"Go": "function length for Go (tree-sitter could not read 1 function of this file)",
                "Java": "function length for Java (tree-sitter could not read 1 function of this file)"}
UNREAD_WARNING = ("tree-sitter could not read 1 function of this file; it is not measured (a name shared with a "
                  "measured function keeps that function's length in function_lines)")
RULES = "size:\n  max_function_lines: 5\n  max_nesting: 3\ntest_presence:\n  enabled: false\n"

# H holds an unterminated interpreted string: the error node runs from line 7 into line 8, and the grammar's recovery
# reads H with a depth of 3 where it has 4
GO_STRING = """package main

func H(x int) int {
\tif x > 0 {
\t\tfor i := 0; i < x; i++ {
\t\t\tif i > 2 {
\t\t\t\ts := "abc
\t\t\t\tif i > 3 {
\t\t\t\t\tx++
\t\t\t\t}
\t\t\t}
\t\t}
\t}
\treturn x
}

func G() int {
\tx := 1
\tx++
\tx++
\tx++
\treturn x
}
"""
# The same with a one-line error (a token the grammar does not read)
GO_LOCAL = GO_STRING.replace('s := "abc', "s := @")
# Java: m holds tokens the grammar does not read on two lines; the constructor holds the same, and k a one-line error
JAVA_TWO_LINES = """package a;

public class A {
    void m(int x) {
        if (x > 0) {
            x = x # 1;
            x = x # 2;
        }
        x++;
    }

    void k(int x) {
        x = x + ;
        x++;
        x++;
        x++;
    }
}
"""
JAVA_CONSTRUCTOR = JAVA_TWO_LINES.replace("void m(int x)", "A(int x)")
JAVA_FILE, GO_FILE = "src/main/java/a/A.java", "a.go"


def _require(language, monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip(f"tree_sitter_{language}")
    if language not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip(f"the tree-sitter grammar for {language} cannot be loaded")
    return language


@pytest.fixture(params=["go", "java"])
def grammar(request, monkeypatch):
    return _require(request.param, monkeypatch)


@pytest.fixture
def java_grammar(monkeypatch):
    return _require("java", monkeypatch)


def _project(tmp_path, language, files, rules=RULES):
    root = tmp_path / "proj"
    root.mkdir()
    marker = ("go.mod", "module example.com/demo\n") if language == "go" else ("pom.xml", "")
    (root / marker[0]).write_text(marker[1], encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def _results(tmp_path, language, rel, code, rules=RULES):
    guard = Headrace(str(_project(tmp_path, language, {rel: code}, rules)))
    return guard.check_file(rel), guard.check_new_code(rel, code)


def _sizes(result):
    return sorted((v.line, v.message) for v in result.violations if v.type == "size")


CASES = {"go": (GO_FILE, GO_STRING, "Go", [(17, "function 'G' exceeds 5 lines (7 lines)")]),
         "java": (JAVA_FILE, JAVA_TWO_LINES, "Java", [(12, "function 'k' exceeds 5 lines (6 lines)")])}


def test_a_function_holding_an_error_over_two_lines_is_not_measured_and_the_file_says_so(tmp_path, grammar):
    """Mutant: Go or Java without the grammar rows' error_functions_unread measures the function from the recovered node with no
    note (main: Go H 13 lines at depth 3 with no finding of depth; Java m measured)"""
    rel, code, label, sizes = CASES[grammar]
    for result in _results(tmp_path, grammar, rel, code):
        assert _sizes(result) == sizes
        note = UNREAD_NOTES[label]
        assert note in result.skipped_checks
        assert note.replace("function length", "nesting depth", 1) in result.skipped_checks
        assert note.replace("function length", "duplicate bodies", 1) in result.skipped_checks


def test_the_scan_entry_of_such_a_file_carries_the_warning(tmp_path, grammar):
    rel, code, _, _ = CASES[grammar]
    root = _project(tmp_path, grammar, {rel: code})
    for project_map in (ProjectScanning(root, grammar, gitignore=None).project_map,
                        ProjectScanning(root, grammar, gitignore=None).scan_parallel()):
        entry = next(entry for entry in project_map["files"] if entry["path"] == rel)
        assert entry["warning"] == UNREAD_WARNING
        assert entry["function_lines"][{"go": "H", "java": "m"}[grammar]] == 0


def test_a_java_constructor_holding_such_an_error_is_not_measured(tmp_path, java_grammar):
    for result in _results(tmp_path, "java", JAVA_FILE, JAVA_CONSTRUCTOR):
        assert _sizes(result) == [(12, "function 'k' exceeds 5 lines (6 lines)")]
        assert UNREAD_NOTES["Java"] in result.skipped_checks


def test_a_one_line_error_inside_a_body_that_closes_keeps_the_length(tmp_path, grammar):
    """As in the six other languages (_error_is_local): Java k above; a Go function with a one-line error. Mutant: a
    body type missing from _FUNCTION_BODIES leaves these unmeasured"""
    if grammar == "go":
        for result in _results(tmp_path, "go", GO_FILE, GO_LOCAL):
            assert _sizes(result) == [(3, "function 'H' exceeds 3 levels of nesting (4 levels)"),
                                      (3, "function 'H' exceeds 5 lines (13 lines)"),
                                      (17, "function 'G' exceeds 5 lines (7 lines)")]
            assert not any("could not read" in note for note in result.skipped_checks)
        return
    local = JAVA_CONSTRUCTOR.replace("x = x # 1;\n            x = x # 2;", "x = x + ;\n            x++;")
    for result in _results(tmp_path, "java", JAVA_FILE, local):
        assert _sizes(result) == [(4, "function 'A' exceeds 5 lines (7 lines)"),
                                  (12, "function 'k' exceeds 5 lines (6 lines)")]
        assert not any("could not read" in note for note in result.skipped_checks)
