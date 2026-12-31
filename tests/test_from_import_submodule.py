"""`from pkg import name` in the scan results: when `pkg.name` is a module or package of the project, the recorded
import is `pkg.name` and the file graph, the cycles and the layer edges follow it there; otherwise the recorded import
is `pkg`. The relative forms (`from .sub import mod`, `from . import mod`) follow the same rule."""
import pytest

from headrace import scanning
from headrace.dep_graph import build_dep_graph
from headrace.guard import Headrace
from headrace.python_scan import parse_python_source
from headrace.scanner import ProjectScanner
from _timing import fastest as _best
import _cache_tokens


def _project(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


MUTUAL = {"pkg/__init__.py": "", "pkg/a.py": "from pkg import b\n", "pkg/b.py": "from pkg import a\n"}


# ---------- what the parse records ----------

def test_the_parse_keeps_the_names_of_each_from_import():
    """Each from import that names what it imports: [index of its first record in imports, the number of its records
    there, the module with its leading dots, the names]; the imports themselves are the module strings"""
    symbols = parse_python_source("import os\n"
                                  "from pkg import a, b as c\n"
                                  "from .sub import mod\n"
                                  "from . import x, y\n"
                                  "from pkg import *\n"
                                  "from ..up.over import z\n")
    assert symbols[2] == ["os", "pkg", ".sub", ".x", ".y", "pkg", "..up.over"]
    assert symbols.from_imports == [[1, 1, "pkg", ["a", "b"]], [2, 1, ".sub", ["mod"]], [3, 2, ".", ["x", "y"]],
                                    [6, 1, "..up.over", ["z"]]]


def test_a_type_only_from_import_keeps_no_names():
    symbols = parse_python_source("from typing import TYPE_CHECKING\n"
                                  "if TYPE_CHECKING:\n    from pkg import a\n"
                                  "from pkg import b\n")
    assert symbols[2] == ["typing", "pkg"]
    assert symbols.from_imports == [[0, 1, "typing", ["TYPE_CHECKING"]], [1, 1, "pkg", ["b"]]]


# ---------- the recorded import ----------

@pytest.mark.parametrize("statement, files, recorded", [
    # a module of the project
    ("from pkg import b", {"pkg/__init__.py": "", "pkg/b.py": ""}, ["pkg.b"]),
    # a package of the project
    ("from pkg import sub", {"pkg/__init__.py": "", "pkg/sub/__init__.py": ""}, ["pkg.sub"]),
    # a name the package defines: the package, as before
    ("from pkg import helper", {"pkg/__init__.py": "def helper():\n    return 1\n"}, ["pkg"]),
    # names of both kinds: each module, and the package once for the others, in the order of the names
    ("from pkg import helper, b, other, c", {"pkg/__init__.py": "", "pkg/b.py": "", "pkg/c.py": ""},
     ["pkg", "pkg.b", "pkg.c"]),
    ("from pkg import b, helper", {"pkg/__init__.py": "", "pkg/b.py": ""}, ["pkg.b", "pkg"]),
    # a package without __init__.py
    ("from pkg import b", {"pkg/b.py": ""}, ["pkg.b"]),
    # a dotted module
    ("from pkg.sub import mod, thing", {"pkg/__init__.py": "", "pkg/sub/__init__.py": "", "pkg/sub/mod.py": ""},
     ["pkg.sub.mod", "pkg.sub"]),
    # the alias does not matter
    ("from pkg import b as other", {"pkg/__init__.py": "", "pkg/b.py": ""}, ["pkg.b"]),
    # everything of the package: the package
    ("from pkg import *", {"pkg/__init__.py": "", "pkg/b.py": ""}, ["pkg"]),
    # outside the project
    ("from os import path", {}, ["os"]),
    ("from requests import get, post", {}, ["requests"]),
    # import pkg.b is recorded as written, whether or not it is a module of the project
    ("import pkg.b, pkg.missing", {"pkg/__init__.py": "", "pkg/b.py": ""}, ["pkg.b", "pkg.missing"]),
])
def test_a_from_import_is_recorded_as_the_submodule_when_the_name_is_one(tmp_path, statement, files, recorded):
    root = _project(tmp_path, {**files, "main.py": statement + "\n"})
    assert ProjectScanner(root, "python", gitignore=None).scan()["imports"]["main.py"] == recorded


@pytest.mark.parametrize("statement, recorded", [
    ("from .sub import mod", [".sub.mod"]),
    ("from .sub import thing", [".sub"]),
    ("from .sub import mod, thing", [".sub.mod", ".sub"]),
    ("from ..pkg.sub import mod", ["..pkg.sub.mod"]),
    ("from .sub import *", [".sub"]),
])
def test_a_relative_from_import_with_a_module_follows_the_same_rule(tmp_path, statement, recorded):
    root = _project(tmp_path, {"pkg/__init__.py": "", "pkg/sub/__init__.py": "", "pkg/sub/mod.py": "",
                               "pkg/main.py": statement + "\n"})
    assert ProjectScanner(root, "python", gitignore=None).scan()["imports"]["pkg/main.py"] == recorded


def test_a_standard_library_name_is_never_followed(tmp_path):
    """A project directory named like a standard-library module is not what `from json import tool` reaches, as for
    every absolute import"""
    root = _project(tmp_path, {"json/__init__.py": "", "json/tool.py": "", "main.py": "from json import tool\n"})
    assert ProjectScanner(root, "python", gitignore=None).scan()["imports"]["main.py"] == ["json"]


def test_the_other_imports_of_the_file_keep_their_places(tmp_path):
    root = _project(tmp_path, {"pkg/__init__.py": "", "pkg/b.py": "", "pkg/c.py": "",
                               "main.py": ("import os\nfrom pkg import b, c\nimport sys\nfrom pkg import helper\n"
                                           "import re\n")})
    assert ProjectScanner(root, "python", gitignore=None).scan()["imports"]["main.py"] == \
        ["os", "pkg.b", "pkg.c", "sys", "pkg", "re"]


# ---------- the file graph and the cycles ----------

def test_two_files_importing_each_other_through_the_package_are_a_cycle(tmp_path):
    guard = Headrace(str(_project(tmp_path, MUTUAL)))
    project_map = guard.scan_project()
    assert project_map["imports"] == {"pkg/__init__.py": [], "pkg/a.py": ["pkg.b"], "pkg/b.py": ["pkg.a"]}
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [["pkg/a.py", "pkg/b.py"]] and report["total_cycles"] == 1
    assert 'subgraph cycle_1["File cycle 1"]' in guard.visualize("cycles")
    cycles = [s for s in guard.suggest_refactoring() if s["type"] == "circular_dependency"]
    assert [(s["kind"], s["cycle"]) for s in cycles] == [("file", ["pkg/a.py", "pkg/b.py"])]
    graph = build_dep_graph(str(tmp_path), language="python", project_map=project_map, gitignore=None)
    assert graph.detect_cycles() == [["pkg/a.py", "pkg/b.py"]]
    assert sorted((edge.source, edge.target) for edge in graph.edges) == [("pkg/a.py", "pkg/b.py"),
                                                                          ("pkg/b.py", "pkg/a.py")]


def test_the_edge_goes_to_the_submodule_only_and_to_the_package_for_its_own_names(tmp_path):
    root = _project(tmp_path, {"pkg/__init__.py": "def helper():\n    return 1\n", "pkg/b.py": "",
                               "one.py": "from pkg import b\n", "two.py": "from pkg import helper\n",
                               "three.py": "from pkg import b, helper\n"})
    guard = Headrace(str(root))
    edges = sorted(guard._checker.file_import_edges(guard.scan_project()))
    assert edges == [("one.py", "pkg/b.py"), ("three.py", "pkg/__init__.py"), ("three.py", "pkg/b.py"),
                     ("two.py", "pkg/__init__.py")]


# ---------- the layer edges ----------

LAYERS = ("layers:\n"
          "  - name: api\n    pattern: app/api_*.py\n"
          "  - name: core\n    pattern: app/core_*.py\n")


def test_the_layer_edge_goes_to_the_layer_of_the_submodule(tmp_path):
    """app/__init__.py is in no layer: the import of app.core_engine through the package is an edge to core"""
    root = _project(tmp_path, {".headrace/rules.yaml": LAYERS, "app/__init__.py": "",
                               "app/api_page.py": "from app import core_engine\n",
                               "app/core_engine.py": "from app import api_page\n"})
    guard = Headrace(str(root))
    project_map = guard.scan_project()
    assert guard.dep_checker.layer_edges(project_map) == [("api", "core"), ("core", "api")]
    report = guard.get_dependency_report()
    assert report["layer_cycles"] == [["api", "core"]]
    assert report["file_cycles"] == [["app/api_page.py", "app/core_engine.py"]]


def test_a_name_of_the_package_gives_the_layer_of_the_package(tmp_path):
    root = _project(tmp_path, {".headrace/rules.yaml": LAYERS + "  - name: base\n    pattern: app/__init__.py\n",
                               "app/__init__.py": "def helper():\n    return 1\n",
                               "app/api_page.py": "from app import helper\n", "app/core_engine.py": ""})
    guard = Headrace(str(root))
    assert guard.dep_checker.layer_edges(guard.scan_project()) == [("api", "base")]


def test_a_bare_relative_import_follows_the_same_rule(tmp_path):
    """from . import name is recorded as .name when name is a module or package, and as . (the package, its
    __init__.py) for a name the package defines, once per statement"""
    root = _project(tmp_path, {"pkg/__init__.py": "VERSION = 1\nfrom . import b, main\n", "pkg/b.py": "",
                               "pkg/sub/__init__.py": "", "pkg/sub/deep.py": "from .. import b, VERSION\n",
                               "pkg/main.py": "from . import b, VERSION\nfrom . import sub\n"})
    guard = Headrace(str(root))
    project_map = guard.scan_project()
    assert project_map["imports"]["pkg/main.py"] == [".b", ".", ".sub"]
    assert project_map["imports"]["pkg/sub/deep.py"] == ["..b", ".."]
    edges = sorted(guard._checker.file_import_edges(project_map))
    assert edges == [("pkg/__init__.py", "pkg/b.py"), ("pkg/__init__.py", "pkg/main.py"),
                     ("pkg/main.py", "pkg/__init__.py"), ("pkg/main.py", "pkg/b.py"),
                     ("pkg/main.py", "pkg/sub/__init__.py"), ("pkg/sub/deep.py", "pkg/__init__.py"),
                     ("pkg/sub/deep.py", "pkg/b.py")]
    assert guard.get_dependency_report()["file_cycles"] == [["pkg/__init__.py", "pkg/main.py"]]


def test_the_exported_graph_links_the_two_files(tmp_path):
    import json
    root = _project(tmp_path, MUTUAL)
    Headrace(str(root)).sync("export")
    graph = json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    links = sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")
    assert links == [("pkg/a.py", "pkg/b.py"), ("pkg/b.py", "pkg/a.py")]


def test_the_report_counts_the_recorded_imports(tmp_path):
    """total_imports counts the records: one statement that names two modules and a name of the package is three"""
    root = _project(tmp_path, {"pkg/__init__.py": "", "pkg/a.py": "", "pkg/b.py": "",
                               "main.py": "from pkg import a, b, helper\n"})
    assert Headrace(str(root)).get_dependency_report()["total_imports"] == 3


# ---------- time ----------


@pytest.mark.parametrize("shape, small", [("statements", 30_000), ("names", 5_000)])
def test_recording_the_imports_takes_linear_time(shape, small):
    """Four times the from imports of one file (as many statements of two modules each, or as many names in one
    statement) in at most 8 times the time, the fastest of 5 runs, the baseline counted as at least 100 ms (mutants:
    the records replaced in place statement by statement, the names of a statement looked up in a list)"""
    from headrace.python_scan import recorded_imports

    def run(count):
        if shape == "statements":
            imports = ["pkg"] * count
            names = [[index, 1, "pkg", [f"m{index}", f"n{index}"]] for index in range(count)]
        else:
            imports = ["pkg"]
            names = [[0, 1, "pkg", [f"m{index}" for index in range(count)]]]
        return lambda: recorded_imports(imports, names, lambda module: True)

    assert len(run(small)()) == (2 * small if shape == "statements" else small)
    assert _best(run(4 * small)) <= 8 * max(_best(run(small)), 0.1)

# ---------- the scan keeps up with the project ----------

def test_a_module_added_later_changes_the_record_of_the_unchanged_importer(tmp_path):
    root = _project(tmp_path, {"pkg/__init__.py": "", "main.py": "from pkg import b\n"})
    guard = Headrace(str(root))
    assert guard.project_map["imports"]["main.py"] == ["pkg"]
    (root / "pkg" / "b.py").write_text("", encoding="utf-8")
    assert guard.project_map["imports"]["main.py"] == ["pkg.b"]
    (root / "pkg" / "b.py").unlink()
    assert guard.project_map["imports"]["main.py"] == ["pkg"]


def test_the_caches_keep_the_names(tmp_path):
    """A second process reads the incremental cache, and a second parallel scan the per-file cache: both still follow
    the names (mutant: the names left out of the cache records)"""
    import os
    import time
    root = _project(tmp_path, MUTUAL)
    past = time.time() - 3600
    for rel in MUTUAL:
        os.utime(root / rel, (past, past))
    expected = {"pkg/__init__.py": [], "pkg/a.py": ["pkg.b"], "pkg/b.py": ["pkg.a"]}
    first = scanning.ProjectScanning(root, "python", gitignore=None)
    assert first.project_map["imports"] == expected
    second = scanning.ProjectScanning(root, "python", gitignore=None)
    parsed = []
    original = second._scanner.parse_path
    second._scanner.parse_path = lambda path: parsed.append(path) or original(path)
    assert second.project_map["imports"] == expected and parsed == []
    parallel = scanning.ProjectScanning(root, "python", gitignore=None)
    assert parallel.scan_parallel()["imports"] == expected
    again = scanning.ProjectScanning(root, "python", gitignore=None)
    assert again.scan_parallel()["imports"] == expected
    assert again.get_performance_stats()["parallel"]["cache_hits"] == len(MUTUAL)


def test_entries_of_an_earlier_program_are_parsed_again(tmp_path):
    """A cache an earlier program wrote holds Python entries without the names of their from imports, and is not reused"""
    import os
    import time
    from headrace import scanner
    root = _project(tmp_path, MUTUAL)
    past = time.time() - 3600
    for rel in MUTUAL:
        os.utime(root / rel, (past, past))
    current = scanner.parse_python_source

    def earlier(content, filename="<unknown>"):
        symbols = current(content, filename)
        symbols.from_imports = []
        return symbols

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(scanner, "parse_python_source", earlier)
        for earlier_map in (scanning.ProjectScanning(root, "python", gitignore=None).project_map,
                            scanning.ProjectScanning(root, "python", gitignore=None).scan_parallel()):
            assert earlier_map["imports"]["pkg/a.py"] == ["pkg"]
    for project_map in (scanning.ProjectScanning(root, "python", gitignore=None).project_map,
                        scanning.ProjectScanning(root, "python", gitignore=None).scan_parallel()):
        assert project_map["imports"]["pkg/a.py"] == ["pkg.b"]
