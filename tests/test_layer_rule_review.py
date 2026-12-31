"""The layer rule for `from pkg import name` after review round 1 of 2026-11-12 (Addendum 9, rework RL).

RL1: a binding of `name` in `pkg/__init__.py` that is itself an import of the submodule of that name
(`from . import name`, `from pkg import name`, `import pkg.name as name`; no alias, or one that keeps the name) does
not make `name` a member of `__init__.py`: it names the submodule, so the derived path of `pkg.name` decides when a
layer matches it. A star import of a project module is followed (the names that module binds at module level, its
`__all__` when that is a literal list, its own star imports to a depth of 5, each file once); only a star import
that leaves the project, a module-level `__getattr__`, or an unparsable file still lets `__init__.py` decide.
"""
import os
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools.check_tools import CheckDependencyTool, PreFlightCheckTool

# The package's __init__.py is a layer of its own (with the importers), ahead of a catch-all
PACKAGE_FILE = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""


def _forbidden(source: str, target: str, statement: str) -> str:
    return f"dependency from the '{source}' layer on the '{target}' layer is forbidden ({statement})"


def _project(root: Path, rules, files: dict) -> Path:
    """The files of a scratch project; rules None: no rules file (the built-in layers apply)"""
    for rel, text in {**({".headrace/rules.yaml": rules} if rules else {}), **files}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _dependencies(guard: Headrace, rel: str) -> list:
    return [(v.line, v.message) for v in guard.check_file(rel).violations if v.type == "dependency"]


def _target(guard: Headrace, source: str, target: str) -> tuple:
    verdict = CheckDependencyTool().execute_tool(guard, {"source": source, "target": target})
    return verdict["target_layer"], verdict["is_forbidden"]


def _package(init: str, statement: str = "from .lowpkg import f", **extra) -> dict:
    return {"app/__init__.py": "", "app/lowpkg/__init__.py": init, "app/lowpkg/impl.py": "def g():\n    return 1\n",
            "app/low_b.py": statement + "\n", **extra}


# ---------- RL1: an import of the submodule itself is no member ----------

SUBPACKAGE_NOT_WRITTEN = {
    "src/__init__.py": "from . import repositories, views\n",
    "src/views/__init__.py": "",
    "src/views/page.py": "from .. import repositories\nfrom src import repositories as r2\n",
}
SUBPACKAGE_VIOLATIONS = [
    (1, _forbidden("views", "repositories", "from .. import repositories")),
    (2, _forbidden("views", "repositories", "from src import repositories")),
]


def test_a_sub_package_the_parent_imports_keeps_its_derived_layer_before_it_is_written(tmp_path):
    """Lens 1, F1 (the built-in layers, no rules file): src/__init__.py imports its sub-packages, and
    src/repositories/ is not written yet. `from . import repositories` in src/__init__.py names the submodule, so
    the derived path src/repositories/__init__.py gives the layer, as on main: two errors, and check_dependency
    agrees. Mutant: every imported name counts as bound"""
    guard = Headrace(str(_project(tmp_path, None, SUBPACKAGE_NOT_WRITTEN)))
    assert _dependencies(guard, "src/views/page.py") == SUBPACKAGE_VIOLATIONS
    for target in ("..repositories", "src.repositories"):
        assert _target(guard, "src/views/page.py", target) == ("repositories", True), target


@pytest.mark.parametrize("binding", [
    "from . import repositories", "from src import repositories", "from . import repositories as repositories",
    "from src import repositories as repositories", "import src.repositories as repositories",
])
def test_every_form_of_an_import_of_the_submodule_is_no_member(tmp_path, binding):
    """The forms that bind the submodule under its own name. Mutant: only the bare relative form is recognized"""
    files = {**SUBPACKAGE_NOT_WRITTEN, "src/__init__.py": binding + "\n"}
    guard = Headrace(str(_project(tmp_path, None, files)))
    assert _dependencies(guard, "src/views/page.py") == SUBPACKAGE_VIOLATIONS


@pytest.mark.parametrize("init, bound", [
    ("from . import impl as f\n", True),
    ("import app.lowpkg.impl as f\n", True),
    ("from .. import f\n", True),
    ("from . import f\n", False),
    ("from .f import thing\n", False),
    ("import app.lowpkg.f\n", False),
    ("from . import f\nf = 1\n", True),
], ids=["renamed-relative", "renamed-module", "parent-package", "the-submodule", "a-name-from-the-submodule",
        "dotted-import", "also-assigned"])
