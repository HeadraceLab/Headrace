"""`from . import name` (dots only) where `name` is no module or package of the project is recorded as an import of
the package itself (`.`, its `__init__.py`), as the absolute form `from pkg import name` is: the file graph and the
file-level cycles follow it. The layer check, `check_dependency` and the layer edges judge the import's candidates
(`.name`, then `.`), not this record, and do not change. Headrace's own tree, whose modules read the version from the
leaf module `_version.py`, keeps no file cycle."""
import logging
import shutil
from pathlib import Path

from headrace.guard import Headrace
from headrace.tools.check_tools import CheckDependencyTool

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"
LAYERS = ("layers:\n"
          "  - name: base\n    pattern: pkg/__init__.py\n"
          "  - name: api\n    pattern: pkg/api/**\n    forbidden_dependencies: [base, rest]\n"
          "  - name: rest\n    pattern: pkg/**\n")


def _project(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_a_member_of_the_package_is_an_import_of_its_init(tmp_path):
    root = _project(tmp_path, {"pkg/__init__.py": "from .reader import read\nVERSION = '1'\n",
                               "pkg/reader.py": "from . import VERSION\n\ndef read():\n    return VERSION\n"})
    guard = Headrace(str(root))
    project_map = guard.scan_project()
    assert project_map["imports"]["pkg/reader.py"] == ["."]
    assert sorted(guard._checker.file_import_edges(project_map)) == [("pkg/__init__.py", "pkg/reader.py"),
                                                                     ("pkg/reader.py", "pkg/__init__.py")]
    assert guard.get_dependency_report()["file_cycles"] == [["pkg/__init__.py", "pkg/reader.py"]]


def test_the_absolute_and_the_relative_spelling_agree(tmp_path):
    files = {"pkg/__init__.py": "VERSION = '1'\n", "pkg/b.py": ""}
    absolute = Headrace(str(_project(tmp_path / "a", {**files, "pkg/main.py": "from pkg import VERSION, b\n"})))
    relative = Headrace(str(_project(tmp_path / "r", {**files, "pkg/main.py": "from . import VERSION, b\n"})))
    edges = [sorted(guard._checker.file_import_edges(guard.scan_project())) for guard in (absolute, relative)]
    assert edges[0] == edges[1] == [("pkg/main.py", "pkg/__init__.py"), ("pkg/main.py", "pkg/b.py")]


def test_the_layer_view_does_not_change(tmp_path):
    """The layer of from . import VERSION (a name __init__.py binds) is that of __init__.py, as before; the record
    does not add a layer edge of its own: a submodule imported the same way keeps the layer of its file"""
    root = _project(tmp_path, {".headrace/rules.yaml": LAYERS, "pkg/__init__.py": "VERSION = '1'\n",
                               "pkg/api/__init__.py": "", "pkg/api/page.py": "from .. import VERSION\n",
                               "pkg/api/other.py": "from .. import tool\n", "pkg/tool.py": ""})
    guard = Headrace(str(root))
    assert guard.dep_checker.layer_edges(guard.scan_project()) == [("api", "base"), ("api", "rest")]
    messages = sorted(v.message for name in ("page", "other") for v in guard.check_file(f"pkg/api/{name}.py").violations
                      if v.type == "dependency")
    assert messages == ["dependency from the 'api' layer on the 'base' layer is forbidden (from .. import VERSION)",
                        "dependency from the 'api' layer on the 'rest' layer is forbidden (from .. import tool)"]
    for target, layer in ((".VERSION", "api"), ("..VERSION", "base"), ("..tool", "rest")):
        verdict = CheckDependencyTool().execute_tool(guard, {"source": "pkg/api/page.py", "target": target})
        assert (target, verdict["target_layer"]) == (target, layer)


def test_headrace_own_tree_has_no_file_cycle(tmp_path):
    """The package's modules read the version from the leaf _version.py, not from the package's __init__.py"""
    shutil.copytree(PACKAGE, tmp_path / "src" / "headrace", ignore=shutil.ignore_patterns("__pycache__"))
    logging.disable(logging.CRITICAL)
    try:
        report = Headrace(str(tmp_path), language="python").get_dependency_report()
    finally:
        logging.disable(logging.NOTSET)
    assert report["total_files"] > 100
    assert report["file_cycles"] == []
