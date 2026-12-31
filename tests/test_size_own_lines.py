"""The own lines of a container function: its line count minus the lines its nested functions cover (the spans of
the nested functions merged, so a line is counted once). max_function_lines and warn_function_lines apply to the own
lines of a container as they apply to the lines of a leaf, at the same levels; the container note (at the level of
size.container_severity) is recorded only when the whole function is longer than max_function_lines. Python measures
the spans from the syntax tree (end_lineno, with the decorators of a nested function), JS/TS from the tree-sitter
nodes. The scan results record the own lines of each container in own_function_lines, and large_function
suggestions carry own_lines."""
import os
import time

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.checkers.size import SizeChecker
from headrace.scanner import FileInfo, ProjectScanner, function_sizes_by_file
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import TSFileResult

import _cache_tokens

# 80 lines: one 2-line helper and 78 lines of linear logic of its own
LINEAR = ("def run_report():\n"
          "    def fmt(x):\n"
          "        return str(x)\n"
          + "    total = 1\n" * 77)
LINEAR_OWN = ("function 'run_report' has 78 lines of its own (80 lines in all, 1 nested function) "
              "and exceeds 50 lines")
# the end of a large_function suggestion: the function's sentence at its limit
FUNCTION_ADVICE = (", look at whether the function does more than one thing; if it is one unit, say so in overrides with "
                   "a reason")
LINEAR_NOTE = "container function 'run_report' spans 80 lines and defines 1 nested function"


def _helper(index, lines):
    return f"    def helper_{index}():\n" + "        x = 1\n" * (lines - 2) + "        return x\n"


# 374 lines: 16 helpers (12 of 23 lines, 4 of 22 lines) and 10 lines of its own
FACTORY = ("def create_archive_core():\n"
           "    registry = {}\n"
           + "".join(_helper(i, 23) for i in range(12))
           + "    registry['a'] = 1\n"
           + "".join(_helper(12 + i, 22) for i in range(4))
           + "    registry['b'] = 2\n" * 6
           + "    return registry\n")
FACTORY_NOTE = "container function 'create_archive_core' spans 374 lines and defines 16 nested functions"


def _sizes(checker, code):
    return [(v.message, v.severity, v.line) for v in checker.check(code, file_path="a.py") if v.type == "size"]


def test_samples_have_the_sizes_they_claim():
    assert len(LINEAR.splitlines()) == 80
    assert len(FACTORY.splitlines()) == 374


def test_long_linear_logic_beside_a_helper_is_held_to_the_limit():
    assert _sizes(SizeChecker({"max_function_lines": 50}), LINEAR) == [(LINEAR_OWN, "warning", 1),
                                                                       (LINEAR_NOTE, "info", 1)]


def test_factory_of_helpers_gets_only_the_container_note():
    assert _sizes(SizeChecker({"max_function_lines": 50}), FACTORY) == [(FACTORY_NOTE, "info", 1)]


def test_own_lines_take_the_level_of_function_violations():
    checker = SizeChecker({"max_function_lines": 50, "severity": {"function": "error"},
                           "container_severity": "warning"})
    assert _sizes(checker, LINEAR) == [(LINEAR_OWN, "error", 1), (LINEAR_NOTE, "warning", 1)]


def test_soft_threshold_applies_to_own_lines():
    checker = SizeChecker({"max_function_lines": 100, "warn_function_lines": 60})
    assert _sizes(checker, LINEAR) == [
        ("function 'run_report' has 78 lines of its own (80 lines in all, 1 nested function) and exceeds 60 lines; "
         "the limit is 100", "info", 1)]


def test_lines_of_deeper_nested_functions_are_counted_once():
    # helper (lines 2-5) holds inner (lines 3-4): the nested functions cover 4 lines, so outer has 6 of its own
    code = ("def outer():\n"
            "    def helper():\n"
            "        def inner():\n"
            "            return 1\n"
            "        return inner\n"
            + "    x = 1\n" * 5)
    assert _sizes(SizeChecker({"max_function_lines": 5}), code) == [
        ("function 'outer' has 6 lines of its own (10 lines in all, 2 nested functions) and exceeds 5 lines",
         "warning", 1),
        ("container function 'outer' spans 10 lines and defines 2 nested functions", "info", 1)]


def test_decorators_of_a_nested_function_belong_to_it():
    code = ("def outer():\n"
            "    @first\n"
            "    @second\n"
            "    def helper():\n"
            "        return 1\n"
            "    return helper\n")
    assert _sizes(SizeChecker({"max_function_lines": 2}), code) == [
        ("container function 'outer' spans 6 lines and defines 1 nested function", "info", 1)]


def test_methods_of_a_local_class_are_nested_lines_and_the_class_line_is_own():
    code = ("def make():\n"
            "    class Local:\n"
            "        def run(self):\n"
            "            return 1\n"
            "        def stop(self):\n"
            "            return 2\n"
            "    return Local\n")
    # run and stop cover lines 3-6: make has 3 lines of its own (def, class, return)
    assert _sizes(SizeChecker({"max_function_lines": 2}), code) == [
        ("function 'make' has 3 lines of its own (7 lines in all, 2 nested functions) and exceeds 2 lines",
         "warning", 1),
        ("container function 'make' spans 7 lines and defines 2 nested functions", "info", 1)]


