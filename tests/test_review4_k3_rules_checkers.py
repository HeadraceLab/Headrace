"""Round 4, K3: checker behaviors pointed out by the test-quality audit (FC), each pinned down by a test (each test kills a corresponding mutation).

FC-11, FC-13, FC-39, FC-40, FC-41: naming; FC-14, FC-15, FC-38, FC-43: duplicate detection and test-file detection;
FC-15, FC-16, FC-17, FC-42: layer dependencies; FC-27, FC-36: size; FC-12, FC-37: test coverage;
FC-18, FC-43, FC-44: file classification, glob and path normalization (FC-44 was a real defect: './/a' used to be normalized to '/a').
"""
import pytest

from headrace import Headrace
from headrace.checkers.base import glob_match, is_code_file, is_test_path, normalize_rel_path
from headrace.checkers.dependency import DependencyChecker
from headrace.checkers.duplication import DuplicationChecker
from headrace.checkers.naming import NamingChecker
from headrace.checkers.size import SizeChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.config import ConfigManager

DEFAULT_LAYERS = ConfigManager.DEFAULT_CONFIG["layers"]


def _naming(checker, code, path="pkg/mod.py"):
    return [v for v in checker.check(code, path) if v.type == "naming"]


# ---------- FC-44: normalize_rel_path ----------

@pytest.mark.parametrize("raw,expected", [
    (".//a", "a"),
    ("./", ""),
    ("././a", "a"),
    (".//", ""),
    (".//a//b/", "a/b"),
    ("././/a", "a"),
    (".\\\\a", "a"),
    (".", ""),
    ("", ""),
    ("a//b", "a/b"),
    ("./a/./b", "a/b"),
])
def test_normalize_rel_path_strips_dot_prefixes(raw, expected):
    assert normalize_rel_path(raw) == expected


def test_dot_double_slash_path_is_checked_as_project_relative():
    """'.//pkg/mod.py' is just 'pkg/mod.py': paths in violations are project-relative, and duplicate detection does not count a file as its own duplicate"""
    found = NamingChecker({}).check("def BadName():\n    pass\n", ".//pkg/mod.py")
    assert [v.file for v in found] == ["pkg/mod.py"]
    project_map = {"files": [{"path": "b.py", "top_level_functions": ["render"]}]}
    assert DuplicationChecker().check("def render():\n    pass\n", project_map, current_file=".//b.py") == []
    assert DependencyChecker(DEFAULT_LAYERS)._get_layer(".//src/views/a.py") == "views"


# ---------- FC-11: PascalCase does not accept a lowercase first letter ----------

@pytest.mark.parametrize("name", ["myClass", "myclass"])
def test_python_class_starting_lowercase_is_reported(name):
    found = _naming(NamingChecker({}), f"class {name}:\n    pass\n")
    assert [v.line for v in found] == [1] and name in found[0].message


def test_js_class_starting_lowercase_is_reported():
    found = _naming(NamingChecker({}, "javascript"), "class fooBar {}\n", "src/a.js")
    assert len(found) == 1 and "fooBar" in found[0].message


def test_pascal_class_is_fine():
    assert _naming(NamingChecker({}), "class MyClass:\n    pass\n") == []


# ---------- FC-13: naming.ignore written as a single string ----------

@pytest.mark.parametrize("ignore", ["legacyFunc", ["legacyFunc"], "legacy*"])
def test_ignore_as_string_or_list(ignore):
    checker = NamingChecker({"ignore": ignore})
    assert _naming(checker, "def legacyFunc():\n    pass\n") == []
    assert len(_naming(checker, "def otherFunc():\n    pass\n")) == 1


# ---------- FC-39: when the file-name rule is not snake_case, __init__/__main__/conftest/setup are still exempt ----------

@pytest.mark.parametrize("style", ["PascalCase", "kebab-case", "camelCase"])
@pytest.mark.parametrize("name", ["__init__.py", "__main__.py", "conftest.py", "setup.py"])
def test_special_python_file_names_are_exempt(style, name):
    checker = NamingChecker({"files": style})
    assert [v for v in checker.check("x = 1\n", f"pkg/{name}") if "file name" in v.message] == []


