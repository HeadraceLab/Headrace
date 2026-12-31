"""The layer of an import is the layer of the file it resolves to (the round of 2026-11-12, D1).

`from module import name` gives the layer check two candidate modules: `module.name` (a submodule) and `module`.
When `module.name` resolves to a scanned project file, that file decides; otherwise, when `module` is a module file,
that file does (the name can only be one of its members): the import gets the file's layer, or none when the file is
in no layer. A name imported from a package (`module/__init__.py`) has tests of its own in
tests/test_layer_of_package_member.py. Candidate paths are derived from both candidates, in their order, only when
neither resolves (the pre-write step: a module that does not exist yet gets the layer its future path matches).

Before, the derived path of `module.name` (`module/name.py`) was matched against the layer patterns before `module`
was resolved. A pattern of a later layer that matched that path gave the import its layer although `module` is a
scanned file of another layer: an error for an import the rules allow when the importer's layer forbids the later
layer, and no error for an import the rules forbid when it forbids the real one.

- the 21 neighbouring shapes, one scratch project each, through Headrace.check_file (ten of them changed);
- a resolved file that is in no layer decides as well, and so does the package a relative name is imported from;
- the pre-write case keeps its derived-path layer;
- the command line, pre_flight_check, check_dependency, and dependency_report agree on shapes 01 and 14;
  check_dependency judges a dotted target whose last part is a name of the module (app.low.f, .low.f) by the
  module's file;
- Headrace's own source under seven layers, the last of them a catch-all, has no dependency finding;
- the check stays linear in the number of imports of a file;
- CONFIG.md, "Determining the target layer", states the order in four steps.
"""
import re
import shutil
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.tools.check_tools import CheckDependencyTool, PreFlightCheckTool
from headrace.tools.visualization_tools import DependencyReportTool
from _timing import fastest

ROOT = Path(__file__).resolve().parents[1]
SRC_PACKAGE = ROOT / "src" / "headrace"

