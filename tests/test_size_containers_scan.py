"""Container and leaf functions in the scan results and the refactoring suggestions: each files entry records
nested_functions (function name -> the number of named functions defined inside it, for the containers of the file),
each entry of the functions table has function_kind (container or leaf), and large_function suggestions carry
function_kind and nested_functions, with a suggestion that fits the kind. The scan caches keep the counts, and
entries an earlier program wrote are parsed again."""
import os
import time

import pytest

from headrace import Headrace, trend, tree_sitter_parser
from headrace import python_scan
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning

import _cache_tokens

CONTAINER = ("def create_core():\n"
             "    def first():\n"
             "        return 1\n"
             "    def second():\n"
             "        def third():\n"
             "            return 3\n"
             "        return third\n"
             "    return first, second\n")
LONG_LEAF = "def long_one():\n" + "    x = 1\n" * 7
SOURCE = CONTAINER + LONG_LEAF


def _project(tmp_path, files, marker="pyproject.toml", max_function_lines=5):
    root = tmp_path / "proj"
    root.mkdir()
    (root / marker).write_text("{}\n" if marker == "package.json" else "", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(f"size:\n  max_function_lines: {max_function_lines}\n",
                                                encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        (root / rel).write_text(text, encoding="utf-8")
        # Only a file whose mtime lies well in the past is reused from the scan caches
        os.utime(root / rel, (past, past))
    return root


def _entry(project_map, path):
    return {entry["path"]: entry for entry in project_map["files"]}[path]


def _kinds(project_map):
    return {name: info["function_kind"] for name, info in project_map["functions"].items()}


def test_python_scan_records_nested_functions_and_kinds(tmp_path):
    root = _project(tmp_path, {"a.py": SOURCE})
    project_map = ProjectScanner(root, "python", gitignore=None).scan()
    assert _entry(project_map, "a.py")["nested_functions"] == {"create_core": 3, "second": 1}
    assert _kinds(project_map) == {"create_core": "container", "first": "leaf", "second": "container",
                                   "third": "leaf", "long_one": "leaf"}
    assert project_map["functions"]["create_core"] == {"file": "a.py", "lines": 8, "function_kind": "container"}


@pytest.mark.parametrize("first, second, kind, nested", [
    pytest.param("    def run(self):\n" + "        x = 1\n" * 9,
                 "    def run(self):\n        def inner():\n            return 1\n        return inner\n",
                 "leaf", {}, id="longest-is-a-leaf"),
    pytest.param("    def run(self):\n        return 1\n",
                 "    def run(self):\n        def inner():\n            return 1\n" + "        x = 1\n" * 9,
                 "container", {"run": 1}, id="longest-is-a-container"),
    pytest.param("    def run(self):\n" + "        x = 1\n" * 3,
                 "    def run(self):\n        def inner():\n            return 1\n        return inner\n",
                 "leaf", {}, id="equally-long-first-wins"),
])
def test_functions_sharing_a_name_in_a_file_take_the_kind_of_the_longest(tmp_path, first, second, kind, nested):
    code = "class A:\n" + first + "class B:\n" + second
    project_map = ProjectScanner(_project(tmp_path, {"a.py": code}), "python", gitignore=None).scan()
    assert project_map["functions"]["run"]["function_kind"] == kind
    assert _entry(project_map, "a.py")["nested_functions"] == nested


def test_function_sizes_by_file_give_lines_and_nested_functions(tmp_path):
    from headrace.scanner import function_sizes_by_file
    project_map = ProjectScanner(_project(tmp_path, {"a.py": SOURCE}), "python", gitignore=None).scan()
    assert function_sizes_by_file(project_map) == [("a.py", "create_core", 8, 3, 2), ("a.py", "long_one", 8, 0, 8),
                                                   ("a.py", "first", 2, 0, 2), ("a.py", "second", 4, 1, 2),
                                                   ("a.py", "third", 2, 0, 2)]


FUNCTION_ADVICE = "look at whether the function does more than one thing; if it is one unit, say so in overrides with a reason"
LEAF_SUGGESTION = {"type": "large_function", "function": "long_one", "file": "a.py", "lines": 8,
                   "function_kind": "leaf", "nested_functions": 0, "own_lines": 8,
                   "suggestion": "function 'long_one' exceeds 5 lines (8 lines), " + FUNCTION_ADVICE}
CONTAINER_SUGGESTION = {"type": "large_function", "function": "create_core", "file": "a.py", "lines": 8,
                        "function_kind": "container", "nested_functions": 3, "own_lines": 2,
                        "suggestion": ("container function 'create_core' spans 8 lines and defines 3 nested "
                                       "functions, " + FUNCTION_ADVICE)}


def _large_functions(guard):
    return sorted((s for s in guard.suggest_refactoring() if s["type"] == "large_function"), key=lambda s: s["function"])


def test_large_function_suggestions_carry_the_kind(tmp_path):
    guard = Headrace(str(_project(tmp_path, {"a.py": SOURCE})))
    assert _large_functions(guard) == [CONTAINER_SUGGESTION, LEAF_SUGGESTION]


def test_suggestions_from_results_without_nesting_treat_functions_as_leaves(tmp_path):
    guard = Headrace(str(_project(tmp_path, {"a.py": SOURCE})))
    project_map = {"files": [{"path": "a.py", "language": "python", "lines": 16, "functions": ["create_core"],
                              "function_lines": {"create_core": 8}}], "functions": {}, "classes": {}, "imports": {}}
    suggestions = [s for s in guard._checker.suggest_refactoring(project_map) if s["type"] == "large_function"]
    assert [(s["function_kind"], s["nested_functions"], s["suggestion"]) for s in suggestions] == [
        ("leaf", 0, "function 'create_core' exceeds 5 lines (8 lines), " + FUNCTION_ADVICE)]


def test_scan_caches_keep_nested_functions(tmp_path):
    root = _project(tmp_path, {"a.py": SOURCE})
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        incremental = ProjectScanning(root, gitignore=None).project_map
        parallel = ProjectScanning(root, gitignore=None).scan_parallel()
        for project_map in (incremental, parallel):
            assert _entry(project_map, "a.py")["nested_functions"] == {"create_core": 3, "second": 1}
            assert _kinds(project_map)["create_core"] == "container"


def _earlier_cache(root):
    """Writes both scan caches as an earlier program would, with entries that record no nesting"""
    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(python_scan, "python_function_nesting",
                   lambda nodes: {node: (0, node.end_lineno - node.lineno + 1) for node in nodes})
        assert _kinds(ProjectScanning(root, gitignore=None).project_map)["create_core"] == "leaf"
        assert _kinds(ProjectScanning(root, gitignore=None).scan_parallel())["create_core"] == "leaf"


def test_entries_of_the_earlier_cache_formats_are_parsed_again(tmp_path):
    root = _project(tmp_path, {"a.py": SOURCE})
    _earlier_cache(root)
    assert _kinds(ProjectScanning(root, gitignore=None).project_map)["create_core"] == "container"
    assert _kinds(ProjectScanning(root, gitignore=None).scan_parallel())["create_core"] == "container"


# ---------- JS/TS ----------

FILLER = "  x = x + 1;\n"
JS_CORE = ("function createArchiveCore() {\n"
           "  function helperOne() { return 1; }\n"
           "  const helperTwo = () => {\n"
           "    const deep = function () { return 2; };\n"
           "    return deep;\n"
           "  };\n"
           + FILLER * 4 +
           "  return { helperOne, helperTwo };\n"
           "}\n"
           "const longLeaf = () => {\n" + FILLER * 10 + "};\n")


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


@pytest.mark.usefixtures("_default_limit")
def test_js_scan_with_tree_sitter_records_nested_functions_and_kinds(tmp_path):
    _real_grammars()
    root = _project(tmp_path, {"core.js": JS_CORE}, marker="package.json", max_function_lines=10)
    project_map = ProjectScanner(root, "javascript", gitignore=None).scan()
    assert _entry(project_map, "core.js")["nested_functions"] == {"createArchiveCore": 3, "helperTwo": 1}
    assert _kinds(project_map) == {"createArchiveCore": "container", "helperOne": "leaf", "helperTwo": "container",
                                   "deep": "leaf", "longLeaf": "leaf"}
    suggestions = _large_functions(Headrace(str(root)))
    assert [(s["function"], s["function_kind"], s["nested_functions"], s["suggestion"]) for s in suggestions] == [
        ("createArchiveCore", "container", 3, "container function 'createArchiveCore' spans 12 lines and defines 3 "
                                              "nested functions, " + FUNCTION_ADVICE),
        ("longLeaf", "leaf", 0, "function 'longLeaf' exceeds 10 lines (12 lines), " + FUNCTION_ADVICE)]


def test_js_scan_without_tree_sitter_classifies_nothing(tmp_path):
    root = _project(tmp_path, {"core.js": JS_CORE}, marker="package.json", max_function_lines=10)
    scanner = ProjectScanner(root, "javascript", gitignore=None)
    scanner._use_tree_sitter = False
    project_map = scanner.scan()
    assert _entry(project_map, "core.js")["nested_functions"] == {}
    assert set(_kinds(project_map).values()) == {"leaf"}


@pytest.mark.usefixtures("_default_limit")
@pytest.mark.parametrize("first, second, kind, nested, definitions", [
    # The entry records the lines each definition is judged by, the container by its own lines, in source order
    pytest.param("function run() {\n  function inner() { return 1; }\n  return inner;\n}\n",
                 "const run = () => {\n" + FILLER * 6 + "};\n", "leaf", {}, [3, 8], id="longest-is-a-leaf"),
    pytest.param("function run() {\n  function inner() { return 1; }\n" + FILLER * 6 + "}\n",
                 "const run = () => 1;\n", "container", {"run": 1}, [8, 1], id="longest-is-a-container"),
])
def test_js_names_declared_twice_take_the_kind_of_the_longest(tmp_path, first, second, kind, nested, definitions):
    _real_grammars()
    root = _project(tmp_path, {"a.js": first + second}, marker="package.json")
    project_map = ProjectScanner(root, "javascript", gitignore=None).scan()
    assert project_map["functions"]["run"]["function_kind"] == kind
    assert _entry(project_map, "a.js")["nested_functions"] == nested
    assert _entry(project_map, "a.js")["function_definition_lines"] == {"run": definitions}


@pytest.mark.usefixtures("_default_limit")
def test_js_trend_counts_a_container_defined_twice_by_its_own_lines_in_each_definition(tmp_path):
    """A run container of 63 lines with 3 of its own, then a run leaf of 60 lines: the entry records the lines each
    definition is judged by, and the trend counts the leaf only at a limit of 50, as the function length check
    reports the leaf only"""
    _real_grammars()
    container = ("function run() {\n" + "".join(f"  function h{i}() {{\n    return {i};\n  }}\n" for i in range(20))
                 + "  return h0;\n}\n")
    leaf = "function run() {\n" + FILLER * 58 + "}\n"
    root = _project(tmp_path, {"a.js": container + leaf}, marker="package.json")
    project_map = ProjectScanner(root, "javascript", gitignore=None).scan()
    assert _entry(project_map, "a.js")["function_definition_lines"] == {"run": [3, 60]}
    assert trend.build_snapshot(project_map, max_function_lines=50)["functions_over_limit"] == 1
