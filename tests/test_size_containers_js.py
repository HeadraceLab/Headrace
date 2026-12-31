"""Container and leaf functions in JS/TS: with tree-sitter, each function record of a JS/TS file carries
nested_functions, the number of named functions defined inside it at any depth (function declarations, arrow
functions and function expressions assigned to const / let / var, and named function expressions) and own_lines, its
length minus the lines they cover; a JS/TS container longer than max_function_lines is one size violation at the
level of size.container_severity, and one whose own lines exceed it a function length violation too.

The real-grammar tests run only where tree-sitter and the JavaScript and TypeScript grammars are installed; the
stand-in tests run everywhere."""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.tree_sitter_parser import TSFileResult

FILLER = "  x = x + 1;\n"

# createArchiveCore defines helperOne, helperTwo (which holds deep), named (a const holding the named function
# expression namedExpr: one function), each (a named function expression passed as an argument), and inMethod inside
# a method of a local class: 6 nested functions. Anonymous callbacks and class methods are not named functions.
CORE = ("function createArchiveCore() {\n"
        "  function helperOne() { return 1; }\n"
        "  const helperTwo = () => {\n"
        "    const deep = function () { return 2; };\n"
        "    return deep;\n"
        "  };\n"
        "  const named = function namedExpr() { return 3; };\n"
        "  items.forEach(function each(item) { return item; });\n"
        "  items.map((item) => item + 1);\n"
        "  items.map(function (item) { return item; });\n"
        "  class Local {\n"
        "    method() {\n"
        "      function inMethod() { return 4; }\n"
        "      return inMethod;\n"
        "    }\n"
        "  }\n"
        + FILLER * 4 +
        "  return { helperOne, helperTwo, named, Local };\n"
        "}\n"
        "const leaf = () => 1;\n")
CORE_LINES = 22
# The nested functions of createArchiveCore cover lines 2-8 and 13
CORE_OWN_LINES = 14


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _nested(result):
    return sorted((record["name"], record["line"], record["nested_functions"]) for record in result.functions)


def test_function_records_count_the_named_functions_inside_them():
    _real_grammars()
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.js", CORE)
    assert _nested(result) == [("createArchiveCore", 1, 6), ("deep", 4, 0), ("each", 8, 0), ("helperOne", 2, 0),
                               ("helperTwo", 3, 1), ("inMethod", 13, 0), ("leaf", CORE_LINES + 1, 0),
                               ("named", 7, 0), ("namedExpr", 7, 0)]


def test_function_records_carry_no_span_of_their_own():
    _real_grammars()
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.js", CORE)
    # rework RJ, ruling RJ-8: start_column, where the node starts on the record's line (no span: a column)
    assert {key for record in result.functions for key in record} == {
        "name", "type", "line", "end_line", "length", "nested_functions", "own_lines", "start_column"}


def test_typescript_functions_are_classified_too():
    _real_grammars()
    code = ("export const register = <T,>(app: T): void => {\n"
            "  const route = (path: string): string => path;\n"
            "  function handler(req: Request): Response { return new Response(); }\n"
            "};\n")
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.ts", code)
    assert _nested(result) == [("handler", 3, 0), ("register", 1, 2), ("route", 2, 0)]


def test_declared_function_details_give_length_and_nested_functions():
    _real_grammars()
    from headrace.scanner import parse_js_symbols
    declared = parse_js_symbols(CORE)[0]
    details, reason = tree_sitter_parser.declared_function_details("a.js", CORE, declared)
    assert reason is None
    assert details[("createArchiveCore", 1)] == (CORE_LINES, 6, CORE_OWN_LINES)
    assert details[("helperTwo", 3)] == (4, 1, 3)
    assert details[("leaf", CORE_LINES + 1)] == (1, 0, 1)
    lengths, _ = tree_sitter_parser.declared_function_lengths("a.js", CORE, declared)
    assert lengths == {key: length for key, (length, *_) in details.items()}


