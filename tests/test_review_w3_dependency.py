"""Review round 2, W3-4 / W3-5 / W3-16: dependency target layers resolved from imports, file-level cycles, unique Mermaid ids."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.dependency import DependencyChecker
from headrace.config import ConfigManager
from headrace.core import CoreChecker
from headrace.tools.check_tools import CheckDependencyTool
from headrace.visualization import DependencyVisualizer, mermaid_id

DEFAULT_LAYERS = ConfigManager.DEFAULT_CONFIG["layers"]
CUSTOM_LAYERS = [{"name": "ui", "pattern": "src/views/**", "forbidden_dependencies": ["data"]},
                 {"name": "data", "pattern": "src/repositories/**", "forbidden_dependencies": []}]


def _dep(path, code, layers=DEFAULT_LAYERS, language="python", project_map=None):
    return [v for v in DependencyChecker(layers, language).check(path, code, project_map or {}) if v.type == "dependency"]


# ---------- W3-4 false positives: no more layer-name substring matching ----------

@pytest.mark.parametrize("path, code", [
    ("src/repositories/review_repo.py", "from src.models.reviews import Review\n"),
    ("src/repositories/user_repo.py", "from src.models.user_services import X\n"),
    ("src/repositories/r.py", "from django.views.generic import View\n"),
    ("src/repositories/r.py", "import azure.mgmt.appservices\n"),
    ("src/repositories/r.py", "from src.repositories.views_helper import x\n"),
])
def test_no_false_positive_from_layer_name_substrings(path, code):
    assert _dep(path, code) == []


def test_third_party_package_never_matches_glob_layer_when_project_known():
    layers = [{"name": "views", "pattern": "**/views/**", "forbidden_dependencies": []},
              {"name": "repositories", "pattern": "**/repositories/**", "forbidden_dependencies": ["views"]}]
    project_map = {"files": [{"path": "app/repositories/r.py"}, {"path": "app/views/v.py"}], "imports": {}}
    assert _dep("app/repositories/r.py", "from django.views.generic import View\n", layers, project_map=project_map) == []
    assert len(_dep("app/repositories/r.py", "from app.views.v import x\n", layers, project_map=project_map)) == 1


# ---------- W3-4 false negatives ----------

@pytest.mark.parametrize("code", [
    "from src import repositories\n",
    "from .. import repositories\n",
    "from ..repositories.user import X\n",
    "from ..repositories import user\n",
    "import src.repositories.user\n",
    "from src.repositories.user import X\n",
])
def test_python_imports_of_forbidden_layer_are_found(code):
    violations = _dep("src/views/a.py", code)
    assert len(violations) == 1, code
    assert violations[0].line == 1 and violations[0].file == "src/views/a.py"


def test_src_layout_absolute_import_is_found():
    assert len(_dep("src/views/a.py", "from repositories.user import X\n", CUSTOM_LAYERS)) == 1


def test_from_package_import_module_uses_the_module():
    project_map = {"files": [{"path": "src/__init__.py"}, {"path": "src/repositories/__init__.py"},
                             {"path": "src/repositories/user.py"}, {"path": "src/views/a.py"}], "imports": {}}
    assert len(_dep("src/views/a.py", "from src import repositories\n", project_map=project_map)) == 1
    assert len(_dep("src/views/a.py", "from src.repositories import user\n", project_map=project_map)) == 1


def test_custom_layer_names_in_javascript():
    violations = _dep("src/views/a.js", "import { r } from '../repositories/userRepo';\n", CUSTOM_LAYERS, "javascript")
    assert len(violations) == 1
    assert "data" in violations[0].message


@pytest.mark.parametrize("code, line", [
    ("import {\n  a,\n  b,\n} from '../repositories/userRepo';\n", 1),
    ("export { a } from '../repositories/userRepo';\n", 1),
    ("const m = await import('../repositories/userRepo');\n", 1),
    ("\n\nimport x from '../repositories/r';\n", 3),
    ("const r = require('../repositories/r');\n", 1),
])
def test_javascript_import_forms_with_lines(code, line):
    violations = _dep("src/views/a.ts", code, language="javascript")
    assert [v.line for v in violations] == [line]


@pytest.mark.parametrize("code", [
    "// import x from '../repositories/r';\n",
    "/* import x from '../repositories/r'; */\n",
    "const s = \"import x from '../repositories/r'\";\n",
])
def test_javascript_comments_and_strings_are_ignored(code):
    assert _dep("src/views/a.ts", code, language="javascript") == []


def test_javascript_resolved_file_decides_layer():
    project_map = {"files": [{"path": "src/views/a.ts"}, {"path": "src/repositories/index.ts"}], "imports": {}}
    assert len(_dep("src/views/a.ts", "import r from '../repositories';\n", language="typescript",
                    project_map=project_map)) == 1


def test_legacy_module_layer_lookup_has_no_substring_match():
    checker = DependencyChecker(DEFAULT_LAYERS)
    assert checker._get_layer_from_module("src.models.reviews") == "models"
    assert checker._get_layer_from_module("django.views.generic") == "unknown"
    assert checker._get_layer_from_module("src.repositories.user") == "repositories"


def test_check_dependency_tool_resolves_targets(tmp_path):
    guard = Headrace(str(tmp_path))
    tool = CheckDependencyTool()
    as_path = tool.execute_tool(guard, {"source": "src/views/user.py", "target": "src/repositories/user.py"})
    assert (as_path["target_layer"], as_path["is_forbidden"]) == ("repositories", True)
    as_module = tool.execute_tool(guard, {"source": "src/views/user.py", "target": "src.repositories.user"})
    assert (as_module["target_layer"], as_module["is_forbidden"]) == ("repositories", True)
    reviews = tool.execute_tool(guard, {"source": "src/repositories/r.py", "target": "src.models.reviews"})
    assert (reviews["target_layer"], reviews["is_forbidden"]) == ("models", False)
    windows = tool.execute_tool(guard, {"source": "src\\views\\user.py", "target": "src\\repositories\\user.py"})
    assert (windows["source_layer"], windows["is_forbidden"]) == ("views", True)


def test_layer_cycles_use_resolution_not_substrings():
    checker = DependencyChecker(DEFAULT_LAYERS)
    project_map = {"files": [{"path": "src/views/v.py"}, {"path": "src/services/s.py"}, {"path": "src/models/reviews.py"}],
                   "imports": {"src/views/v.py": ["src.services.s"], "src/services/s.py": ["src.views.v"],
                               "src/models/reviews.py": []}}
    assert checker.detect_cycles(project_map) == [["services", "views"]]
    models_cycle = {"files": project_map["files"],
                    "imports": {"src/services/s.py": ["src.models.reviews"], "src/models/reviews.py": ["src.services.s"]}}
    assert checker.detect_cycles(models_cycle) == [["models", "services"]]
    # The old implementation took src.models.reviews for the views layer (layer-name substring) and reported a bogus views <-> services cycle
    substring_only = {"files": project_map["files"],
                      "imports": {"src/views/v.py": ["src.services.s"], "src/services/s.py": ["src.models.reviews"]}}
    assert checker.detect_cycles(substring_only) == []


# ---------- W3-5 file-level cycles ----------

CYCLE_MAP = {
    "files": [{"path": "pkg/__init__.py"}, {"path": "pkg/a.py"}, {"path": "pkg/b.py"}, {"path": "pkg/c.py"},
              {"path": "x.py"}, {"path": "y.py"}],
    "functions": {}, "classes": {},
    "imports": {"pkg/a.py": [".b"], "pkg/b.py": [".a"], "pkg/c.py": ["pkg.a"], "pkg/__init__.py": [],
                "x.py": ["y"], "y.py": ["x"]},
    "modules": {},
}


def test_dependency_report_lists_file_cycles(tmp_path):
    report = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).get_dependency_report(CYCLE_MAP)
    assert report["file_cycles"] == [["pkg/a.py", "pkg/b.py"], ["x.py", "y.py"]]
    assert report["layer_cycles"] == []
    assert report["total_cycles"] == 2
    assert report["cycles"] == report["file_cycles"] + report["layer_cycles"]


def test_total_cycles_adds_file_and_layer_cycles(tmp_path):
    project_map = {"files": [{"path": "src/views/v.py"}, {"path": "src/services/s.py"}],
                   "imports": {"src/views/v.py": ["src.services.s"], "src/services/s.py": ["src.views.v"]}}
    report = CoreChecker(tmp_path, "python", ConfigManager.DEFAULT_CONFIG, gitignore=None).get_dependency_report(project_map)
    assert report["file_cycles"] == [["src/services/s.py", "src/views/v.py"]]
    assert report["layer_cycles"] == [["services", "views"]]
    assert report["total_cycles"] == 2


def _cycle_project(root: Path) -> Path:
    (root / "pkg").mkdir()
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "a.py").write_text("import pkg.b\n\ndef fa():\n    return 1\n", encoding="utf-8")
    (root / "pkg" / "b.py").write_text("from pkg.a import fa\n\ndef fb():\n    return fa()\n", encoding="utf-8")
    return root


def test_guard_finds_real_file_cycle(tmp_path):
    guard = Headrace(str(_cycle_project(tmp_path)))
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [["pkg/a.py", "pkg/b.py"]]
    assert report["total_cycles"] == 1
    mermaid = guard.visualize("cycles")
    assert f"{mermaid_id('pkg/a.py')} ==> {mermaid_id('pkg/b.py')}" in mermaid
    assert f"{mermaid_id('pkg/b.py')} ==> {mermaid_id('pkg/a.py')}" in mermaid
    suggestions = [s for s in guard.suggest_refactoring() if s["type"] == "circular_dependency"]
    assert any(s["cycle"] == ["pkg/a.py", "pkg/b.py"] for s in suggestions)


def test_cli_report_counts_file_cycles(tmp_path):
    root = _cycle_project(tmp_path)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent / "src") + os.pathsep + env.get("PYTHONPATH", "")
    out = subprocess.run([sys.executable, "-m", "headrace.cli", "report", ".", "-f", "json"], cwd=str(root),
                         capture_output=True, text=True, timeout=120, env=env)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout)["summary"]["total_cycles"] == 1


# ---------- L3 cycle diagrams draw no self-loops ----------

def _edges(mermaid):
    return re.findall(r"(\w+) ==> (\w+)", mermaid)


@pytest.mark.parametrize("cycle", [["views", "services"], ["views", "services", "views"]])
def test_cycle_mermaid_has_no_spurious_self_loop(cycle):
    edges = _edges(DependencyVisualizer().generate_cyclic_mermaid([cycle]))
    v, s = mermaid_id("views"), mermaid_id("services")
    assert sorted(edges) == sorted([(v, s), (s, v)])


def test_real_self_loop_is_drawn_once():
    edges = _edges(DependencyVisualizer().generate_cyclic_mermaid([["a.py"]]))
    assert edges == [(mermaid_id("a.py"), mermaid_id("a.py"))]


def test_layer_cycle_visualization_has_no_self_loop(tmp_path):
    project_map = {"files": [{"path": "src/views/v.py"}, {"path": "src/services/s.py"}],
                   "imports": {"src/views/v.py": ["src.services.s"], "src/services/s.py": ["src.views.v"]}}
    mermaid = CoreChecker(tmp_path, "python", ConfigManager.DEFAULT_CONFIG, gitignore=None).visualize_cycles(project_map)
    assert all(a != b for a, b in _edges(mermaid))


# ---------- W3-16 unique Mermaid ids ----------

def test_mermaid_ids_are_unique_and_deterministic():
    names = ["src/a_b.py", "src/a/b.py", "src/a-b.py", "src_a_b_py"]
    ids = [mermaid_id(n) for n in names]
    assert len(set(ids)) == len(ids)
    assert ids == [mermaid_id(n) for n in names]
    assert all(re.fullmatch(r"\w+", i) for i in ids)
    assert ids[0].startswith("src_a_b_py")
    assert mermaid_id("plain_name") == "plain_name"
    assert mermaid_id("end").lower() != "end" and mermaid_id("End").lower() != "end"


def test_dependency_graph_keeps_colliding_files_apart():
    vis = DependencyVisualizer()
    for name in ("src/a_b.py", "src/a/b.py"):
        vis.add_node(name, layer="app")
    vis.add_edge("src/a_b.py", "src/a/b.py")
    text = vis.generate_mermaid()
    assert f"{mermaid_id('src/a_b.py')} --> {mermaid_id('src/a/b.py')}" in text
    assert mermaid_id("src/a_b.py") != mermaid_id("src/a/b.py")


def test_check_dependency_tool_normalises_absolute_and_outside_paths(tmp_path):
    guard = Headrace(str(tmp_path))
    tool = CheckDependencyTool()
    absolute = tool.execute_tool(guard, {"source": str(tmp_path / "src" / "views" / "user.py"),
                                         "target": str(tmp_path / "src" / "repositories" / "user.py")})
    assert (absolute["source_layer"], absolute["target_layer"], absolute["is_forbidden"]) == ("views", "repositories", True)
    outside = tool.execute_tool(guard, {"source": "../elsewhere/views/user.py", "target": "src.repositories.user"})
    assert "error" in outside
