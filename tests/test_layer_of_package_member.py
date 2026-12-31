"""A name imported from a package: `from pkg import name` when `pkg` resolves to `pkg/__init__.py` (the round of
2026-11-12, D1 as revised by Addendum 2).

When `pkg.name` resolves to no scanned file and `pkg` is a package, the import statement alone does not say what
`name` is. Three cases, told apart by the scanned files and by the names `pkg/__init__.py` binds:

1. `pkg/name/` is a directory that holds scanned files (a sub-package without an `__init__.py` of its own): the
   derived path of `pkg.name` gives the layer, as before this round.
2. `pkg/__init__.py` binds `name` at module level (a function, a class, an assignment target, an imported name or
   its alias, also inside `if`, `try`, `with`, `for`, and `while`), or it can give any name (a star import, a
   module-level `__getattr__`), or it cannot be parsed: `pkg/__init__.py` gives the layer.
3. The name is not bound (a module or sub-package that is not written yet): the derived path of `pkg.name` gives
   the layer when a layer pattern matches it, as before this round, and `pkg/__init__.py` when none does.

The names are read from the file on disk, once per file and run; a changed `__init__.py` is read again with the
next scan results.

check_dependency reads a dotted target as `from <module> import <name>`, the last part being the name, and gives
it the layer the check gives that import.
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.tools.check_tools import CheckDependencyTool

LOW = "def f():\n    return 1\n"
IMPL = "def f():\n    return 1\n\n\ndef g():\n    return 2\n"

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


def _package(init: str, statement: str = "from .lowpkg import f") -> dict:
    return {"app/__init__.py": "", "app/lowpkg/__init__.py": init, "app/lowpkg/impl.py": IMPL,
            "app/low_b.py": statement + "\n"}


# ---------- 1. A sub-package directory without an __init__.py ----------

NAMESPACE_DIRECTORY = {
    "src/__init__.py": "",
    "src/repositories/user_repo.py": "def get():\n    return 1\n",
    "src/views/a.py": ("from .. import repositories\nfrom src import repositories as r2\n"
                       "from ..repositories import user_repo\nimport src.repositories\n"),
}


def test_a_sub_package_directory_without_an_init_file_is_judged_by_its_derived_path(tmp_path):
    """src/repositories/ holds a scanned file and no __init__.py, and its parent src/ has one: ..repositories
    resolves to no file and .. resolves to src/__init__.py, which is in no layer. The import names the directory, so
    the derived path src/repositories/__init__.py gives the layer (the built-in layers: there is no rules file).
    Mutant: the parent's __init__.py decides whenever the parent resolves"""
    guard = Headrace(str(_project(tmp_path, None, NAMESPACE_DIRECTORY)))
    assert _dependencies(guard, "src/views/a.py") == [
        (1, _forbidden("views", "repositories", "from .. import repositories")),
        (2, _forbidden("views", "repositories", "from src import repositories")),
        (3, _forbidden("views", "repositories", "from ..repositories import user_repo")),
        (4, _forbidden("views", "repositories", "import src.repositories")),
    ]


@pytest.mark.parametrize("init", ["from .settings import *\n", "repositories = None\n", "def (:\n"],
                         ids=["star-import", "bound-name", "unparsable"])
def test_the_directory_comes_before_the_names_of_the_parent(tmp_path, init):
    """The parent's __init__.py can give any name (a star import, a file that cannot be parsed) or binds the very
    name: the directory src/repositories/ with its scanned file is asked first. Mutant: the names of __init__.py
    asked before the directory"""
    files = {**NAMESPACE_DIRECTORY, "src/__init__.py": init, "src/settings.py": "DEBUG = False\n"}
    guard = Headrace(str(_project(tmp_path, None, files)))
    assert [line for line, _ in _dependencies(guard, "src/views/a.py")] == [1, 2, 3, 4]


def test_a_name_imported_from_a_module_file_is_judged_by_that_file(tmp_path):
    """app/low.py is a module file, so a name imported from it can only be one of its members: the file decides
    without being read, also for a name it does not bind. Mutant: a module file asked for its names like a
    package"""
    files = {"app/__init__.py": "", "app/low.py": LOW, "app/low_b.py": "from .low import missing\n"}
    rules = PACKAGE_FILE.replace("app/lowpkg/__init__.py", "app/low.py")
    assert _dependencies(Headrace(str(_project(tmp_path, rules, files))), "app/low_b.py") == []


# ---------- 2. The names __init__.py binds ----------