def test_what_a_submodule_import_binds(tmp_path, init, bound):
    """`from . import impl as f` binds f to another module (a member); `from .. import f` binds the parent's f;
    `from .f import thing` binds thing, not f; `import app.lowpkg.f` binds app; a name that is also assigned is
    bound. Mutant: aliases are ignored when the submodule is recognized"""
    guard = Headrace(str(_project(tmp_path, PACKAGE_FILE, _package(init))))
    expected = [] if bound else [(1, _forbidden("low", "rest", "from .lowpkg import f"))]
    assert _dependencies(guard, "app/low_b.py") == expected


FILE_LEVEL = """layers:
  - name: models
    pattern: src/*/models.py
  - name: other
    pattern: src/**
    forbidden_dependencies: [models]
"""


def test_the_init_file_that_imports_a_module_not_written_yet_gets_one_verdict(tmp_path):
    """Lens 1, F1, second face: src/shop/__init__.py says `from . import models` and src/shop/models.py is not
    written yet. pre_flight_check of that content gives the same verdict whether or not the content is already on
    disk, and a second file with the same import is reported too"""
    root = _project(tmp_path, FILE_LEVEL, {"src/shop/__init__.py": "", "src/shop/util.py": "x = 1\n"})
    guard = Headrace(str(root))
    content = "from . import models\n"
    error = _forbidden("other", "models", "from . import models")

    def pre_flight(rel):
        result = PreFlightCheckTool().execute_tool(guard, {"file_path": rel, "code": content})
        return [v["message"] for v in result["violations"] if v["type"] == "dependency"], result["go_ahead"]

    assert pre_flight("src/shop/__init__.py") == ([error], False)
    (root / "src/shop/__init__.py").write_text(content, encoding="utf-8")
    assert pre_flight("src/shop/__init__.py") == ([error], False)
    assert pre_flight("src/shop/util.py") == ([error], False)
    (root / "src/shop/util.py").write_text(content, encoding="utf-8")
    assert _dependencies(guard, "src/shop/util.py") == [(1, error)]


# ---------- RL1: star imports of project modules are followed ----------

@pytest.mark.parametrize("init, files", [
    ("from .settings import *\n", {"src/settings.py": "DEBUG = False\n"}),
    ("def __getattr__(name):\n    raise AttributeError(name)\n", {}),
], ids=["star-import", "module-getattr"])
def test_the_star_import_variant_of_the_reproduction(tmp_path, init, files):
    """Lens 1, F1: src/__init__.py holds a star import of a project module that binds no `repositories`: the name
    is not bound, so the derived path decides (main's two errors). A module-level __getattr__ still lets
    __init__.py decide (in no layer). Mutant: a star import means any name"""
    files = {**SUBPACKAGE_NOT_WRITTEN, "src/__init__.py": init, **files}
    guard = Headrace(str(_project(tmp_path, None, files)))
    expected = SUBPACKAGE_VIOLATIONS if "settings" in init else []
    assert _dependencies(guard, "src/views/page.py") == expected


def _chain(length: int, last: str) -> dict:
    """app/lowpkg/__init__.py star-imports s1, which star-imports s2, ... up to s<length>, whose text is last"""
    files = {f"app/lowpkg/s{i}.py": f"from .s{i + 1} import *\n" for i in range(1, length)}
    files[f"app/lowpkg/s{length}.py"] = last
    return files


@pytest.mark.parametrize("init, extra, bound", [
    ("from .impl import *\n", {}, False),
    ("from .s1 import *\n", {"app/lowpkg/s1.py": "f = 1\n"}, True),
    ("from .s1 import *\n", {"app/lowpkg/s1.py": "__all__ = ['g']\nf = 1\ng = 2\n"}, False),
    ("from .s1 import *\n", {"app/lowpkg/s1.py": "__all__ = ['f']\n\n\ndef f():\n    return 1\n"}, True),
    ("from .s1 import *\n", {"app/lowpkg/s1.py": "from . import f\n"}, False),
    ("from .s1 import *\n", {"app/lowpkg/s1.py": "from .s2 import *\n", "app/lowpkg/s2.py": "from .s1 import *\n"},
     False),
    ("from .s1 import *\n", _chain(5, "f = 1\n"), True),
    ("from .s1 import *\n", _chain(5, "g = 1\n"), False),
    ("from .s1 import *\n", _chain(6, "g = 1\n"), True),
    ("from os.path import *\n", {}, True),
    ("from .s1 import *\n", {"app/lowpkg/s1.py": "def (:\n"}, True),
    ("from .s1 import *\n", {"app/lowpkg/s1.py": "from json import *\n"}, True),
    ("from .sub import *\n", {"app/lowpkg/sub/__init__.py": "f = 1\n"}, True),
], ids=["module-without-the-name", "module-binds-it", "all-leaves-it-out", "all-names-it", "submodule-import",
        "a-cycle", "depth-5-binds", "depth-5-does-not-bind", "depth-6", "leaves-the-project", "unparsable",
        "nested-leaves-the-project", "a-sub-package"])
