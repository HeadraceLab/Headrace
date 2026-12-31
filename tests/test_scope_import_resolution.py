"""Layer dependencies resolve imports against every source file of the project, whatever the scope.

scope decides which files are checked; it does not shrink the files an import can resolve to. With scope set to
src/views/** only, a view that imports services.user_service (src layout) or legacy.c (a top-level package) still
reaches a file of a forbidden layer, so the dependency violation is reported. Relative imports (Python and JS/TS)
resolved from the importer's directory already did; those cases are locked here as well.
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli

LAYERS = """\
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services, legacy]
  - name: services
    pattern: "src/services/**"
  - name: legacy
    pattern: "legacy/**"
"""
SCOPE = 'scope: ["src/views/**"]\n'
VIEW = "src/views/page.py"


def _project(root: Path, view: str, scope: str = SCOPE, view_path: str = VIEW) -> Path:
    files = {
        "pyproject.toml": "",
        "src/services/__init__.py": "",
        "src/services/user_service.py": "def load():\n    return 1\n",
        "src/services/user_service.ts": "export function load() {\n  return 1;\n}\n",
        "legacy/__init__.py": "",
        "legacy/c.py": "def h():\n    return 2\n",
        view_path: view,
        ".headrace/rules.yaml": LAYERS + scope,
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _dependency_messages(result):
    return [v.message for v in result.violations if v.type == "dependency"]


@pytest.mark.parametrize("code, layer", [
    ("from services.user_service import load\n", "services"),
    ("import services.user_service\n", "services"),
    ("from legacy.c import h\n", "legacy"),
    ("import legacy.c\n", "legacy"),
], ids=["src-layout-from", "src-layout-import", "top-level-from", "top-level-import"])
@pytest.mark.parametrize("scope", [SCOPE, 'scope: "src/views/**"\n', ""],
                         ids=["scope-list", "scope-string", "no-scope"])
def test_absolute_imports_of_files_outside_scope_are_dependency_violations(tmp_path, code, layer, scope):
    _project(tmp_path, code, scope)
    messages = _dependency_messages(Headrace(str(tmp_path)).check_file(VIEW))
    assert len(messages) == 1, messages
    assert f"dependency from the 'views' layer on the '{layer}' layer is forbidden" in messages[0]


@pytest.mark.parametrize("code, layer", [
    ("from ..services.user_service import load\n", "services"),
    ("from ...legacy.c import h\n", "legacy"),
], ids=["relative-services", "relative-legacy"])
def test_relative_imports_of_files_outside_scope_are_dependency_violations(tmp_path, code, layer):
    _project(tmp_path, code)
    messages = _dependency_messages(Headrace(str(tmp_path)).check_file(VIEW))
    assert len(messages) == 1, messages
    assert f"on the '{layer}' layer is forbidden" in messages[0]


def test_js_relative_import_of_a_file_outside_scope_is_a_dependency_violation(tmp_path):
    _project(tmp_path, 'import { load } from "../services/user_service";\n', view_path="src/views/page.ts")
    messages = _dependency_messages(Headrace(str(tmp_path)).check_file("src/views/page.ts"))
    assert len(messages) == 1, messages
    assert "on the 'services' layer is forbidden (../services/user_service)" in messages[0]


def test_new_code_in_scope_resolves_imports_of_files_outside_scope(tmp_path):
    _project(tmp_path, "")
    result = Headrace(str(tmp_path)).check_new_code("src/views/new_page.py", "from legacy.c import h\n")
    assert len(_dependency_messages(result)) == 1


def test_directory_mode_reports_both_violations(tmp_path, monkeypatch, capsys):
    _project(tmp_path, "from services.user_service import load\nfrom legacy.c import h\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    cli.main()
    data = json.loads(capsys.readouterr().out)
    assert [f["file"] for f in data["files"] if f["risk_level"] != "not_checked"] == [VIEW]  # others: outside scope
    found = sorted((v["line"], v["message"].split("'")[3]) for v in data["violations"] if v["type"] == "dependency")
    assert found == [(1, "services"), (2, "legacy")]


def test_scope_still_decides_which_files_are_checked(tmp_path):
    _project(tmp_path, "from legacy.c import h\n")
    (tmp_path / "src" / "services" / "uses_legacy.py").write_text("from legacy.c import h\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert guard.check_file("src/services/uses_legacy.py").skipped_checks == ["file outside scope"]
    assert sorted(entry["path"] for entry in guard.scan_project()["files"]) == [VIEW]


def test_a_third_party_name_is_still_not_project_code(tmp_path):
    # Only names that really are directories or modules of the project count; yaml is no project file here
    _project(tmp_path, "import yaml\nfrom os import path\n")
    assert _dependency_messages(Headrace(str(tmp_path)).check_file(VIEW)) == []


def test_config_section_10_says_imports_resolve_against_every_source_file():
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    section = text.split("## 10. Scope and exemptions", 1)[1].split("\n## ", 1)[0]
    assert "imports resolve against every source file of the project, whatever the scope" in section