BOUND = {
    "function": "def f():\n    return 1\n",
    "class": "class f:\n    pass\n",
    "assignment": "f = 1\n",
    "annotated-assignment": "f: int = 1\n",
    "tuple-assignment": "g, f = 1, 2\n",
    "imported-name": "from .impl import f\n",
    "import-alias": "from .impl import g as f\n",
    "module-alias": "import json as f\n",
    "inside-try": "try:\n    from .impl import f\nexcept ImportError:\n    f = None\n",
    "inside-if": "import sys\nif sys.version_info >= (3, 9):\n    def f():\n        return 1\n",
    "inside-with": "import threading\nwith threading.Lock():\n    f = 1\n",
    "inside-for": "for _ in (1,):\n    f = 1\n",
    "inside-while": "while True:\n    f = 1\n    break\n",
    "star-import": "from .impl import *\n",
    "module-getattr": "def __getattr__(name):\n    raise AttributeError(name)\n",
    "unparsable": "def (:\n",
}
NOT_BOUND = {
    "empty": "",
    "another-name": "g = 1\n",
    "inside-a-function": "def outer():\n    f = 1\n    return f\n",
    "inside-a-class": "class Holder:\n    f = 1\n",
    "comprehension-variable": "g = [f for f in (1, 2)]\n",
    "a-string": "__all__ = ['f']\n",
    "a-comment": "# f = 1\n",
    "an-attribute": "import types\nns = types.SimpleNamespace()\nns.f = 1\n",
}


@pytest.mark.parametrize("statement", ["from .lowpkg import f", "from app.lowpkg import f"])
@pytest.mark.parametrize("form", list(BOUND))
def test_a_name_the_init_file_binds_is_judged_by_the_init_file(tmp_path, form, statement):
    """app/lowpkg/__init__.py binds f (or can give any name, or cannot be parsed): the import has the layer of that
    file, whatever layer matches the derived path app/lowpkg/f.py. Mutant: no name counts as bound"""
    guard = Headrace(str(_project(tmp_path, PACKAGE_FILE, _package(BOUND[form], statement))))
    assert _dependencies(guard, "app/low_b.py") == []


@pytest.mark.parametrize("statement", ["from .lowpkg import f", "from app.lowpkg import f"])
@pytest.mark.parametrize("form", list(NOT_BOUND))
def test_a_name_the_init_file_does_not_bind_keeps_its_derived_layer(tmp_path, form, statement):
    """app/lowpkg/__init__.py binds no f at module level and there is no app/lowpkg/f.py: f is a module that is not
    written yet, and its derived path app/lowpkg/f.py matches the catch-all layer. Mutant: __init__.py decides
    whenever the package resolves"""
    guard = Headrace(str(_project(tmp_path, PACKAGE_FILE, _package(NOT_BOUND[form], statement))))
    assert _dependencies(guard, "app/low_b.py") == [(1, _forbidden("low", "rest", statement))]


# ---------- 3. A module that is not written yet ----------

PER_APP_AND_DIRECTORY = """layers:
  - name: models
    pattern: src/*/models.py
  - name: views
    pattern: src/*/views.py
    forbidden_dependencies: [models, repositories]
  - name: repositories
    pattern: src/repositories/**
"""
NOT_WRITTEN_YET = {
    "src/shop/__init__.py": "", "src/repositories/__init__.py": "",
    "src/shop/views.py": "from . import models\nfrom ..repositories import newrepo\nfrom .models import Product\n",
}
NOT_WRITTEN_YET_VIOLATIONS = [
    (1, _forbidden("views", "models", "from . import models")),
    (2, _forbidden("views", "repositories", "from ..repositories import newrepo")),
    (3, _forbidden("views", "models", "from .models import Product")),
]


def test_a_module_to_be_written_in_a_scanned_package_keeps_its_derived_layer(tmp_path):
    """src/shop/models.py and src/repositories/newrepo.py do not exist and the two __init__.py files bind nothing:
    each import gets the layer its future path matches, before the file is written and after"""
    root = _project(tmp_path, PER_APP_AND_DIRECTORY, NOT_WRITTEN_YET)
    assert _dependencies(Headrace(str(root)), "src/shop/views.py") == NOT_WRITTEN_YET_VIOLATIONS
    (root / "src/shop/models.py").write_text("class Product:\n    pass\n", encoding="utf-8")
    (root / "src/repositories/newrepo.py").write_text("x = 1\n", encoding="utf-8")
    assert _dependencies(Headrace(str(root)), "src/shop/views.py") == NOT_WRITTEN_YET_VIOLATIONS


# The package's __init__.py alone is a layer; no pattern matches a path beside it or below it
FACADE_ALONE = """layers:
  - name: facade
    pattern: app/lowpkg/__init__.py
  - name: top
    pattern: app/top.py
    forbidden_dependencies: [facade]
"""


@pytest.mark.parametrize("extra, statement", [
    ({}, "from .lowpkg import newmod"),
    ({"app/lowpkg/sub/x.py": "x = 1\n"}, "from .lowpkg import sub"),
], ids=["not-written-yet", "sub-package-directory"])
def test_a_derived_path_in_no_layer_leaves_the_package_to_decide(tmp_path, extra, statement):
    """No layer pattern matches the derived path (app/lowpkg/newmod.py; app/lowpkg/sub.py and
    app/lowpkg/sub/__init__.py): the layer of app/lowpkg/__init__.py is the import's, as before this round.
    Mutant: the derived path alone decides"""
    files = {"app/__init__.py": "", "app/lowpkg/__init__.py": "", "app/top.py": statement + "\n", **extra}
    guard = Headrace(str(_project(tmp_path, FACADE_ALONE, files)))
    assert _dependencies(guard, "app/top.py") == [(1, _forbidden("top", "facade", statement))]