def test_non_exempt_file_name_is_still_checked():
    checker = NamingChecker({"files": "PascalCase"})
    assert any("file name" in v.message for v in checker.check("x = 1\n", "pkg/my_mod.py"))


# ---------- FC-40: module variables that get reassigned are not checked as constants ----------

@pytest.mark.parametrize("code", [
    "limit = 1\nfor limit in range(3):\n    pass\n",
    "limit = 1\nasync def f():\n    pass\nfor i in range(1):\n    for limit in range(2):\n        pass\n",
    "retries = 3\ntry:\n    pass\nexcept Exception:\n    retries = 0\n",
    "retries = 3\ntry:\n    pass\nexcept Exception:\n    pass\nelse:\n    retries = 1\n",
    "retries = 3\ntry:\n    pass\nfinally:\n    retries = 1\n",
    "mode = 'a'\nif True:\n    pass\nelse:\n    mode = 'b'\n",
    "mode = 'a'\nwhile False:\n    pass\nelse:\n    mode = 'b'\n",
    "mode = 'a'\nwith open(__file__) as f:\n    mode = 'b'\n",
    "count = 1\ncount += 1\n",
])
def test_reassigned_module_variables_are_not_constants(code):
    found = [v for v in NamingChecker({}).check(code, "pkg/mod.py") if "constant name" in v.message]
    assert found == []


def test_single_literal_assignment_is_still_a_constant():
    found = [v for v in NamingChecker({}).check("limit = 1\n", "pkg/mod.py") if "constant name" in v.message]
    assert len(found) == 1


# ---------- FC-41: violations are sorted by line number; names made only of underscores are not checked ----------

def test_python_naming_violations_sorted_by_line():
    code = ("class Box:\n"
            "    def BadMethod(self):\n"
            "        pass\n"
            "\n"
            "\n"
            "def BadFunction():\n"
            "    pass\n")
    lines = [v.line for v in NamingChecker({}).check(code, "pkg/mod.py")]
    assert lines == sorted(lines) and lines == [2, 6]


@pytest.mark.parametrize("code", ["_ = 1\n", "__ = 2\n", "def _(x):\n    return x\n", "class _:\n    pass\n"])
def test_underscore_only_names_are_not_checked(code):
    assert NamingChecker({}).check(code, "pkg/mod.py") == []


# ---------- FC-14: duplicate detection looks only at top-level functions (methods are excluded) ----------

def test_methods_in_other_files_are_not_duplicates():
    project_map = {"files": [{"path": "a.py", "functions": ["render"], "top_level_functions": []}]}
    assert DuplicationChecker().check("def render():\n    pass\n", project_map, current_file="b.py") == []


def test_top_level_functions_in_other_files_are_duplicates():
    project_map = {"files": [{"path": "a.py", "functions": ["render"], "top_level_functions": ["render"]}]}
    assert len(DuplicationChecker().check("def render():\n    pass\n", project_map, current_file="b.py")) == 1


def test_legacy_entries_without_top_level_list_use_functions():
    project_map = {"files": [{"path": "a.py", "functions": ["render"]}]}
    assert len(DuplicationChecker().check("def render():\n    pass\n", project_map, current_file="b.py")) == 1


# ---------- FC-15: the index and import context are rebuilt after project_map changes ----------

def test_duplication_index_rebuilt_for_new_project_map():
    checker = DuplicationChecker()
    code = "def foo():\n    pass\n"
    first = {"files": [{"path": "a.py", "top_level_functions": ["bar"]}]}
    assert checker.check(code, first, current_file="c.py") == []
    second = {"files": [{"path": "a.py", "top_level_functions": ["bar"]},
                        {"path": "b.py", "top_level_functions": ["foo"]}]}
    assert len(checker.check(code, second, current_file="c.py")) == 1
    # Files appended to the same list (the very one the index caches) must be seen too
    second["files"].append({"path": "d.py", "top_level_functions": ["foo"]})
    found = checker.check(code, second, current_file="c.py")
    assert len(found) == 1 and "d.py" in found[0].message


