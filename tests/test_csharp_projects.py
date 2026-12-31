"""The C# project index interface (csharp_projects.CsharpProjectIndex) as the test-file check reads it.

The index takes the JSON-ready project model of the scan results' csharp_projects:
{"projects": {project directory: {"name", "references", "test", "global_usings"}}, "files": {path: project
directory}}. project_of(path) gives a file's project directory (None for a file the model does not hold); is_test(path)
is the one test predicate of the resolver, duplicate detection and the test-file check: the file's project is a test
project, or its path matches the C# path rule (csharp_symbols.is_csharp_test_path); test_projects lists the directories
of the test projects. Reading the project files and the reference graph (visible, compile_together) are the project
index's own part and are not exercised here.
"""
import ast
from pathlib import Path

import pytest

from headrace.csharp_projects import CsharpProjectIndex

MODEL = {
    "projects": {
        "src/App": {"name": "App", "references": [], "test": False, "global_usings": []},
        "src/App.Checks": {"name": "App.Checks", "references": ["src/App"], "test": True, "global_usings": []},
        "": {"name": "", "references": [], "test": False, "global_usings": []},
    },
    "files": {"src/App/Order.cs": "src/App", "src/App.Checks/OrderChecks.cs": "src/App.Checks",
              "src/App.Checks/Helpers/Builder.cs": "src/App.Checks", "tools/Gen.cs": "",
              "test/TestDummies/Dummy.cs": "src/App"},
}


def test_project_of():
    index = CsharpProjectIndex(MODEL)
    assert index.project_of("src/App/Order.cs") == "src/App"
    assert index.project_of("tools/Gen.cs") == ""
    assert index.project_of("elsewhere/X.cs") is None


@pytest.mark.parametrize("path, expected", [
    ("src/App/Order.cs", False), ("src/App.Checks/OrderChecks.cs", True), ("src/App.Checks/Helpers/Builder.cs", True),
    ("tools/Gen.cs", False), ("test/TestDummies/Dummy.cs", True), ("elsewhere/X.cs", False),
    ("elsewhere/XTests.cs", True),
])
def test_is_test_is_the_project_or_the_path_rule(path, expected):
    assert CsharpProjectIndex(MODEL).is_test(path) is expected


def test_test_projects():
    assert CsharpProjectIndex(MODEL).test_projects == frozenset({"src/App.Checks"})


@pytest.mark.parametrize("model", [{}, {"projects": None, "files": None}, {"projects": {"a": "x"}, "files": {"b": 1}}])
def test_a_missing_or_malformed_model_holds_no_project(model):
    index = CsharpProjectIndex(model)
    assert index.project_of("a/X.cs") is None and index.test_projects == frozenset()
    assert index.is_test("a/X.cs") is False and index.is_test("a/XTests.cs") is True


# The modules of the C# project model: csharp_projects and the modules split out of it (the MSBuild reader, the
# resolution, the index)
_PROJECT_MODULES = ("csharp_projects.py", "msbuild.py", "csharp_resolve.py", "csharp_index.py")


def test_the_module_imports_only_the_logger_the_extension_table_csharp_symbols_and_expat():
    """The XML reader of the project files is expat (xml.parsers.expat: a streaming parser, no tree, no recursion),
    whose DTD handlers refuse the file; it lives in msbuild.py, split out of csharp_projects.py, and the modules of
    the project model import only each other besides these (and cycle_search, the closure walk csharp_index shares
    with the Swift module index since hygiene-1c, budgets, the one table of what may be built, whose PrefixIndex
    keeps the root namespaces: repair line R-E, and repository_files, the one reader of a file the repository names,
    which msbuild reads a project file through (line R-C), and project_paths, the one judge of a path written in a
    file (K2 line 3)); mutant: import xml.etree"""
    package = Path(__file__).resolve().parents[1] / "src" / "headrace"
    family = {name[:-3] for name in _PROJECT_MODULES}
    for name in _PROJECT_MODULES:
        source = (package / name).read_text(encoding="utf-8")
        imported = {node.module for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ImportFrom)}
        plain = [alias.name for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Import)
                 for alias in node.names]
        assert imported <= {"log", "languages", "csharp_symbols", "cycle_search", "budgets", "typing", "xml.parsers",
                            "repository_files", "project_paths"} | family, name
        assert all(item in ("re", "os", "posixpath") for item in plain), name
    reader = ast.parse((package / "msbuild.py").read_text(encoding="utf-8"))
    assert "xml.parsers" in {node.module for node in ast.walk(reader) if isinstance(node, ast.ImportFrom)}


# The two memoized walks up the directory tree, lifted out of build_project_model (self-compliance design E-rest,
# section 5); read through the module, so each test fails on its own
PROPS = '<Project><PropertyGroup><LangVersion>latest</LangVersion></PropertyGroup></Project>'


def test_the_nearest_props_file_is_read_once_and_remembered_for_each_directory_on_the_way(tmp_path):
    """Planted change: only the directory asked for remembered"""
    from headrace import csharp_projects
    (tmp_path / "a" / "b" / "c").mkdir(parents=True)
    (tmp_path / "a" / "Directory.Build.props").write_text(PROPS, encoding="utf-8")
    cache = {}
    facts = csharp_projects._nearest_props(tmp_path, "a/b/c", cache, {})
    assert facts.properties == [("LangVersion", "latest", ())]
    assert cache == {"a/b/c": facts, "a/b": facts, "a": facts}
    assert csharp_projects._nearest_props(tmp_path, "a/b", cache, {}) is facts
    assert csharp_projects._nearest_props(tmp_path, "", cache, {}) is None and cache[""] is None


def test_the_listing_decides_whether_a_directory_holds_a_props_file(tmp_path):
    """Planted change: the disk asked although the listing says the directory holds none"""
    from headrace import csharp_projects
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "Directory.Build.props").write_text(PROPS, encoding="utf-8")
    cache = {}
    assert csharp_projects._nearest_props(tmp_path, "a", cache, {"a": False, "": False}) is None
    assert cache == {"a": None, "": None}


def test_the_project_directories_above_a_directory_are_listed_nearest_first_and_remembered():
    """Planted change: the directories listed farthest first"""
    from headrace import csharp_projects
    chains, compiles = {}, {"": object(), "src/App": object()}
    assert csharp_projects._chain_of("src/App/Models", chains, compiles) == ["src/App", ""]
    assert chains == {"": [""], "src": [""], "src/App": ["src/App", ""], "src/App/Models": ["src/App", ""]}
    assert csharp_projects._chain_of("src/Lib", chains, compiles) == [""]
    assert chains["src/Lib"] == [""]