def test_a_star_import_of_a_project_module_gives_the_names_of_that_module(tmp_path, init, extra, bound):
    """The names a star import of a project module gives: what that module binds (its literal __all__ when it has
    one), through further star imports to a depth of 5, each file once; beyond that depth, a star import that
    leaves the project, or a file that cannot be parsed, any name. Mutants: a star import means any name; __all__
    ignored; no depth limit"""
    guard = Headrace(str(_project(tmp_path, PACKAGE_FILE, _package(init, **extra))))
    expected = [] if bound else [(1, _forbidden("low", "rest", "from .lowpkg import f"))]
    assert _dependencies(guard, "app/low_b.py") == expected
    assert _target(guard, "app/low_b.py", "app.lowpkg.f") == (("low", False) if bound else ("rest", True))


# ---------- RL6: a sub-package directory is judged by its directory form, built from the package's own path ----------

DIRECTORY_BEHIND_CATCH_ALL = """layers:
  - name: top
    pattern: app/top.py
    forbidden_dependencies: [x]
  - name: x
    pattern: app/x/**
  - name: rest
    pattern: app/**
"""


def test_a_sub_package_directory_is_judged_by_its_directory_form(tmp_path):
    """D1.5: app/x/ holds a scanned file and no __init__.py; app/x.py does not exist. The directory form
    app/x/__init__.py gives the layer x; the path app/x.py, which the catch-all matches, is not tried. Mutant: the
    derived paths of app.x in their usual order (app/x.py first)"""
    files = {"app/__init__.py": "", "app/x/y.py": "Y = 1\n", "app/top.py": "from app import x\nfrom . import x\n"}
    guard = Headrace(str(_project(tmp_path, DIRECTORY_BEHIND_CATCH_ALL, files)))
    assert _dependencies(guard, "app/top.py") == [
        (1, _forbidden("top", "x", "from app import x")), (2, _forbidden("top", "x", "from . import x"))]


@pytest.mark.parametrize("statement, init", [
    ("import app.x", ""), ("from app.x import *", ""), ("from app import x", None), ("import app.x", None),
], ids=["import", "star-import", "no-parent-init", "import-no-parent-init"])
def test_an_import_of_an_existing_directory_takes_its_directory_form_in_step_d(tmp_path, statement, init):
    """Addendum 11: `import app.x` (and the other forms that reach step d, where no candidate resolves) of the
    existing directory app/x/ without __init__.py tries the directory form app/x/__init__.py, not app/x.py, which
    the catch-all matches. Mutant: step d tries the derived paths in their usual order"""
    files = {"app/x/y.py": "Y = 1\n", "app/top.py": statement + "\n"}
    if init is not None:
        files["app/__init__.py"] = init
    guard = Headrace(str(_project(tmp_path, DIRECTORY_BEHIND_CATCH_ALL, files)))
    assert _dependencies(guard, "app/top.py") == [(1, _forbidden("top", "x", statement))]
    assert _target(guard, "app/top.py", "app.x") == ("x", True)


def test_step_d_keeps_the_module_path_when_no_directory_exists(tmp_path):
    """`import app.newmod` of a module not written yet (no file, no directory): app/newmod.py is still tried
    first, as before"""
    rules = DIRECTORY_BEHIND_CATCH_ALL.replace("app/x/**", "app/newmod.py")
    files = {"app/__init__.py": "", "app/top.py": "import app.newmod\n"}
    guard = Headrace(str(_project(tmp_path, rules, files)))
    assert _dependencies(guard, "app/top.py") == [(1, _forbidden("top", "x", "import app.newmod"))]


NESTED_ROOT = """layers:
  - name: top
    pattern: backend/app/top.py
    forbidden_dependencies: [deep]
  - name: deep
    pattern: backend/app/core/deep/**
"""