# ---------- The file is read once per run, and again when it changes ----------

def _run(monkeypatch, capsys, root: Path, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_the_init_file_of_a_package_is_parsed_once_per_run(tmp_path, monkeypatch, capsys):
    """Five files import two names each from the same package: one check of the directory parses the package's
    __init__.py once. Mutant: the names read again for every import"""
    from headrace.checkers import dependency_classify
    parsed = []
    real = dependency_classify.parse_python

    def counting(code, file_path=""):
        parsed.append(file_path)
        return real(code, file_path)

    monkeypatch.setattr(dependency_classify, "parse_python", counting)
    files = {"app/__init__.py": "", "app/lowpkg/__init__.py": LOW}
    files.update({f"app/low_{i}.py": "from .lowpkg import f\nfrom .lowpkg import newmod\n" for i in range(5)})
    code, out = _run(monkeypatch, capsys, _project(tmp_path, PACKAGE_FILE, files), "check", ".")
    assert out.count(_forbidden("low", "rest", "from .lowpkg import newmod")) == 5
    assert _forbidden("low", "rest", "from .lowpkg import f") not in out
    assert parsed == ["app/lowpkg/__init__.py"]


def test_a_changed_init_file_is_read_again_by_the_next_check(tmp_path):
    """One Headrace object, as in a long-running server: the package's __init__.py first binds no f, then defines it,
    then is emptied again, and each check follows the file on disk"""
    root = _project(tmp_path, PACKAGE_FILE, _package(""))
    guard = Headrace(str(root))
    error = [(1, _forbidden("low", "rest", "from .lowpkg import f"))]
    assert _dependencies(guard, "app/low_b.py") == error
    (root / "app/lowpkg/__init__.py").write_text(LOW, encoding="utf-8")
    assert _dependencies(guard, "app/low_b.py") == []
    (root / "app/lowpkg/__init__.py").write_text("", encoding="utf-8")
    assert _dependencies(guard, "app/low_b.py") == error


# ---------- check_dependency: a dotted target is read as from <module> import <name> ----------

def _target(guard: Headrace, source: str, target: str) -> tuple:
    verdict = CheckDependencyTool().execute_tool(guard, {"source": source, "target": target})
    return verdict["target_layer"], verdict["is_forbidden"]


def test_check_dependency_judges_a_sub_package_directory_by_its_derived_path(tmp_path):
    """The directory src/repositories/ without an __init__.py, as a target and as the module of a target"""
    guard = Headrace(str(_project(tmp_path, None, NAMESPACE_DIRECTORY)))
    for target in ("src.repositories", "..repositories", "src.repositories.user_repo",
                   "src.repositories.user_repo.get"):
        assert _target(guard, "src/views/a.py", target) == ("repositories", True), target


NEW_MODULE_LAYER = """layers:
  - name: low
    pattern: [app/low.py, app/low_*.py]
    forbidden_dependencies: [new]
  - name: new
    pattern: app/newmod.py
"""


def test_check_dependency_keeps_the_derived_layer_of_a_module_to_be_written(tmp_path):
    """A module that is not written yet, in a package whose __init__.py binds nothing: the target has the layer
    its future path matches. When neither the target nor the part before its last name resolves, the derived paths
    of both are tried in that order, as the check does for from app.newmod import thing"""
    guard = Headrace(str(_project(tmp_path / "apps", PER_APP_AND_DIRECTORY, NOT_WRITTEN_YET)))
    for target in (".models", "shop.models"):
        assert _target(guard, "src/shop/views.py", target) == ("models", True), target
    files = {"app/__init__.py": "", "app/low.py": LOW, "app/low_b.py": "from app.newmod import thing\n"}
    guard = Headrace(str(_project(tmp_path / "new", NEW_MODULE_LAYER, files)))
    assert _dependencies(guard, "app/low_b.py") == [(1, _forbidden("low", "new", "from app.newmod import thing"))]
    for target in ("app.newmod", ".newmod", "app.newmod.thing", ".newmod.thing"):
        assert _target(guard, "app/low_b.py", target) == ("new", True), target


@pytest.mark.parametrize("init, expected", [
    (LOW, ("low", False)), ("from .impl import *\n", ("low", False)), ("", ("rest", True)),
], ids=["bound", "star-import", "not-bound"])
def test_check_dependency_reads_the_names_of_the_package(tmp_path, init, expected):
    """The target app.lowpkg.f has the layer of app/lowpkg/__init__.py when that file gives f, and the layer of the
    derived path app/lowpkg/f.py when it does not, as the check of from app.lowpkg import f. Mutant: the part
    before the last name decides whenever it resolves"""
    guard = Headrace(str(_project(tmp_path, PACKAGE_FILE, _package(init))))
    assert bool(_dependencies(guard, "app/low_b.py")) is expected[1]
    for target in (".lowpkg.f", "app.lowpkg.f"):
        assert _target(guard, "app/low_b.py", target) == expected, target