def test_dependency_context_rebuilt_for_new_project_map():
    checker = DependencyChecker([{"name": "repositories", "pattern": "lib/**"}])
    first = {"files": [{"path": "app/x.py"}]}
    assert checker.layer_of_import("app/x.py", "lib.db", first) == "unknown"
    second = {"files": [{"path": "app/x.py"}, {"path": "lib/db.py"}]}
    assert checker.layer_of_import("app/x.py", "lib.db", second) == "repositories"
    third = {"files": [{"path": "app/x.py"}]}
    assert checker.layer_of_import("app/x.py", "lib.db", third) == "unknown"
    third["files"].append({"path": "lib/db.py"})
    assert checker.layer_of_import("app/x.py", "lib.db", third) == "repositories"


# ---------- FC-16: the first matching layer in configuration order wins ----------

def test_first_configured_layer_wins():
    layers = [{"name": "core", "pattern": "src/**"}, {"name": "views", "pattern": "src/views/**"}]
    assert DependencyChecker(layers)._get_layer("src/views/a.py") == "core"
    assert DependencyChecker(list(reversed(layers)))._get_layer("src/views/a.py") == "views"


# ---------- FC-17: imports within a layer and a file importing itself are not cycles ----------

def test_imports_inside_one_layer_are_not_layer_edges(tmp_path):
    project_map = {"files": [{"path": "src/views/a.py"}, {"path": "src/views/b.py"}],
                   "imports": {"src/views/a.py": ["src.views.b"], "src/views/b.py": ["src.views.a"]}}
    checker = DependencyChecker(DEFAULT_LAYERS)
    assert checker.layer_edges(project_map) == []
    assert checker.detect_cycles(project_map) == []


def test_file_importing_itself_is_not_a_cycle(tmp_path):
    from headrace.core import CoreChecker
    project_map = {"files": [{"path": "a.py"}], "imports": {"a.py": ["a"]}}
    report = CoreChecker(tmp_path, "python", ConfigManager.DEFAULT_CONFIG, gitignore=None).get_dependency_report(project_map)
    assert report["file_cycles"] == [] and report["layer_cycles"] == [] and report["total_cycles"] == 0


def test_real_file_cycle_is_still_found(tmp_path):
    from headrace.core import CoreChecker
    project_map = {"files": [{"path": "a.py"}, {"path": "b.py"}], "imports": {"a.py": ["b"], "b.py": ["a"]}}
    report = CoreChecker(tmp_path, "python", ConfigManager.DEFAULT_CONFIG, gitignore=None).get_dependency_report(project_map)
    assert report["file_cycles"] == [["a.py", "b.py"]]


# ---------- FC-42: importing several names from the same layer on one line is reported once ----------

def test_one_violation_per_line_and_layer():
    project_map = {"files": [{"path": "src/views/v.py"}, {"path": "src/repositories/a.py"},
                             {"path": "src/repositories/b.py"}]}
    code = "from src.repositories import a, b\nfrom src.repositories import a as c\n"
    found = DependencyChecker(DEFAULT_LAYERS).check("src/views/v.py", code, project_map)
    assert [(v.line, v.type) for v in found] == [(1, "dependency"), (2, "dependency")]


# ---------- FC-27 / FC-36: size checks ----------

def _function(lines, prefix="def"):
    body = "".join("    x = %d\n" % i for i in range(lines - 1))
    return f"{prefix} work():\n{body}"


@pytest.mark.parametrize("prefix", ["def", "async def"])
def test_function_length_boundary(prefix):
    checker = SizeChecker({})
    assert checker.check(_function(50, prefix)) == []
    found = checker.check(_function(51, prefix))
    assert len(found) == 1 and "51 lines" in found[0].message


def test_async_methods_count_towards_class_size():
    methods = "".join(f"    async def m{i}(self):\n        pass\n" for i in range(21))
    found = SizeChecker({}).check("class Big:\n" + methods)
    assert len(found) == 1 and "21 methods" in found[0].message


def test_file_length_boundary():
    checker = SizeChecker({"max_file_lines": 5})
    assert checker.check_file_lines("x\n" * 5) == []
    assert len(checker.check_file_lines("x\n" * 6)) == 1