def test_the_directory_form_is_built_from_the_package_path_under_a_nested_root(tmp_path):
    """Lens 1's note on D1.5: under backend/ the absolute name app.core derives no path, but the package
    backend/app/core/__init__.py is known, so the directory form backend/app/core/deep/__init__.py gives the layer.
    Mutant: the directory form built from the derived paths of the import"""
    files = {"backend/app/__init__.py": "", "backend/app/core/__init__.py": "",
             "backend/app/core/deep/thing.py": "T = 1\n",
             "backend/app/top.py": "from app.core import deep\nfrom .core import deep\n"}
    guard = Headrace(str(_project(tmp_path, NESTED_ROOT, files)))
    assert _dependencies(guard, "backend/app/top.py") == [
        (1, _forbidden("top", "deep", "from app.core import deep")),
        (2, _forbidden("top", "deep", "from .core import deep"))]


FACADE_AND_TOP = """layers:
  - name: facade
    pattern: app/__init__.py
  - name: top
    pattern: app/top*.py
    forbidden_dependencies: [facade, x, rest]
  - name: x
    pattern: app/x/**
"""
CATCH_ALL = FACADE_AND_TOP + """  - name: rest
    pattern: app/**
"""


@pytest.mark.parametrize("rules", [FACADE_AND_TOP, CATCH_ALL], ids=["no-catch-all", "catch-all"])
@pytest.mark.parametrize("target, files", [
    ("app.core", {"app/core/x.py": "X = 1\n"}),
    ("app.x", {"app/x/y.py": "Y = 1\n"}),
    ("app.core.deep", {"app/core/deep/x.py": "X = 1\n"}),
    ("app.low", {"app/low.py": "f = 1\n"}),
], ids=["namespace-directory", "directory-with-a-layer", "two-deep", "a-module"])
def test_check_dependency_answers_for_a_namespace_directory_as_the_import_of_it(tmp_path, rules, target, files):
    """Lens 1, F7: for a directory without __init__.py, check_dependency <dotted target> gives the layer the
    check gives `import <dotted target>` in the same file (the target is tried as a module before the from form).
    Mutant: the target always read as a from import"""
    files = {"app/__init__.py": "", "app/top_import.py": f"import {target}\n", **files}
    guard = Headrace(str(_project(tmp_path, rules, files)))
    found = _dependencies(guard, "app/top_import.py")
    layer, forbidden = _target(guard, "app/top_import.py", target)
    assert bool(found) is forbidden, (found, layer)
    if found:
        assert found == [(1, _forbidden("top", layer, f"import {target}"))]
    else:
        assert layer in ("unknown", "top")


# ---------- RL3: the names of an __init__.py are valid while its size and modification time are unchanged ----------

SCOPED = """scope:
  - app/low_*.py
layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""


def _rewrite(path: Path, text: str) -> None:
    """Write text and move the modification time on by a second, so that the change is seen at any clock
    resolution"""
    stamp = path.stat().st_mtime_ns if path.exists() else 0
    path.write_text(text, encoding="utf-8")
    os.utime(path, ns=(stamp + 10 ** 9, stamp + 10 ** 9))


@pytest.mark.parametrize("changed", ["app/lowpkg/__init__.py", "app/lowpkg/names.py"], ids=["init", "star-import"])
def test_a_changed_file_outside_the_scope_is_read_again(tmp_path, changed):
    """Lens 1, F3: with a scope, app/lowpkg/__init__.py (and the module it star-imports) are outside the scan
    results, so a change of them alone renews no scan results; one Headrace object, as in a long-running server,
    follows each change of the file on disk. Mutant: the names kept for the context's life"""
    init = "from .names import *\n" if changed.endswith("names.py") else ""
    files = {"app/__init__.py": "", "app/lowpkg/__init__.py": init, "app/lowpkg/names.py": "g = 1\n",
             "app/low_b.py": "from .lowpkg import f\n"}
    root = _project(tmp_path, SCOPED, files)
    guard = Headrace(str(root))
    error = [(1, _forbidden("low", "rest", "from .lowpkg import f"))]
    assert _dependencies(guard, "app/low_b.py") == error
    _rewrite(root / changed, (init if changed.endswith("__init__.py") else "") + "def f():\n    return 1\n")
    assert _dependencies(guard, "app/low_b.py") == []
    assert _target(guard, "app/low_b.py", ".lowpkg.f") == ("low", False)
    _rewrite(root / changed, init if changed.endswith("__init__.py") else "g = 1\n")
    assert _dependencies(guard, "app/low_b.py") == error
    assert _target(guard, "app/low_b.py", ".lowpkg.f") == ("rest", True)