NARROW_FIRST = """layers:
  - name: low
    pattern: [app/low.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""
WIDE_FIRST = """layers:
  - name: rest
    pattern: app/**
  - name: low
    pattern: [app/low.py, app/low_*.py]
    forbidden_dependencies: [rest]
"""
ONE_LEVEL = """layers:
  - name: low
    pattern: [app/low.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/*.py
"""
PACKAGE_FILE = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""
PACKAGE_DIRECTORY = """layers:
  - name: low
    pattern: [app/lowpkg/**, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""
# The mirror image: the importer is in the wide layer and the real target in a narrow layer it must not use
WIDE_FORBIDS_NARROW = """layers:
  - name: low
    pattern: [app/low.py]
  - name: rest
    pattern: app/**
    forbidden_dependencies: [low]
"""
# One file of app/core is a layer of its own, ahead of the layer of the directory
CARVE_OUT = """layers:
  - name: contracts
    pattern: app/core/contracts.py
  - name: core
    pattern: app/core/**
  - name: api
    pattern: app/api/**
    forbidden_dependencies: [core]
"""
# models.py and views.py in each app directory, matched by file patterns with a wildcard, and a catch-all behind
PER_APP = """layers:
  - name: models
    pattern: src/*/models.py
    forbidden_dependencies: [views]
  - name: views
    pattern: src/*/views.py
    forbidden_dependencies: [other]
  - name: other
    pattern: src/**
"""
PER_APP_NO_CATCH_ALL = """layers:
  - name: models
    pattern: src/*/models.py
    forbidden_dependencies: [views]
  - name: views
    pattern: src/*/views.py
"""

LOW = "def f():\n    return 1\n"
BASE = {"app/__init__.py": "", "app/low.py": LOW}
PACKAGE = {"app/__init__.py": "", "app/lowpkg/__init__.py": LOW}
CORE = {"app/__init__.py": "", "app/core/__init__.py": "", "app/api/__init__.py": "",
        "app/core/contracts.py": "class Port:\n    pass\n"}
SHOP = {"src/shop/__init__.py": "",
        "src/shop/models.py": "from .views import render\n\n\nclass Product:\n    pass\n",
        "src/shop/views.py": "from .models import Product\n\n\ndef render():\n    return Product\n"}


def _forbidden(source: str, target: str, statement: str) -> str:
    return f"dependency from the '{source}' layer on the '{target}' layer is forbidden ({statement})"


# shape: (rules, files, importer, the dependency violations of the importer as (line, message))
SHAPES = {
    "01-from-dot-module-import-name": (
        NARROW_FIRST, {"app/low.py": LOW, "app/low_b.py": "from .low import f\n"}, "app/low_b.py", []),
    "02-from-absolute-module-import-name": (
        NARROW_FIRST, {**BASE, "app/low_b.py": "from app.low import f\n"}, "app/low_b.py", []),
    "03-from-dot-import-module": (
        NARROW_FIRST, {**BASE, "app/low_b.py": "from . import low\n"}, "app/low_b.py", []),
    "04-import-module": (
        NARROW_FIRST, {**BASE, "app/low_b.py": "import app.low\n"}, "app/low_b.py", []),
    "05-from-dot-module-import-star": (
        NARROW_FIRST, {**BASE, "app/low_b.py": "from .low import *\n"}, "app/low_b.py", []),
    "06-import-inside-a-function": (
        NARROW_FIRST, {**BASE, "app/low_b.py": "def g():\n    from .low import f\n    return f\n"}, "app/low_b.py", []),
    "07-wide-layer-first": (
        WIDE_FIRST, {**BASE, "app/low_b.py": "from .low import f\n"}, "app/low_b.py", []),
    "08-second-layer-one-level-deep": (
        ONE_LEVEL, {**BASE, "app/low_b.py": "from .low import f\n"}, "app/low_b.py", []),
    "09-package-with-a-file-pattern": (
        PACKAGE_FILE, {**PACKAGE, "app/low_b.py": "from .lowpkg import f\n"}, "app/low_b.py", []),
    "10-package-with-a-directory-pattern": (
        PACKAGE_DIRECTORY, {**PACKAGE, "app/low_b.py": "from .lowpkg import f\n"}, "app/low_b.py", []),
    "11-absolute-package-with-a-file-pattern": (
        PACKAGE_FILE, {**PACKAGE, "app/low_b.py": "from app.lowpkg import f\n"}, "app/low_b.py", []),
    "12-from-dot-import-package": (
        PACKAGE_FILE, {**PACKAGE, "app/low_b.py": "from . import lowpkg\n"}, "app/low_b.py", []),
    "13-import-package": (
        PACKAGE_FILE, {**PACKAGE, "app/low_b.py": "import app.lowpkg\n"}, "app/low_b.py", []),
    "14-forbidden-from-dot-module-import-name": (
        WIDE_FORBIDS_NARROW, {**BASE, "app/high.py": "from .low import f\n"}, "app/high.py",
        [(1, _forbidden("rest", "low", "from .low import f"))]),
    "15-forbidden-from-dot-import-module": (
        WIDE_FORBIDS_NARROW, {**BASE, "app/high.py": "from . import low\n"}, "app/high.py",
        [(1, _forbidden("rest", "low", "from . import low"))]),
    "16-forbidden-from-absolute-module-import-name": (
        WIDE_FORBIDS_NARROW, {**BASE, "app/high.py": "from app.low import f\n"}, "app/high.py",
        [(1, _forbidden("rest", "low", "from app.low import f"))]),
    "17-carve-out-import-name": (
        CARVE_OUT, {**CORE, "app/api/handler.py": "from ..core.contracts import Port\n"}, "app/api/handler.py", []),
    "18-carve-out-import-module": (
        CARVE_OUT, {**CORE, "app/api/handler.py": "from ..core import contracts\n"}, "app/api/handler.py", []),
    "19-per-app-views-import-a-model": (PER_APP, SHOP, "src/shop/views.py", []),
    "20-per-app-models-import-a-view": (
        PER_APP, SHOP, "src/shop/models.py", [(1, _forbidden("models", "views", "from .views import render"))]),
    "21-per-app-without-catch-all": (
        PER_APP_NO_CATCH_ALL, SHOP, "src/shop/models.py",
        [(1, _forbidden("models", "views", "from .views import render"))]),
}


def _project(root: Path, rules: str, files: dict) -> Path:
    for rel, text in {".headrace/rules.yaml": rules, **files}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _dependencies(guard: Headrace, rel: str) -> list:
    return [(v.line, v.message) for v in guard.check_file(rel).violations if v.type == "dependency"]


def _shape(number: str) -> tuple:
    (name,) = [name for name in SHAPES if name.startswith(number + "-")]
    return SHAPES[name]


# ---------- The 21 shapes ----------

@pytest.mark.parametrize("name", list(SHAPES))
def test_an_import_gets_the_layer_of_the_file_it_resolves_to(tmp_path, name):
    """Each shape in a scratch project of its own: a name imported from a scanned module or package is judged by
    that module's file (01, 02, 06, 09, 11, 17, 19: no error; 14, 16, 20: the error the rules ask for), and the
    shapes whose first candidate resolves stay as they were. Mutant: the derived path of module.name matched before
    module is resolved"""
    rules, files, importer, expected = SHAPES[name]
    assert _dependencies(Headrace(str(_project(tmp_path, rules, files))), importer) == expected


# ---------- The resolved file decides, in a layer or not ----------

# The derived path of .low.f (app/low/f.py) matches the second layer; app/low.py itself is in no layer
RESOLVED_IN_NO_LAYER = """layers:
  - name: top
    pattern: app/top.py
    forbidden_dependencies: [deep]
  - name: deep
    pattern: app/*/*.py