# ---------- FC-12 / FC-37: test coverage ----------

def _source(root, rel="pkg/mod.py"):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x = 1\n", encoding="utf-8")


def test_coverage_can_be_disabled(tmp_path):
    _source(tmp_path)
    assert TestCoverageChecker(tmp_path, "python", {"enabled": False}, gitignore=None).check("pkg/mod.py") == []
    assert len(TestCoverageChecker(tmp_path, "python", {"enabled": True}, gitignore=None).check("pkg/mod.py")) == 1


def test_coverage_disabled_through_rules_file(tmp_path):
    _source(tmp_path)
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("test_presence:\n  enabled: false\n", encoding="utf-8")
    result = Headrace(str(tmp_path), language="python").check_file("pkg/mod.py")
    assert not [v for v in result.violations if v.type == "test_presence"]


def test_stale_index_is_rebuilt(tmp_path):
    _source(tmp_path)
    checker = TestCoverageChecker(tmp_path, "python", gitignore=None)
    assert len(checker.check("pkg/mod.py")) == 1
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_mod.py").write_text("", encoding="utf-8")
    checker._index_time -= checker.INDEX_MAX_AGE + 1
    assert checker.check("pkg/mod.py") == []


def test_main_module_needs_no_test(tmp_path):
    _source(tmp_path, "pkg/__main__.py")
    assert TestCoverageChecker(tmp_path, "python", gitignore=None).check("pkg/__main__.py") == []


# ---------- FC-18: .pyx files in a Python project are not parsed as Python ----------

def test_cython_file_is_not_checked_in_python_project(tmp_path):
    (tmp_path / "fast.pyx").write_text("cdef int add(int a, int b):\n    return a + b\n", encoding="utf-8")
    assert not is_code_file("fast.pyx", "python")
    result = Headrace(str(tmp_path), language="python").check_file("fast.pyx")
    assert result.go_ahead and result.violations == []


@pytest.mark.parametrize("language,path", [("rust", "src/lib.rs"), ("go", "main.go")])
def test_other_project_languages_still_check_their_sources(language, path):
    assert is_code_file(path, language)


@pytest.mark.parametrize("language", ["python", "javascript", "typescript"])
def test_foreign_extensions_are_not_code_in_python_and_js_projects(language):
    assert not is_code_file("src/lib.rs", language)


# ---------- FC-43: conftest.py is a test file; glob character-class negation ----------

def test_conftest_is_a_test_file():
    assert is_test_path("conftest.py") and is_test_path("pkg/conftest.py")


def test_conftest_functions_are_not_duplicates():
    project_map = {"files": [{"path": "a.py", "top_level_functions": ["helper"]},
                             {"path": "conftest.py", "top_level_functions": ["fixture_maker"]}]}
    checker = DuplicationChecker()
    assert checker.check("def helper():\n    pass\n", project_map, current_file="conftest.py") == []
    assert checker.check("def fixture_maker():\n    pass\n", project_map, current_file="b.py") == []


@pytest.mark.parametrize("pattern", ["src/[!t]*/**", "src/[^t]*/**"])
def test_glob_character_class_negation(pattern):
    assert not glob_match(pattern, "src/tools/x.py")
    assert glob_match(pattern, "src/app/x.py")


# ---------- FC-38: truncation and count of the duplicate list ----------

def test_duplicate_message_lists_three_files_and_counts_the_rest():
    project_map = {"files": [{"path": f"m{i}.py", "top_level_functions": ["render"]} for i in range(5)]}
    found = DuplicationChecker().check("def render():\n    pass\n", project_map, current_file="z.py")
    assert len(found) == 1
    assert found[0].message.endswith("m0.py, m1.py, m2.py and others (5 files in all)"), found[0].message


def test_duplicate_message_without_suffix_for_three_or_fewer():
    project_map = {"files": [{"path": f"m{i}.py", "top_level_functions": ["render"]} for i in range(3)]}
    found = DuplicationChecker().check("def render():\n    pass\n", project_map, current_file="z.py")
    assert found[0].message.endswith("m0.py, m1.py, m2.py")