# ---------- RL4: a checker without a project root ----------

STANDALONE = {"src/shop/__init__.py": "", "src/shop/views.py": "from . import models\nfrom .models import Product\n"}
STANDALONE_RULES = """layers:
  - name: models
    pattern: src/*/models.py
  - name: views
    pattern: src/*/views.py
    forbidden_dependencies: [models]
"""
STANDALONE_VIOLATIONS = [(1, _forbidden("views", "models", "from . import models")),
                         (2, _forbidden("views", "models", "from .models import Product"))]
API_SENTENCE = (
    "- `DependencyChecker` reads the names a Python package's `__init__.py` binds (for the layer of `from pkg import "
    "name`, section 2 of CONFIG.md) from the files under `deps.project_root`, the project root as a path, which "
    "`Headrace` sets; while it is `None`, a name imported from a package is read as one the package does not bind, "
    "and the paths derived from `pkg.name` give its layer.")


def _standalone(guard: Headrace, root=None) -> list:
    from headrace.checker import DependencyChecker
    config = guard.config
    deps = DependencyChecker(config.get("layers", []), language="python",
                             forbidden_packages=config.get("forbidden_packages"))
    deps.project_root = root
    code = (Path(guard.project_path) / "src/shop/views.py").read_text(encoding="utf-8")
    return [(v.line, v.message) for v in deps.check("src/shop/views.py", code, guard.project_map)]


@pytest.mark.parametrize("init, expected_with_root", [
    ("", STANDALONE_VIOLATIONS), ("models = None\n", STANDALONE_VIOLATIONS[1:]),
], ids=["not-bound", "bound"])
def test_a_checker_without_a_project_root_reads_every_name_as_not_bound(tmp_path, init, expected_with_root):
    """Lens 1, F4: the checker used on its own, as docs/API.md shows it, has no project root and cannot read
    src/shop/__init__.py: the name counts as not bound (main's result for a module not written yet), not as any
    name. With deps.project_root set it answers as Headrace does. Mutant: no root means any name"""
    root = _project(tmp_path, STANDALONE_RULES, {**STANDALONE, "src/shop/__init__.py": init})
    guard = Headrace(str(root))
    assert _standalone(guard) == STANDALONE_VIOLATIONS
    assert _standalone(guard, root) == expected_with_root == _dependencies(guard, "src/shop/views.py")


def test_the_api_document_names_the_project_root_of_the_checker():
    text = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert API_SENTENCE in text


# ---------- RL2: the layer edges follow the rule of the check ----------

FACADE_LOW_REST = """layers:
  - name: facade
    pattern: app/__init__.py
  - name: low
    pattern: [app/low.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""


def _layer_edges(guard: Headrace) -> list:
    return guard._checker.dep_checker.layer_edges(guard.project_map)


def test_a_name_bound_in_the_package_is_a_layer_edge_to_the_package(tmp_path):
    """Lens 1, F2: `from . import VERSION` is judged by app/__init__.py (it binds VERSION), so the layer edge goes
    to facade, not to the layer of the path app/VERSION.py, and no layer cycle low -> rest -> low is reported while
    every file passes. Mutant: the layer edges classify the recorded import alone"""
    files = {"app/__init__.py": "VERSION = '1'\n", "app/low.py": "from . import VERSION\n",
             "app/other.py": "from .low import VERSION\n"}
    guard = Headrace(str(_project(tmp_path, FACADE_LOW_REST, files)))
    assert _dependencies(guard, "app/low.py") == []
    assert _layer_edges(guard) == [("low", "facade"), ("rest", "low")]
    report = guard.get_dependency_report()
    assert report["layer_cycles"] == [] and report["total_cycles"] == 0


EVERY_LAYER = """layers:
  - {name: facade, pattern: [app/__init__.py]}
  - {name: xfile, pattern: [app/x.py, app/x/__init__.py]}
  - {name: nfile, pattern: [app/x/n.py, app/x/n/__init__.py]}
  - {name: imp, pattern: [app/imp.py], forbidden_dependencies: [facade, xfile, nfile, ndir, xdir, rest]}
  - {name: ndir, pattern: "app/x/n/**"}
  - {name: xdir, pattern: "app/x/**"}
  - {name: rest, pattern: "app/**"}