"""


@pytest.mark.parametrize("statement", ["from .low import f", "from app.low import f"])
def test_a_resolved_file_in_no_layer_gives_the_import_no_layer(tmp_path, statement):
    """app/low.py is scanned and matches no layer pattern: the import has no layer, and the layer whose pattern
    matches the derived path app/low/f.py is not consulted"""
    root = _project(tmp_path, RESOLVED_IN_NO_LAYER, {**BASE, "app/top.py": statement + "\n"})
    assert _dependencies(Headrace(str(root)), "app/top.py") == []


# The __init__.py of the package is a layer of its own ahead of the directory's layer
PACKAGE_FILE_FORBIDDEN = """layers:
  - name: facade
    pattern: app/__init__.py
  - name: rest
    pattern: app/**
    forbidden_dependencies: [facade]
"""


def test_a_name_of_the_importers_package_is_judged_by_its_init_file(tmp_path):
    """from . import f, where f is a function app/__init__.py defines and app/f.py does not exist: .f resolves to no
    file and . resolves to app/__init__.py, whose layer decides; check_dependency gives the target .f the same"""
    files = {"app/__init__.py": LOW, "app/high.py": "from . import f\n"}
    guard = Headrace(str(_project(tmp_path, PACKAGE_FILE_FORBIDDEN, files)))
    assert _dependencies(guard, "app/high.py") == [(1, _forbidden("rest", "facade", "from . import f"))]
    verdict = CheckDependencyTool().execute_tool(guard, {"source": "app/high.py", "target": ".f"})
    assert (verdict["target_layer"], verdict["is_forbidden"]) == ("facade", True)


# ---------- The pre-write case: no candidate resolves ----------

@pytest.mark.parametrize("statement", ["from app.newmod import thing", "from .newmod import thing"])
def test_a_module_that_does_not_exist_yet_keeps_its_derived_layer(tmp_path, statement):
    """app/newmod.py does not exist: neither app.newmod.thing nor app.newmod resolves, so candidate paths are
    derived, and app/newmod/thing.py matches the second layer"""
    root = _project(tmp_path, NARROW_FIRST, {**BASE, "app/low_b.py": statement + "\n"})
    assert _dependencies(Headrace(str(root)), "app/low_b.py") == [(1, _forbidden("low", "rest", statement))]


NEW_MODULE_LAYER = """layers:
  - name: low
    pattern: [app/low.py, app/low_*.py]
    forbidden_dependencies: [new]
  - name: new
    pattern: app/newmod.py
"""


def test_derived_paths_are_tried_in_the_order_of_the_candidates(tmp_path):
    """No candidate resolves: the derived paths of app.newmod.thing match no layer, those of app.newmod (app/newmod.py)
    match the second layer. With a catch-all behind it, the derived path of the first candidate matches first"""
    files = {**BASE, "app/low_b.py": "from app.newmod import thing\n"}
    root = _project(tmp_path / "plain", NEW_MODULE_LAYER, files)
    assert _dependencies(Headrace(str(root)), "app/low_b.py") == [
        (1, _forbidden("low", "new", "from app.newmod import thing"))]
    behind = _project(tmp_path / "behind", NEW_MODULE_LAYER + "  - name: rest\n    pattern: app/**\n", files)
    assert _dependencies(Headrace(str(behind)), "app/low_b.py") == []


def test_code_that_is_not_written_yet_is_judged_the_same(tmp_path):
    """pre_flight_check for a file that does not exist yet: a name imported from a scanned module is judged by that
    module's file, and a name imported from a module that does not exist yet by the derived path"""
    guard = Headrace(str(_project(tmp_path, NARROW_FIRST, BASE)))
    tool = PreFlightCheckTool()

    def messages(code):
        result = tool.execute_tool(guard, {"file_path": "app/low_new.py", "code": code})
        return [v["message"] for v in result["violations"] if v["type"] == "dependency"]

    assert messages("from .low import f\n") == []
    assert messages("from .newmod import thing\n") == [_forbidden("low", "rest", "from .newmod import thing")]


# ---------- The entry points agree ----------

def _run(monkeypatch, capsys, root: Path, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def _diagram(mermaid: str):
    """({path: the subgraph (layer) that holds its node}, [(importer path, imported path)]) of a dependency diagram"""
    layers, paths, edges, layer = {}, {}, [], None
    for line in mermaid.splitlines():
        text = line.strip()
        if text.startswith("subgraph "):
            layer = text[len("subgraph "):]
        elif text == "end":
            layer = None
        node = re.fullmatch(r'(\w+)\["(.+)"\]', text)
        if node:
            paths[node[1]] = node[2]
            layers[node[2]] = layer
        edge = re.fullmatch(r"(\w+) --> (\w+)", text)
        if edge:
            edges.append((paths[edge[1]], paths[edge[2]]))
    return layers, edges


@pytest.mark.parametrize("number, forbidden", [("01", False), ("14", True)])
def test_the_entry_points_agree_on_the_layer_of_the_import(tmp_path, monkeypatch, capsys, number, forbidden):
    """Shapes 01 and 14: the command line, pre_flight_check, check_dependency (the module, and the module with the
    imported name appended, relative and absolute), and the diagram of dependency_report all place the import in the
    layer of app/low.py"""
    rules, files, importer, expected = _shape(number)
    root = _project(tmp_path, rules, files)
    messages = [message for _, message in expected]

    code, out = _run(monkeypatch, capsys, root, "check", importer)
    assert [line.split(") ", 1)[1] for line in out.splitlines() if "[dependency]" in line] == messages
    assert code == (1 if forbidden else 0)

    guard = Headrace(str(root))
    gate = PreFlightCheckTool().execute_tool(guard, {"file_path": importer, "code": files[importer]})
    assert [v["message"] for v in gate["violations"] if v["type"] == "dependency"] == messages
    assert gate["go_ahead"] is not forbidden

    for target in (".low", "app.low", ".low.f", "app.low.f"):
        verdict = CheckDependencyTool().execute_tool(guard, {"source": importer, "target": target})
        assert (verdict["target_layer"], verdict["is_forbidden"]) == ("low", forbidden), target

    layers, edges = _diagram(DependencyReportTool().execute_tool(guard, {})["visualization"])
    assert edges == [(importer, "app/low.py")]
    assert layers["app/low.py"] == "low"


# ---------- check_dependency: a dotted target ----------

def test_check_dependency_judges_a_module_target_by_its_own_file(tmp_path):
    """A dotted target that is a module keeps the layer of its own file, whatever the layer of the package's
    __init__.py"""
    files = {**CORE, "app/api/handler.py": "x = 1\n"}
    guard = Headrace(str(_project(tmp_path, CARVE_OUT, files)))
    for target, layer in (("app.core.contracts", "contracts"), ("..core.contracts", "contracts"),
                          ("app.core.contracts.Port", "contracts"), ("..core.contracts.Port", "contracts"),
                          ("app.core", "core"), ("..core", "core")):
        verdict = CheckDependencyTool().execute_tool(guard, {"source": "app/api/handler.py", "target": target})
        assert (verdict["target_layer"], verdict["is_forbidden"]) == (layer, layer == "core"), target


def test_check_dependency_keeps_the_derived_layer_of_a_module_that_does_not_exist_yet(tmp_path):
    """The part before the last name resolves to no project file (app/newmod.py does not exist): the target keeps
    the layer of its own derived path"""
    guard = Headrace(str(_project(tmp_path, NARROW_FIRST, {**BASE, "app/low_b.py": "x = 1\n"})))
    for target in ("app.newmod.thing", ".newmod.thing"):
        verdict = CheckDependencyTool().execute_tool(guard, {"source": "app/low_b.py", "target": target})
        assert (verdict["target_layer"], verdict["is_forbidden"]) == ("rest", True), target


# ---------- Headrace's own source ----------

# Seven layers over this repository: a family of modules split out of one, matched file by file ahead of the
# catch-all layer of the package
OWN_LAYERS = """layers:
  - name: masking
    pattern: [src/headrace/languages.py, src/headrace/language_*.py, src/headrace/js_masking.py, src/headrace/source_masking.py,
              src/headrace/masking_*.py, src/headrace/log.py, src/headrace/visible.py]
    forbidden_dependencies: [checkers, scanning, tools, entry, engine, tests]
  - name: checkers
    pattern: src/headrace/checkers/**
    forbidden_dependencies: [tools, entry]
  - name: scanning
    pattern: src/headrace/scan_entries/**
    forbidden_dependencies: [tools, entry]
  - name: tools
    pattern: src/headrace/tools/**
    forbidden_dependencies: [entry]
  - name: entry
    pattern: [src/headrace/cli*.py, src/headrace/__main__.py, src/headrace/mcp_*.py]
  - name: engine
    pattern: src/headrace/**
    forbidden_dependencies: [tools, entry]
  - name: tests
    pattern: tests/**
"""


def test_headrace_own_source_has_no_dependency_finding_under_a_catch_all_layer(tmp_path):
    """A copy of this package with the seven layers: every file of the masking family imports names from the other
    files of the family, and none of those imports is placed in the catch-all layer behind it"""
    shutil.copytree(SRC_PACKAGE, tmp_path / "src" / "headrace", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    guard = Headrace(str(_project(tmp_path, OWN_LAYERS, {})), language="python")
    paths = sorted(entry["path"] for entry in guard.project_map["files"])
    family = [path for path in paths if guard.dep_checker.layer_of(path) == "masking"]
    assert "src/headrace/masking_lexicon.py" in family and "src/headrace/source_masking.py" in family
    assert len(paths) > 150
    assert [(path, found) for path in paths for found in _dependencies(guard, path)] == []


# ---------- Linear in the number of imports ----------

def test_each_candidate_is_asked_for_a_file_once(tmp_path, monkeypatch):
    """Two candidates, two questions to the resolver, whether the second one resolves (a name of a scanned module)
    or neither does (a module that does not exist yet): the derived step asks for no file again"""
    from headrace.sync import ImportResolver
    asked = []
    real = ImportResolver.resolve

    def counting(self, importer, imp):
        asked.append(imp)
        return real(self, importer, imp)

    code = "from .low import f\nfrom .newmod import thing\n"
    guard = Headrace(str(_project(tmp_path, NARROW_FIRST, {**BASE, "app/low_b.py": code})))
    project_map = guard.project_map
    monkeypatch.setattr(ImportResolver, "resolve", counting)
    found = guard.dep_checker.check("app/low_b.py", code, project_map)
    assert [(v.line, v.message) for v in found] == [(2, _forbidden("low", "rest", "from .newmod import thing"))]
    assert asked == [".low.f", ".low", ".newmod.thing", ".newmod"]


def _fastest(guard: Headrace, rel: str) -> float:
    def run():
        assert _dependencies(guard, rel) == []
    return fastest(run)


def test_the_layer_check_stays_linear_in_the_imports_of_a_file(tmp_path):
    """Every import names a function of a scanned module, so both candidates are asked for a file: four times the
    imports (6,000 and 24,000) take about four times as long (five runs, the fastest, floor 100 ms)"""
    modules = {f"app/m{i}.py": LOW for i in range(40)}
    files = {**BASE, **modules}
    for name, count in (("app/low_small.py", 6000), ("app/low_large.py", 24000)):
        files[name] = "".join(f"from .m{i % 40} import f as f{i}\n" for i in range(count))
    rules = NARROW_FIRST.replace("app/low_*.py", "app/low_*.py, app/m*.py")
    guard = Headrace(str(_project(tmp_path, rules, files)))
    small = _fastest(guard, "app/low_small.py")
    large = _fastest(guard, "app/low_large.py")
    assert large < 8 * max(small, 0.1), (small, large)


# ---------- CONFIG.md ----------

def _target_layer_section() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    start = text.index("### Determining the target layer")
    return text[start:text.index("\n### ", start + 1)]


@pytest.mark.parametrize("statement", [
    "`from pkg import name` tries `pkg.name` (a submodule or subpackage) first, then `pkg`, in four steps (a file "
    "that gives the layer and belongs to no layer leaves the import without a layer; the `check_dependency` tool "
    "reads a dotted target such as `app.low.f` in the same way, with its last part as the name, and a target that "
    "names a directory without an `__init__.py` of its own, such as `app.core`, as `import app.core`):",
    "     - When `pkg.name` is a file of the project, that file gives the import its layer.",
    "     - Otherwise, when `pkg` is a module file (`pkg.py`), `name` is a function, class, or variable of that "
    "module, and `pkg.py` gives the layer, whichever layer pattern would match the path `pkg/name.py`.",
    "     - Otherwise, when `pkg` is a package (`pkg/__init__.py`), the layer depends on what `name` is. A directory "
    "`pkg/name/` that holds project files (a sub-package without an `__init__.py` of its own) is judged by its "
    "directory form `pkg/name/__init__.py`, built from the package's own directory, and not by `pkg/name.py`. A "
    "name that `pkg/__init__.py` binds at module level (a function, a "
    "class, an assignment, or an imported name or its alias, also inside `if`, `try`, `with`, `for`, and `while` "
    "blocks) is judged by `pkg/__init__.py`. An import of the package's own submodule under its own name (`from . "
    "import name`, `from pkg import name`, `import pkg.name as name`) names that submodule and is not such a "
    "binding. A star import of a project module gives the names that module binds that do not start with an "
    "underscore (exactly its `__all__` when that is a literal list), through its own star imports up to five levels deep. Every name is judged by `pkg/__init__.py` "
    "when that file has a module-level `__getattr__`, when a star import leaves the project or goes deeper, when a "
    "module-level statement on `__all__` itself changes the literal `__all__` of a star-imported module after it is "
    "assigned (`+=`, an assignment that is not a literal, an item or slice assignment, `del`, or a list method that "
    "changes it, such as `.append`, `.extend`, `.insert`, `.remove`, `.pop`, `.clear`, `.sort` and `.reverse`), or "
    "when a file read for the names cannot be parsed. A name that `pkg/__init__.py` does not bind is read as a module "
    "that is not written yet and is judged by the paths derived from `pkg.name` as well. In both cases "
    "`pkg/__init__.py` gives the layer when no layer pattern matches a derived path.",
    "     - Otherwise (neither `pkg.name` nor `pkg` is a file of the project), paths are derived from `pkg.name` "
    "first, then from `pkg` (step 2 below).",
    "`from .pkg import name` and `from . import name` choose between their two candidates in the same way.",
    "For `from pkg import name`, step 1 says in which cases paths are derived from `pkg.name` alone, and in which "
    "from `pkg` after it.",
    "When the directory `a/b/c/` holds project files and has no `__init__.py` of its own, only its directory form "
    "`a/b/c/__init__.py` is matched, not `a/b/c.py`.",
], ids=["four-steps", "a-submodule", "b-module-file", "c-package", "d-neither", "relative-forms", "step-2", "step-2-directory"])
def test_config_states_the_order_of_resolution_and_derived_paths(statement):
    """The section says the order a to d that the tests above and tests/test_layer_of_package_member.py pin"""
    assert statement in _target_layer_section()


def test_config_no_longer_states_the_first_reading():
    """The sentence of the first reading (the first candidate that resolves decides) is gone"""
    assert "the first of the two that resolves to a project file" not in _target_layer_section()
