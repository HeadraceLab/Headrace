"""JS/TS function length (lines) with tree-sitter covers every function the JS/TS rules recognize.

- Measured: `function` declarations (including `async`), generator declarations (`function*`), and arrow functions,
  function expressions, and generator expressions assigned to `const` / `let` / `var` (named after the variable),
  plus named function expressions used as values (named after the expression itself). A function is measured from
  the first line of its declaration to the last line of its body, both included, as for Python.
- Not measured: functions assigned by destructuring (not recognized by the JS/TS rules) and class methods.
- The scan results (`function_lines`), the function length check (`check_file`), and the refactoring suggestions
  (`suggest_refactoring`) all use the same measurement, and HEADRACE_TREE_SITTER_MAX_KB still applies.
- The tree-sitter path leaves type-only imports (`import type ...`) out of the dependencies, as the regex path does.

The real-grammar tests run only where tree-sitter and the JavaScript and TypeScript grammars are installed; the
stand-in tests at the end run everywhere.
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import TSFileResult

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
# unused imports alone for JS/TS and C++, whose methods per class runs off by default and says so (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

MAX_LINES = 50
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         f"size:\n  max_function_lines: {MAX_LINES}\n")
BODY_LINES = 58  # a 60-line function: the declaration line, 58 body lines, and the closing line
BODY = "  x = x + 1;\n" * BODY_LINES


def _project(tmp_path, files, marker="package.json"):
    root = tmp_path / "proj"
    root.mkdir()
    (root / marker).write_text("{}\n" if marker == "package.json" else "", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _function_sizes(result):
    return sorted((v.line, v.message) for v in result.violations if v.type == "size" and v.message.startswith("function "))


def _large_functions(guard):
    return sorted((s["function"], s["lines"]) for s in guard.suggest_refactoring() if s["type"] == "large_function")


def _function_lines(root, rel):
    scanner = ProjectScanner(root, "javascript", gitignore=None)
    return {entry["path"]: entry["function_lines"] for entry in scanner.scan()["files"]}[rel]


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


# ---------- the shapes the designer's project is written in ----------

SHAPES = [
    pytest.param("a.js", "const big = (x) => {\n" + BODY + "};\n", "big", id="arrow-const"),
    pytest.param("a.js", "let big = function (x) {\n" + BODY + "};\n", "big", id="function-expression-let"),
    pytest.param("a.js", "var big = function* (x) {\n" + BODY + "};\n", "big", id="generator-expression-var"),
    pytest.param("a.js", "function* big(x) {\n" + BODY + "}\n", "big", id="generator-declaration"),
    pytest.param("a.js", "export const big = async (x) => {\n" + BODY + "};\n", "big", id="async-arrow-export"),
    pytest.param("a.js", "async function big(x) {\n" + BODY + "}\n", "big", id="async-declaration"),
    pytest.param("a.ts", "const big = async <T>(x: T): Promise<T> => {\n" + BODY + "};\n", "big", id="ts-generic-arrow"),
    pytest.param("a.ts", "export const big: Handler<T> = <T,>(x: T): T => {\n" + BODY + "};\n", "big",
                 id="ts-annotated-generic-arrow"),
    pytest.param("a.js", "module.exports = function big(x) {\n" + BODY + "};\n", "big", id="named-expression-value"),
    pytest.param("a.js", "const big = function inner(x) {\n" + BODY + "};\n", "big", id="named-expression-const"),
]


@pytest.mark.parametrize("name, code, function", SHAPES)
def test_every_recognized_function_shape_is_measured_and_reported(tmp_path, name, code, function):
    _real_grammars()
    root = _project(tmp_path, {name: code})
    guard = Headrace(str(root))
    assert _function_lines(root, name) == {function: 60}
    result = guard.check_file(name)
    assert _function_sizes(result) == [(1, f"function '{function}' exceeds {MAX_LINES} lines (60 lines)")]
    assert result.skipped_checks == [OFF, NOT_MADE]
    assert _large_functions(guard) == [(function, 60)]


def test_length_runs_from_the_declaration_line_to_the_last_line_of_the_body(tmp_path):
    """Both ends included, as for Python: the const line, two body lines, and the closing brace make 4 lines; a
    one-line arrow function is 1 line, and the line recorded is the line of const (the JavaScript grammar reads a
    let on a line of its own as an identifier, so that shape is written with const). The function ends with its
    body: a second declarator after it, on later lines, is not part of the function"""
    _real_grammars()
    code = ("const four = (a,\n"
            "  b) => {\n"
            "  return a + b;\n"
            "};\n"
            "const one = (a) => a;\n"
            "const\n"
            "  spread = () => {\n"
            "  return 1;\n"
            "};\n"
            "const three = () => {\n"
            "  return 1;\n"
            "},\n"
            "  unrelated = 2;\n")
    root = _project(tmp_path, {"a.js": code})
    assert _function_lines(root, "a.js") == {"four": 4, "one": 1, "spread": 4, "three": 3}


def test_functions_assigned_by_destructuring_and_class_methods_are_not_measured(tmp_path):
    """The JS/TS rules recognize neither, so neither is in function_lines, checked, or suggested"""
    _real_grammars()
    code = ("const { big } = (x) => {\n" + BODY + "};\n"
            "const [other] = (x) => {\n" + BODY + "};\n"
            "class K {\n  method(x) {\n" + BODY + "  }\n}\n")
    root = _project(tmp_path, {"a.js": code})
    guard = Headrace(str(root))
    assert _function_lines(root, "a.js") == {}
    assert _function_sizes(guard.check_file("a.js")) == []
    assert _large_functions(guard) == []
    # tree-sitter itself records no function for them either (no pattern text as a name, no method)
    assert tree_sitter_parser.get_tree_sitter_parser().parse_file("a.js", code).functions == []


def test_arrow_function_parameters_are_not_function_names(tmp_path):
    """x => x is recorded under its variable, never under its parameter"""
    _real_grammars()
    code = "const twice = x => x * 2;\nconst other = (y) => {\n  return y;\n};\n"
    root = _project(tmp_path, {"a.js": code})
    assert _function_lines(root, "a.js") == {"twice": 1, "other": 3}
    # tree-sitter itself records the two functions under their variables only, never under a parameter
    functions = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.js", code).functions
    assert [f["name"] for f in functions] == ["twice", "other"]


def test_a_let_on_a_line_of_its_own_leaves_the_function_unmeasured(tmp_path):
    """The JavaScript grammar reads a let on a line of its own as an identifier, so tree-sitter has no declaration at
    the line the JS/TS rules record: the function's line count is 0, it is not checked against max_function_lines,
    and it is not suggested for splitting (the README lists this under "JS/TS recognition is approximate")"""
    _real_grammars()
    code = "let\n  f = () => {\n" + BODY + "};\n"
    root = _project(tmp_path, {"a.js": code})
    guard = Headrace(str(root))
    assert _function_lines(root, "a.js") == {"f": 0}
    assert _function_sizes(guard.check_file("a.js")) == []
    assert _large_functions(guard) == []


@pytest.mark.parametrize("newline", ["\r", "\r\n", "\n"], ids=["cr", "crlf", "lf"])
def test_function_lengths_follow_count_lines_whatever_the_line_breaks(tmp_path, newline):
    """A file whose lines end in a lone \r (old Mac style) is measured like the same file with \n: the 62-line
    function spans lines 2 to 63, as count_lines counts them, instead of one line"""
    _real_grammars()
    from headrace.scanner import count_lines
    code = newline.join(["const a = 1;", "function big(x) {"] + ["  x = x + 1;"] * 60 + ["}", ""])
    root = tmp_path / newline.encode().hex()
    root.mkdir()
    root = _project(root, {})
    (root / "a.js").write_bytes(code.encode("utf-8"))
    guard = Headrace(str(root))
    assert count_lines(code) == 63
    assert _function_lines(root, "a.js") == {"big": 62}
    assert _function_sizes(guard.check_file("a.js")) == [(2, f"function 'big' exceeds {MAX_LINES} lines (62 lines)")]
    assert _large_functions(guard) == [("big", 62)]
    record = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.js", code).functions[0]
    assert (record["line"], record["end_line"], record["length"]) == (2, 63, 62)


@pytest.mark.parametrize("newline", ["\r", "\r\n", "\n"], ids=["cr", "crlf", "lf"])
def test_the_js_rules_number_lines_as_count_lines_does(newline):
    """The line numbers the JS/TS rules record (the lines tree-sitter's records are matched against) count a lone \r
    as a line break too, as count_lines does, and a // comment ends at that line break, so the import and the
    functions after it are still recognized; runs without tree-sitter"""
    from headrace.scanner import extract_js_imports, parse_js_symbols
    code = newline.join(["import a from './a';", "// ends at this line break", "function big(x) {", "  return x;", "}",
                         "class Box {}", "const f = () => 1;", "import b from './b';", ""])
    functions, classes, imports = parse_js_symbols(code)
    assert functions == [("big", 3), ("f", 7)]
    assert classes == [("Box", 6)]
    assert imports == [("./a", 1), ("./b", 8)]
    assert extract_js_imports(code) == [("./a", 1), ("./b", 8)]


def test_size_limit_still_applies_to_arrow_functions(tmp_path, monkeypatch):
    """Over HEADRACE_TREE_SITTER_MAX_KB the file takes the regex path: line counts are 0, the check is skipped"""
    _real_grammars()
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.5")
    root = _project(tmp_path, {"a.js": "const big = (x) => {\n" + BODY + "};\n"})
    guard = Headrace(str(root))
    assert _function_lines(root, "a.js") == {"big": 0}
    result = guard.check_file("a.js")
    assert _function_sizes(result) == []
    # The duplicate body check's note follows the function length note (CONFIG section 5)
    assert result.skipped_checks == [
        "function length for JavaScript/TypeScript (file larger than HEADRACE_TREE_SITTER_MAX_KB)", OFF,
        "duplicate bodies for JavaScript/TypeScript (file larger than HEADRACE_TREE_SITTER_MAX_KB)", NOT_MADE]
    assert _large_functions(guard) == []


def test_tree_sitter_path_leaves_type_only_imports_out():
    _real_grammars()
    code = ("import type { T } from './t';\n"
            "import type D from './d';\n"
            "import type * as types from './types';\n"
            "import { type U, V } from './u';\n"
            "import type from './named-type';\n"
            "import W from './w';\n")
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.ts", code)
    assert [entry["module"] for entry in result.imports] == ["./u", "./named-type", "./w"]


# ---------- stand-in parser: scan results and checks share one matching rule ----------

class _FakeTreeSitter:
    def __init__(self, functions, error_lines=()):
        self.functions = functions
        self.error_lines = [list(span) for span in error_lines]

    def is_available(self):
        return True

    def get_supported_languages(self):
        return ["javascript", "typescript", "tsx"]

    def supports_file(self, file_path):
        return True

    def parse_file(self, file_path, content):
        return TSFileResult(path=file_path, language="javascript", functions=[dict(f) for f in self.functions],
                            error_lines=[list(span) for span in self.error_lines])


RECOGNIZED = "function a() {\n}\nconst b = () => 1;\nmodule.exports = function c() {\n};\n"


def test_scan_results_and_checks_measure_the_same_functions(tmp_path, monkeypatch):
    """Name and line must both match a function the JS/TS rules recognize; the rest is left out on both sides"""
    fake = _FakeTreeSitter([{"name": "a", "line": 1, "length": 2}, {"name": "b", "line": 3, "length": 60},
                            {"name": "c", "line": 4, "length": 70}, {"name": "c", "line": 9, "length": 80},
                            {"name": "d", "line": 1, "length": 90}])
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", fake)
    root = _project(tmp_path, {"a.js": RECOGNIZED})
    assert _function_lines(root, "a.js") == {"a": 2, "b": 60, "c": 70}
    guard = Headrace(str(root))
    assert _function_sizes(guard.check_file("a.js")) == [(3, f"function 'b' exceeds {MAX_LINES} lines (60 lines)"),
                                                         (4, f"function 'c' exceeds {MAX_LINES} lines (70 lines)")]
    assert _large_functions(guard) == [("b", 60), ("c", 70)]


def test_declared_function_lengths_takes_the_scanner_parser(monkeypatch):
    """The scanner hands its own parser to the shared matching, so a scanner set up with a stand-in uses it"""
    fake = _FakeTreeSitter([{"name": "a", "line": 1, "length": 2}])
    lengths, reason = tree_sitter_parser.declared_function_lengths("a.js", RECOGNIZED, [("a", 1)], parser=fake)
    assert (lengths, reason) == ({("a", 1): 2}, None)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _FakeTreeSitter([], error_lines=[[1, 1]]))
    # a, of which the global stand-in has no record, on a line with an error node, is a function tree-sitter could
    # not read (ruling D11.2, rework RJ5)
    assert tree_sitter_parser.declared_function_lengths("a.js", RECOGNIZED, [("a", 1)]) == (
        {}, tree_sitter_parser.UNREADABLE)