def _project(tmp_path, files, size_rules="  max_function_lines: 10\n"):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("size:\n" + size_rules, encoding="utf-8")
    for rel, text in files.items():
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _sizes(result):
    return [(v.line, v.message, v.severity) for v in result.violations if v.type == "size"]


CORE_VIOLATION = (1, f"container function 'createArchiveCore' spans {CORE_LINES} lines and defines 6 nested functions",
                  "info")
CORE_OWN_VIOLATION = (1, f"function 'createArchiveCore' has {CORE_OWN_LINES} lines of its own ({CORE_LINES} lines in "
                         "all, 6 nested functions) and exceeds 10 lines", "warning")


def test_check_file_reports_a_long_js_container_at_container_severity(tmp_path):
    _real_grammars()
    root = _project(tmp_path, {"core.js": CORE})
    guard = Headrace(str(root))
    assert _sizes(guard.check_file("core.js")) == [CORE_OWN_VIOLATION, CORE_VIOLATION]
    assert _sizes(guard.check_new_code("other.ts", CORE)) == [CORE_OWN_VIOLATION, CORE_VIOLATION]


def test_container_severity_applies_to_js_containers(tmp_path):
    _real_grammars()
    root = _project(tmp_path, {"core.js": CORE}, "  max_function_lines: 10\n  container_severity: warning\n")
    assert _sizes(Headrace(str(root)).check_file("core.js")) == [CORE_OWN_VIOLATION, CORE_VIOLATION[:2] + ("warning",)]


def test_long_js_leaf_keeps_the_function_length_violation(tmp_path):
    _real_grammars()
    code = "const big = (x) => {\n" + FILLER * 10 + "};\n"
    root = _project(tmp_path, {"a.js": code})
    assert _sizes(Headrace(str(root)).check_file("a.js")) == [(1, "function 'big' exceeds 10 lines (12 lines)", "warning")]


# ---------- stand-in parser: runs without tree-sitter ----------

class _FakeTreeSitter:
    """Stands in for the tree-sitter parser: supports every JS/TS file and reports a 30-line container with 3 nested
    functions and a 20-line leaf"""

    def is_available(self):
        return True

    def get_supported_languages(self):
        return ["javascript", "typescript", "tsx"]

    def supports_file(self, file_path):
        return True

    def parse_file(self, file_path, content):
        return TSFileResult(path=file_path, language="javascript", functions=[
            {"name": "createCore", "line": 1, "length": 30, "nested_functions": 3},
            {"name": "longLeaf", "line": 31, "length": 20, "nested_functions": 0}])


STAND_IN_CODE = "function createCore() {\n}\n" + "\n" * 28 + "function longLeaf() {\n}\n"


def test_js_container_check_with_a_stand_in_parser(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _FakeTreeSitter())
    root = _project(tmp_path, {"a.js": STAND_IN_CODE})
    assert _sizes(Headrace(str(root)).check_file("a.js")) == [
        (1, "container function 'createCore' spans 30 lines and defines 3 nested functions", "info"),
        (31, "function 'longLeaf' exceeds 10 lines (20 lines)", "warning")]


class _TwoRecordsPerDeclaration(_FakeTreeSitter):
    """Three tree-sitter functions match the declaration (f, 1): the longest one is neither the first nor the last"""

    def parse_file(self, file_path, content):
        return TSFileResult(path=file_path, language="javascript", functions=[
            {"name": "f", "line": 1, "length": 5, "nested_functions": 0},
            {"name": "f", "line": 1, "length": 30, "nested_functions": 2},
            {"name": "f", "line": 1, "length": 10, "nested_functions": 1}])


def test_the_longest_matching_function_gives_length_and_nesting():
    details, reason = tree_sitter_parser.declared_function_details("a.js", "function f() {}\n", [("f", 1)],
                                                                   parser=_TwoRecordsPerDeclaration())
    # The stand-in records give no own lines: unknown for the container
    assert (details, reason) == ({("f", 1): (30, 2, None)}, None)