def test_function_lengths_measured_elsewhere_take_the_own_lines_as_a_fifth_element():
    checker = SizeChecker({"max_function_lines": 50})
    violations = checker.check_function_lengths([("runReport", 1, 80, 1, 78), ("createArchiveCore", 100, 374, 16, 10),
                                                 ("loadUser", 500, 64), ("legacy", 600, 374, 16)], "src/a.js")
    assert [(v.message, v.severity, v.line) for v in violations] == [
        ("function 'runReport' has 78 lines of its own (80 lines in all, 1 nested function) and exceeds 50 lines",
         "warning", 1),
        ("container function 'runReport' spans 80 lines and defines 1 nested function", "info", 1),
        ("container function 'createArchiveCore' spans 374 lines and defines 16 nested functions", "info", 100),
        ("function 'loadUser' exceeds 50 lines (64 lines)", "warning", 500),
        ("container function 'legacy' spans 374 lines and defines 16 nested functions", "info", 600)]


# ---------- JS/TS ----------

FILLER = "  total = total + 1;\n"
# 20 lines and 5 nested functions: fmt (line 2) and pad (lines 3-5) cover 4 lines, named (lines 6-9, a const holding a
# named function expression: one function) 4 more, and a and b share line 10: 9 lines nested, 11 of its own
JS_LINEAR = ("const runReport = (rows) => {\n"
             "  const fmt = (x) => String(x);\n"
             "  function pad(s) {\n"
             "    return s;\n"
             "  }\n"
             "  const named =\n"
             "    function namedExpr() {\n"
             "      return 1;\n"
             "    };\n"
             "  const a = () => 1, b = () => 2;\n"
             "  let total = 0;\n"
             + FILLER * 8 +
             "};\n")
JS_OWN = ("function 'runReport' has 11 lines of its own (20 lines in all, 5 nested functions) "
          "and exceeds 10 lines")
JS_NOTE = "container function 'runReport' spans 20 lines and defines 5 nested functions"


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


@pytest.mark.usefixtures("_default_limit")
def test_js_function_records_carry_their_own_lines():
    _real_grammars()
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.js", JS_LINEAR)
    own = {record["name"]: (record["length"], record["nested_functions"], record["own_lines"])
           for record in result.functions}
    assert own["runReport"] == (20, 5, 11)
    assert own["pad"] == (3, 0, 3)
    assert (own["named"], own["namedExpr"], own["a"], own["b"]) == ((4, 0, 4), (3, 0, 3), (1, 0, 1), (1, 0, 1))


@pytest.mark.usefixtures("_default_limit")
def test_declared_function_details_give_the_own_lines():
    _real_grammars()
    from headrace.scanner import parse_js_symbols
    details, reason = tree_sitter_parser.declared_function_details("a.js", JS_LINEAR, parse_js_symbols(JS_LINEAR)[0])
    assert reason is None
    assert details[("runReport", 1)] == (20, 5, 11)
    assert details[("pad", 3)] == (3, 0, 3)


