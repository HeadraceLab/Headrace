"""R2S-5 file-node labels in Windows path form; R2S-6 .headrace/.gitignore ignores export files of any name."""
import json
import shutil
import subprocess

import pytest

from _ignored_baseline import git_env  # noqa: F401  (a fixture)
from headrace import Headrace
from headrace.sync import HEADRACE_GITIGNORE, DataSync
from headrace.tools.sync_tools import SyncExportTool

HAS_GIT = shutil.which("git") is not None


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "pkg" / "mod.py").write_text("def g():\n    return 1\n", encoding="utf-8")
    return root


def _import(project, nodes):
    path = project / ".headrace" / "external-graph.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"nodes": nodes, "links": []}), encoding="utf-8")
    scan, result = DataSync(str(project)).import_graph_json()
    assert result.success, result.message
    return scan


# ---------- R2S-5 ----------

@pytest.mark.parametrize("label, source", [
    ("pkg\\mod.py", "pkg\\mod.py"),
    ("pkg\\mod.py", "pkg/mod.py"),
    (".\\pkg\\mod.py", "pkg\\mod.py"),
    ("pkg/mod.py", "pkg\\mod.py"),
    ("mod.py", "pkg\\mod.py"),
])
def test_windows_style_file_label_is_a_file(project, label, source):
    scan = _import(project, [
        {"id": "file", "label": label, "file_type": "code", "source_file": source},
        {"id": "fn", "label": "g()", "file_type": "code", "source_file": source},
    ])
    assert scan["classes"] == {}
    assert [f["path"] for f in scan["files"]] == ["pkg/mod.py"]
    assert scan["files"][0]["classes"] == []
    assert scan["functions"] == {"g": {"file": "pkg/mod.py", "lines": 0}}


def test_other_labels_keep_their_kind(project):
    scan = _import(project, [
        {"id": "cls", "label": "Widget", "file_type": "code", "source_file": "pkg\\mod.py"},
        {"id": "m", "label": ".render()", "file_type": "code", "source_file": "pkg\\mod.py"},
    ])
    assert sorted(scan["classes"]) == ["Widget"]
    assert scan["functions"] == {"render": {"file": "pkg/mod.py", "lines": 0}}


# ---------- R2S-6 ----------

def test_gitignore_template_ignores_every_json_except_rule_files():
    lines = HEADRACE_GITIGNORE.splitlines()
    assert "*.json" in lines
    assert "!enforcement.json" in lines
    assert "!baseline.json" in lines  # the baseline is committed beside the rules file (2026-12-21, (a))
    for entry in (".gitignore", ".sync_marker", "cache/"):
        assert entry in lines


def _git(project, *args, check=True):
    return subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True, check=check)


@pytest.mark.skipif(not HAS_GIT, reason="requires git")
def test_custom_export_names_stay_out_of_git_status(project, git_env):  # noqa: F811
    _git(project, "init", "-q")
    guard = Headrace(str(project))
    for output in (None, ".headrace/exports/g.json", ".headrace/snapshot-2026.json"):
        args = {"output_path": output} if output else {}
        assert SyncExportTool().execute_tool(guard, args)["success"] is True
    assert (project / ".headrace" / "exports" / "g.json").is_file()
    status = _git(project, "status", "--porcelain", "--untracked-files=all").stdout
    assert [line for line in status.splitlines() if ".headrace" in line] == [], status


@pytest.mark.skipif(not HAS_GIT, reason="requires git")
# baseline.json: the file CONFIG.md says is committed beside the rules file (the designer's choice (a) of 2026-12-21)
@pytest.mark.parametrize("name", ["enforcement.json", "rules.yaml", "team_rules.json", "rule_history.json",
                                  "baseline.json"])
def test_rule_files_stay_trackable(project, git_env, name):  # noqa: F811
    _git(project, "init", "-q")
    assert DataSync(str(project)).export_graph_json({"files": [{"path": "pkg/mod.py"}]}).success
    (project / ".headrace" / name).write_text("{}\n", encoding="utf-8")
    ignored = _git(project, "check-ignore", "-q", f".headrace/{name}", check=False)
    assert ignored.returncode == 1, f".headrace/{name} is ignored"


def test_existing_user_gitignore_left_alone(project):
    user = project / ".headrace" / ".gitignore"
    user.parent.mkdir()
    user.write_text("graph.json\n", encoding="utf-8")
    DataSync(str(project)).export_graph_json({"files": [{"path": "pkg/mod.py"}]}, ".headrace/exports/x.json")
    assert user.read_text(encoding="utf-8") == "graph.json\n"