"""
SHAPES = {
    "module-file": {"app/x.py": "def n():\n    return 1\n"},
    "package-binds": {"app/x/__init__.py": "def n():\n    return 1\n"},
    "package-not-bound": {"app/x/__init__.py": ""},
    "package-star": {"app/x/__init__.py": "from .impl import *\n", "app/x/impl.py": "def n():\n    return 1\n"},
    "sub-package-directory": {"app/x/__init__.py": "", "app/x/n/m.py": "V = 1\n"},
    "namespace-directory": {"app/x/n/m.py": "V = 1\n"},
    "missing": {},
}
EDGE_STATEMENTS = ["from .x import n", "from app.x import n", "from . import x", "from app import x",
                   "from .x.n import V", "from . import n", "from .x import *", "import app.x.n"]


@pytest.mark.parametrize("statement", EDGE_STATEMENTS)
@pytest.mark.parametrize("init", ["", "n = 1\nx = 2\n"], ids=["empty-init", "init-binds"])
@pytest.mark.parametrize("shape", list(SHAPES))
def test_the_layer_edges_are_the_layers_the_check_reports(tmp_path, shape, init, statement):
    """Lens 1's grid in small: app/imp.py forbids every other layer, so the layers its import reaches are the layers
    of its violations; the layer edges from imp name exactly those layers. Mutant: the layer edges classify the
    recorded import alone"""
    files = {"app/__init__.py": init, "app/imp.py": statement + "\n", **SHAPES[shape]}
    guard = Headrace(str(_project(tmp_path, EVERY_LAYER, files)))
    reported = {message.split("on the '")[1].split("'")[0] for _, message in _dependencies(guard, "app/imp.py")}
    assert {target for source, target in _layer_edges(guard) if source == "imp"} == reported


def test_the_candidates_of_every_import_keep_the_order_of_the_statements():
    """The candidates the scan results give a Python file with from imports: each name of a from import as the
    check builds it, the other imports alone, before and after the from imports. Mutant: the imports after the
    last from import dropped"""
    from headrace.python_scan import import_candidates, parse_python_source
    symbols = parse_python_source("import os\nfrom pkg import b, c\nfrom . import d\nfrom .. import *\nimport sys\n")
    assert import_candidates(symbols[2], symbols.from_imports) == [
        ["os"], ["pkg.b", "pkg"], ["pkg.c", "pkg"], [".d", "."], [".."], ["sys"]]


API_CANDIDATES = (
    '    "python_import_candidates": {"src/a.py": [["os"], [".models", "."], ["pkg.sub", "pkg"]]},   # Python files '
    'with from imports: the candidate modules of each imported name, in the order of the statements, as the layer '
    'check judges them (from pkg import name: pkg.name, then pkg; from . import name: .name, then .); the layer edges '
    'and layer cycles use them')


def test_the_api_document_shows_the_candidates_in_the_scan_results():
    text = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert API_CANDIDATES in text


LAYER_EDGE_SENTENCE = ("In the layer edges and the layer-level cycles, each name a Python file imports has the layer the "
                       "layer check gives that import (\"Determining the target layer\" in CONFIG.md), so a "
                       "diagram or a layer cycle shows the dependencies the check judges.")


@pytest.mark.parametrize("document", ["CONFIG.md", "docs/GUIDE.md"])
def test_the_documents_say_that_the_layer_edges_follow_the_check(document):
    text = (Path(__file__).resolve().parent.parent / document).read_text(encoding="utf-8")
    assert LAYER_EDGE_SENTENCE in text


# ---------- RL8: a star import binds no underscore names unless a literal __all__ lists them ----------

@pytest.mark.parametrize("impl, name, bound", [
    ("def _helper():\n    return 1\n\n\ndef public():\n    return 2\n", "_helper", False),
    ("def _helper():\n    return 1\n\n\ndef public():\n    return 2\n", "public", True),
    ("__all__ = ['_helper']\n\n\ndef _helper():\n    return 1\n", "_helper", True),
], ids=["underscore-name", "public-name", "underscore-name-in-all"])
def test_a_star_import_follows_python_for_underscore_names(tmp_path, impl, name, bound):
    """Addendum 13, RL8: `from .impl import *` in app/lowpkg/__init__.py binds the names of impl.py that do not
    start with an underscore, or exactly those of its literal __all__. Mutant: every bound name taken"""
    statement = f"from .lowpkg import {name}"
    files = {**_package("from .impl import *\n", statement), "app/lowpkg/impl.py": impl}
    guard = Headrace(str(_project(tmp_path, PACKAGE_FILE, files)))
    expected = [] if bound else [(1, _forbidden("low", "rest", statement))]
    assert _dependencies(guard, "app/low_b.py") == expected