def _project(tmp_path, files, marker="pyproject.toml", max_function_lines=50):
    root = tmp_path / "proj"
    root.mkdir()
    (root / marker).write_text("{}\n" if marker == "package.json" else "", encoding="utf-8")
    (root / ".headrace").mkdir()
    # range_percent 0: the hard edge of the limit these tests are about (design A's range has tests of its own)
    (root / ".headrace" / "rules.yaml").write_text(f"size:\n  max_function_lines: {max_function_lines}\n  range_percent: 0\n",
                                                encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        (root / rel).write_text(text, encoding="utf-8")
        # Only a file whose mtime lies well in the past is reused from the scan caches
        os.utime(root / rel, (past, past))
    return root


def _check_sizes(result):
    return [(v.message, v.severity) for v in result.violations if v.type == "size"]


@pytest.mark.usefixtures("_default_limit")
def test_check_file_holds_a_js_container_to_the_limit_by_its_own_lines(tmp_path):
    _real_grammars()
    root = _project(tmp_path, {"report.js": JS_LINEAR}, marker="package.json", max_function_lines=10)
    guard = Headrace(str(root))
    assert _check_sizes(guard.check_file("report.js")) == [(JS_OWN, "warning"), (JS_NOTE, "info")]
    assert _check_sizes(guard.check_new_code("other.ts", JS_LINEAR)) == [(JS_OWN, "warning"), (JS_NOTE, "info")]


class _StandIn:
    """Stands in for the tree-sitter parser: a 30-line container with 25 lines of its own, a 30-line container whose
    record gives no own lines, and a leaf"""

    def is_available(self):
        return True

    def get_supported_languages(self):
        return ["javascript", "typescript", "tsx"]

    def supports_file(self, file_path):
        return True

    def parse_file(self, file_path, content):
        return TSFileResult(path=file_path, language="javascript", functions=[
            {"name": "createCore", "line": 1, "length": 30, "nested_functions": 3, "own_lines": 25},
            {"name": "unmeasured", "line": 31, "length": 30, "nested_functions": 2},
            {"name": "longLeaf", "line": 61, "length": 20, "nested_functions": 0, "own_lines": 20}])


STAND_IN_CODE = ("function createCore() {\n}\n" + "\n" * 28 + "function unmeasured() {\n}\n" + "\n" * 28
                 + "function longLeaf() {\n}\n")


def test_js_own_lines_with_a_stand_in_parser(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _StandIn())
    root = _project(tmp_path, {"a.js": STAND_IN_CODE}, marker="package.json", max_function_lines=10)
    assert _check_sizes(Headrace(str(root)).check_file("a.js")) == [
        ("function 'createCore' has 25 lines of its own (30 lines in all, 3 nested functions) and exceeds 10 lines",
         "warning"),
        ("container function 'createCore' spans 30 lines and defines 3 nested functions", "info"),
        ("container function 'unmeasured' spans 30 lines and defines 2 nested functions", "info"),
        ("function 'longLeaf' exceeds 10 lines (20 lines)", "warning")]


# ---------- scan results and suggestions ----------

def _entry(project_map, path):
    return {entry["path"]: entry for entry in project_map["files"]}[path]


SOURCE = LINEAR + FACTORY


def test_python_scan_records_own_lines_of_containers(tmp_path):
    project_map = ProjectScanner(_project(tmp_path, {"a.py": SOURCE}), "python", gitignore=None).scan()
    assert _entry(project_map, "a.py")["own_function_lines"] == {"run_report": 78, "create_archive_core": 10}


def test_function_sizes_by_file_give_the_own_lines(tmp_path):
    project_map = ProjectScanner(_project(tmp_path, {"a.py": SOURCE}), "python", gitignore=None).scan()
    sizes = {name: rest for _, name, *rest in function_sizes_by_file(project_map)}
    assert sizes["run_report"] == [80, 1, 78]
    assert sizes["create_archive_core"] == [374, 16, 10]
    assert sizes["fmt"] == [2, 0, 2]


def _large_functions(guard):
    return {s["function"]: s for s in guard.suggest_refactoring() if s["type"] == "large_function"}


def test_suggestions_hold_containers_to_the_limit_by_their_own_lines(tmp_path):
    suggestions = _large_functions(Headrace(str(_project(tmp_path, {"a.py": SOURCE}))))
    assert sorted(suggestions) == ["create_archive_core", "run_report"]
    linear, factory = suggestions["run_report"], suggestions["create_archive_core"]
    assert (linear["lines"], linear["nested_functions"], linear["own_lines"]) == (80, 1, 78)
    assert linear["suggestion"] == LINEAR_OWN + FUNCTION_ADVICE
    assert (factory["lines"], factory["nested_functions"], factory["own_lines"]) == (374, 16, 10)
    assert factory["suggestion"] == FACTORY_NOTE + FUNCTION_ADVICE


def test_suggestions_for_a_leaf_carry_its_lines_as_own_lines(tmp_path):
    code = "def long_one():\n" + "    x = 1\n" * 60
    suggestion = _large_functions(Headrace(str(_project(tmp_path, {"a.py": code}))))["long_one"]
    assert (suggestion["lines"], suggestion["nested_functions"], suggestion["own_lines"]) == (61, 0, 61)


def test_scan_caches_keep_own_lines(tmp_path):
    root = _project(tmp_path, {"a.py": SOURCE})
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, gitignore=None).project_map, ProjectScanning(root, gitignore=None).scan_parallel()):
            assert _entry(project_map, "a.py")["own_function_lines"] == {"run_report": 78, "create_archive_core": 10}


def test_entries_of_the_cache_formats_without_own_lines_are_parsed_again(tmp_path):
    root = _project(tmp_path, {"a.py": SOURCE})
    original = FileInfo.to_entry

    def without_own_lines(self):
        entry = original(self)
        entry.pop("own_function_lines", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", without_own_lines)
        ProjectScanning(root, gitignore=None).project_map
        ProjectScanning(root, gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, gitignore=None).project_map, ProjectScanning(root, gitignore=None).scan_parallel()):
        assert _entry(project_map, "a.py")["own_function_lines"] == {"run_report": 78, "create_archive_core": 10}


@pytest.mark.usefixtures("_default_limit")
def test_js_scan_records_own_lines(tmp_path):
    _real_grammars()
    root = _project(tmp_path, {"report.js": JS_LINEAR}, marker="package.json", max_function_lines=10)
    project_map = ProjectScanner(root, "javascript", gitignore=None).scan()
    assert _entry(project_map, "report.js")["own_function_lines"] == {"runReport": 11}
    suggestion = _large_functions(Headrace(str(root)))["runReport"]
    assert suggestion["own_lines"] == 11 and suggestion["suggestion"] == JS_OWN + FUNCTION_ADVICE
