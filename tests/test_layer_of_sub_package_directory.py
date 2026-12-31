"""D1.5 (decisions of 2026-11-12, Addendum 8): in step c.1 of the layer of `from pkg import name` (`pkg` resolves
to `pkg/__init__.py`, and `pkg/name/` is a directory that holds scanned files but no `__init__.py`), the directory is
known to exist, so its directory form `pkg/name/__init__.py` is the derived path that decides; `pkg/name.py` is not
tried there. Before, `pkg/name.py` was tried first, and a catch-all layer listed after the directory's own layer
gave the import its layer. When no layer matches the directory form, `pkg/__init__.py` decides, as before.
Steps a, b, c.2, c.3 and d are unchanged."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools.check_tools import CheckDependencyTool

# The directory's own layer, then a catch-all over the same tree
CATCH_ALL_AFTER = """layers:
  - name: top
    pattern: app/top.py
    forbidden_dependencies: [x]
  - name: x
    pattern: app/x/**
  - name: rest
    pattern: app/**
"""
# A layer for the module path app/x.py alone (no such file exists), and none for the directory
MODULE_PATH_ONLY = """layers:
  - name: top
    pattern: app/top.py
    forbidden_dependencies: [modpath]
  - name: modpath
    pattern: app/x.py
"""
STATEMENTS = ["from . import x", "from app import x", "from .x import impl", "from app.x import impl"]


def _project(root: Path, rules: str, statement: str, init: str = "") -> Path:
    files = {".headrace/rules.yaml": rules, "pyproject.toml": "", "app/__init__.py": init,
             "app/x/impl.py": "def f():\n    return 1\n", "app/top.py": statement + "\n"}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _dependencies(root: Path) -> list:
    return [v.message for v in Headrace(str(root)).check_file("app/top.py").violations if v.type == "dependency"]


def _target(root: Path, target: str) -> tuple:
    verdict = CheckDependencyTool().execute_tool(Headrace(str(root)), {"source": "app/top.py", "target": target})
    return verdict["target_layer"], verdict["is_forbidden"]


def test_the_directory_form_decides_before_a_catch_all(tmp_path):
    """`from . import x` and `from app import x` name the directory app/x/: its own layer x, not the catch-all
    rest that app/x.py would match. Mutant: app/x.py tried first in c.1 (as before)"""
    for statement in ("from . import x", "from app import x"):
        root = _project(tmp_path / statement.replace(" ", "_").replace(".", "dot"), CATCH_ALL_AFTER, statement)
        assert _dependencies(root) == [
            f"dependency from the 'top' layer on the 'x' layer is forbidden ({statement})"], statement


@pytest.mark.parametrize("init", ["x = None\n", "from .settings import *\n"], ids=["bound-name", "star-import"])
def test_the_directory_still_comes_before_the_names_of_the_package(tmp_path, init):
    root = _project(tmp_path, CATCH_ALL_AFTER, "from . import x", init)
    (root / "app" / "settings.py").write_text("DEBUG = False\n", encoding="utf-8")
    assert len(_dependencies(root)) == 1


def test_the_module_path_is_not_tried_for_a_directory(tmp_path):
    """A layer whose pattern matches only app/x.py (no such file) does not take the directory's import: no layer
    matches app/x/__init__.py, so app/__init__.py (in no layer) decides. Mutant: app/x.py tried first in c.1"""
    root = _project(tmp_path, MODULE_PATH_ONLY, "from . import x")
    assert _dependencies(root) == []


@pytest.mark.parametrize("statement", STATEMENTS[2:])
def test_an_import_of_a_module_in_the_directory_resolves_as_before(tmp_path, statement):
    """`from .x import impl` resolves to app/x/impl.py itself (step a): its layer x"""
    root = _project(tmp_path, CATCH_ALL_AFTER, statement)
    assert _dependencies(root) == [
        f"dependency from the 'top' layer on the 'x' layer is forbidden ({statement})"]


def test_check_dependency_gives_the_same_layer(tmp_path):
    root = _project(tmp_path / "a", CATCH_ALL_AFTER, "from . import x")
    for target in ("app.x", ".x"):
        assert _target(root, target) == ("x", True), target
    other = _project(tmp_path / "b", MODULE_PATH_ONLY, "from . import x")
    assert _target(other, ".x") == ("unknown", False)


def test_a_module_not_written_yet_keeps_the_module_path(tmp_path):
    """Step c.3 is unchanged: `from . import newmod` with no app/newmod/ directory and a name app/__init__.py does
    not bind is judged by app/newmod.py first"""
    rules = MODULE_PATH_ONLY.replace("app/x.py", "app/newmod.py")
    root = _project(tmp_path, rules, "from . import newmod")
    assert _dependencies(root) == [
        "dependency from the 'top' layer on the 'modpath' layer is forbidden (from . import newmod)"]


def test_config_states_the_directory_form():
    """The form is built from the package's own directory (rework RL6), so it holds under a nested root too"""
    text = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert ("A directory `pkg/name/` that holds project files (a sub-package without an `__init__.py` of its own) is "
            "judged by its directory form `pkg/name/__init__.py`, built from the package's own directory, and not by "
            "`pkg/name.py`.") in text
