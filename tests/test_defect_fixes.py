"""Regression tests for defects confirmed in phase one (each was first reproduced as a failure before the fix)."""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from headrace import Headrace
from headrace.core import Violation
from headrace.hooks import GitHooks
from headrace.incremental import IncrementalScanner
from headrace.scanning import ProjectScanning
from headrace.tools.enforcement_tools import EnforcementConfigTool
from headrace.visualization import DependencyVisualizer

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1"}


def git(repo, *args, env=None, check=True):
    full_env = os.environ.copy()
    full_env.update(GIT_ENV)
    full_env.update(env or {})
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=full_env, check=check)


# ---------- Enforcement layer configuration ----------

class TestEnforcementConfig:
    def test_update_rules(self, tmp_path):
        # A guarded MCP caller cannot rewrite the rules (second round, W1-3): update is rejected and the rules stay unchanged
        guard = Headrace(str(tmp_path))
        result = EnforcementConfigTool().execute_tool(guard, {"action": "update", "config": {"rules": [
            {"name": "strict", "description": "strict", "check_type": "pre-write", "threshold": 10, "blocking": True}]}})
        # A direct call is validated as the server validates it (A-6d of 2026-11-24): get is the one action
        assert result["error"].startswith("invalid arguments: argument action must be one of: 'get'")
        status = EnforcementConfigTool().execute_tool(guard, {"action": "get"})
        assert "strict" not in [r["name"] for r in status["rules"]]

    def test_invalid_rule_is_reported_not_raised(self, tmp_path):
        guard = Headrace(str(tmp_path))
        result = EnforcementConfigTool().execute_tool(guard, {"action": "update", "config": {"rules": [{"bogus": 1}]}})
        assert result["error"].startswith("invalid arguments: ")


# ---------- Scanning ----------

def _py_project(tmp_path):
    (tmp_path / "a.py").write_text("import b\n\ndef fa():\n    return 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("def fb():\n    return 2\n", encoding="utf-8")
    return tmp_path


def test_scan_parallel_is_repeatable(tmp_path):
    scanning = ProjectScanning(_py_project(tmp_path), "python", gitignore=None)
    first = scanning.scan_parallel()
    second = scanning.scan_parallel()
    assert sorted(f["path"] for f in first["files"]) == ["a.py", "b.py"]
    assert sorted(f["path"] for f in second["files"]) == ["a.py", "b.py"]
    assert second["imports"] == first["imports"]


def test_auto_sync_does_not_recurse(tmp_path):
    guard = Headrace(str(_py_project(tmp_path)))
    guard.enable_auto_sync(True)
    calls = []
    original = guard._scanner.scan
    guard._scanner.scan = lambda *a, **k: calls.append(1) or original(*a, **k)
    guard.scan_project()
    assert len(calls) == 1


def test_incremental_cache_survives_reload(tmp_path):
    _py_project(tmp_path)
    first = IncrementalScanner(tmp_path, gitignore=None)
    for name in ("a.py", "b.py"):
        first.update_cache(name, {"functions": []})
    first._save_cache()
    second = IncrementalScanner(tmp_path, gitignore=None)
    assert set(second._cache) == {"a.py", "b.py"}
    assert second.get_changed_files({".py"}) == []
    (tmp_path / "b.py").write_text("def fb():\n    return 3\n", encoding="utf-8")
    assert second.get_changed_files({".py"}) == ["b.py"]


BIG = "\n".join(f"x{i} = {i}" for i in range(80)) + "\n\ndef small():\n    return 1\n\n" + \
      "def long_one():\n" + "\n".join(f"    y{i} = {i}" for i in range(80)) + "\n    return 0\n"


@pytest.mark.parametrize("mode", ["scan", "incremental", "parallel"])
def test_function_lines_are_per_function(tmp_path, mode):
    (tmp_path / "big.py").write_text(BIG, encoding="utf-8")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    if mode == "scan":
        result = scanning.scan()
    elif mode == "incremental":
        scanning.scan()
        (tmp_path / "big.py").write_text(BIG + "\n", encoding="utf-8")
        result = scanning.scan(incremental=True)
    else:
        result = scanning.scan_parallel()
    assert result["functions"]["small"]["lines"] == 2
    assert result["functions"]["long_one"]["lines"] == 82


def test_refactoring_does_not_flag_short_function_in_long_file(tmp_path):
    (tmp_path / "big.py").write_text(BIG, encoding="utf-8")
    suggestions = Headrace(str(tmp_path)).suggest_refactoring()
    flagged = {s.get("function") for s in suggestions if s.get("type") == "large_function"}
    assert "small" not in flagged
    assert "long_one" in flagged


# ---------- Visualization ----------

def _fence_lines(text):
    return [line for line in text.splitlines() if line.strip().startswith("```")]


def test_dependency_mermaid_has_single_fence_pair():
    vis = DependencyVisualizer()
    vis.add_node("a.py", layer="app")
    vis.add_node("b.py", layer="app")
    vis.add_edge("a.py", "b.py", is_circular=True)
    text = vis.generate_mermaid()
    assert _fence_lines(text) == ["```mermaid", "```"]
    assert text.rstrip().endswith("```")
    assert text.count("classDef circular") == 1


def test_mermaid_labels_are_quoted():
    vis = DependencyVisualizer()
    vis.add_node('src/a (old) "x".py', layer="app")
    text = vis.generate_mermaid()
    assert '["src/a (old) #quot;x#quot;.py"]' in text


def test_python_dependency_graph_has_file_edges(tmp_path):
    guard = Headrace(str(_py_project(tmp_path)))
    guard.scan_project()
    text = guard.visualize("dependencies")
    from headrace.visualization import mermaid_id  # ids carry a unique suffix (second-round review, W3-16)
    assert f"{mermaid_id('a.py')} --> {mermaid_id('b.py')}" in text


# ---------- CLI ----------

LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: ["repositories"]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
"""


def _layered_project(root):
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(LAYER_RULES, encoding="utf-8")
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "repositories").mkdir(parents=True)
    (root / "src" / "repositories" / "repo.py").write_text("def get_user():\n    return 1\n", encoding="utf-8")
    (root / "src" / "views" / "page.py").write_text(
        "from src.repositories.repo import get_user\n\ndef render():\n    return get_user()\n", encoding="utf-8")
    return root


def run_cli(*args, cwd):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent / "src") + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run([sys.executable, "-m", "headrace.cli", *args], cwd=str(cwd),
                          capture_output=True, text=True, timeout=120, env=env)


def test_cli_check_exit_code_reflects_errors(tmp_path):
    _layered_project(tmp_path)
    bad = run_cli("check", ".", "--format", "json", cwd=tmp_path)
    assert bad.returncode == 1, bad.stdout + bad.stderr
    (tmp_path / "src" / "views" / "page.py").write_text("def render():\n    return 1\n", encoding="utf-8")
    good = run_cli("check", ".", cwd=tmp_path)
    assert good.returncode == 0, good.stdout + good.stderr


def test_cli_check_single_file_uses_project_rules(tmp_path):
    _layered_project(tmp_path)
    result = run_cli("check", "src/views/page.py", "--format", "json", cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    data = json.loads(result.stdout)
    assert any(v["type"] == "dependency" for v in data["violations"])
    assert not (tmp_path / "src" / "views" / ".headrace").exists(), "must not create .headrace in a subdirectory"


def test_html_report_escapes_content():
    from headrace.cli_commands import _generate_html_report
    guard = SimpleNamespace(project_path="<proj>", language="python")
    v = Violation(type="naming", severity="error", message="<script>alert(1)</script>", file="a&b.py", line=1)
    html = _generate_html_report(guard, {"files": []}, [], [v], [], {})
    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "a&amp;b.py" in html and "&lt;proj&gt;" in html


def test_markdown_output_escapes_pipes(capsys):
    from headrace.cli_commands import _output_markdown
    result = SimpleNamespace(file="f.py", risk_score=10, go_ahead=True)
    _output_markdown(result, [Violation(type="naming", severity="warning", message="a | b", line=3)])
    row = [line for line in capsys.readouterr().out.splitlines() if "a \\| b" in line]
    assert row and row[0].count("|") - row[0].count("\\|") == 6  # five columns, the last the rule (answer 2)


# ---------- Git hooks ----------

@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    return root


def test_hooks_install_with_relative_path(repo, monkeypatch):
    monkeypatch.chdir(repo)
    result = GitHooks(".").install()
    assert result["success"] is True, result
    assert (repo / ".git" / "hooks" / "pre-commit").is_file()


def test_hook_uses_current_interpreter(repo):
    """The hook is a /bin/sh wrapper that names the interpreter that ran the install (E2E P-002)"""
    GitHooks(str(repo)).install()
    for name in ("pre-commit", "post-commit"):
        hook = repo / ".git" / "hooks" / name
        lines = hook.read_text(encoding="utf-8").splitlines()
        assert lines[0] == "#!/bin/sh"
        assert "headrace_python='" + sys.executable.replace("\\", "/") + "'" in lines
        if sys.platform != "win32":
            assert hook.stat().st_mode & stat.S_IXUSR


@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_hook_runs_with_minimal_path(repo):
    GitHooks(str(repo)).install(["pre-commit"])
    (repo / "ok.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    git(repo, "add", "ok.py")
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(Path(__file__).resolve().parent.parent / "src")}
    result = git(repo, "commit", "-q", "-m", "ok", env=env, check=False)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_pre_commit_hook_blocks_layer_violation(repo):
    _layered_project(repo)
    GitHooks(str(repo)).install(["pre-commit"])
    git(repo, "add", "-A")
    env = {"PYTHONPATH": str(Path(__file__).resolve().parent.parent / "src")}
    result = git(repo, "commit", "-q", "-m", "bad", env=env, check=False)
    assert result.returncode != 0
    assert "src/views/page.py" in result.stdout + result.stderr


def test_existing_hook_is_backed_up_and_restored(repo):
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
    hooks = GitHooks(str(repo))
    assert hooks.install(["pre-commit"])["success"] is True
    backups = list(hook.parent.glob("pre-commit.*backup*"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == "#!/bin/sh\necho mine\n"
    assert hooks.install(["pre-commit"])["success"] is True, "reinstalling must not overwrite the backup"
    assert backups[0].read_text(encoding="utf-8") == "#!/bin/sh\necho mine\n"
    assert hooks.uninstall(["pre-commit"])["success"] is True
    assert hook.read_text(encoding="utf-8") == "#!/bin/sh\necho mine\n"
    assert not list(hook.parent.glob("pre-commit.*backup*"))


def test_hooks_respect_core_hooks_path(repo):
    git(repo, "config", "core.hooksPath", ".githooks")
    assert GitHooks(str(repo)).install(["pre-commit"])["success"] is True
    assert (repo / ".githooks" / "pre-commit").is_file()
    assert GitHooks(str(repo)).status()["installed"] == ["pre-commit"]


def test_scan_parallel_sees_file_changes(tmp_path):
    scanning = ProjectScanning(_py_project(tmp_path), "python", gitignore=None)
    assert "fb" in scanning.scan_parallel()["functions"]
    (tmp_path / "b.py").write_text("def renamed():\n    return 2\n\n\ndef extra():\n    return 3\n", encoding="utf-8")
    result = scanning.scan_parallel()
    assert "fb" not in result["functions"] and {"renamed", "extra"} <= set(result["functions"])
    fresh = ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()  # new-process case: the disk cache must not go stale unnoticed either
    assert {"renamed", "extra"} <= set(fresh["functions"])


def test_scan_parallel_cache_keys_do_not_collide(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "b.py").write_text("def in_dir():\n    return 1\n", encoding="utf-8")
    (tmp_path / "a_b.py").write_text("def flat():\n    return 1\n", encoding="utf-8")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    scanning.scan_parallel()
    result = ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()
    assert result["functions"]["in_dir"]["file"] == "a/b.py"  # paths are always in POSIX form
    assert result["functions"]["flat"]["file"] == "a_b.py"


def _count_saves(scanning):
    saves = []
    original = scanning._incremental._save_cache
    scanning._incremental._save_cache = lambda: saves.append(1) or original()
    return saves


def test_cache_is_saved_once_per_scan(tmp_path):
    for i in range(5):
        (tmp_path / f"m{i}.py").write_text(f"def f{i}():\n    return {i}\n", encoding="utf-8")
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    saves = _count_saves(scanning)
    scanning.scan()
    assert len(saves) == 1, "a full scan that fills the incremental cache should write to disk only once"
    for i in range(5):
        (tmp_path / f"m{i}.py").write_text(f"def g{i}():\n    return {i}\n", encoding="utf-8")
    saves.clear()
    result = scanning.scan(incremental=True)
    assert {f"g{i}" for i in range(5)} <= set(result["functions"])
    assert len(saves) == 1, "an incremental scan should write to disk only once"


def test_hook_script_handles_interpreter_path_with_spaces():
    script = GitHooks.render_script("#!/usr/bin/env python\nprint('x')\n", "/opt/my tools/python3")
    first, rest = script.split("\n", 1)
    assert first == "#!/bin/sh"
    assert "headrace_python='/opt/my tools/python3'" in rest.splitlines()
    assert 'exec "$headrace_python" - "$@"' in rest
    assert "print('x')" in rest


# ---------- Issues found by stress-testing on real codebases ----------

def test_typescript_project_also_scans_javascript(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "tsconfig.json").write_text("{}", encoding="utf-8")
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "core.js").write_text("const u = require('./util');\nfunction core() { return u }\n", encoding="utf-8")
    (tmp_path / "lib" / "util.cjs").write_text("module.exports = 1;\n", encoding="utf-8")
    (tmp_path / "index.d.ts").write_text("export declare function core(): number;\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert guard.language == "typescript"
    paths = {f["path"].replace(os.sep, "/") for f in guard.scan_project()["files"]}
    assert {"lib/core.js", "lib/util.cjs", "index.d.ts"} <= paths


def test_extension_tables_have_one_source():
    from headrace.scanner import ProjectScanner
    from headrace.scanning import SUPPORTED_LANGUAGES
    assert {k: set(v) for k, v in SUPPORTED_LANGUAGES.items()} == \
        {k: set(v) for k, v in ProjectScanner.EXTENSION_MAP.items()}


def test_typescript_esm_js_suffix_resolves_to_ts_source():
    from headrace.sync import ImportResolver
    resolver = ImportResolver(["src/a.ts", "src/foo.ts", "src/view.tsx", "src/util/index.ts"])
    assert resolver.resolve("src/a.ts", "./foo.js") == "src/foo.ts"
    assert resolver.resolve("src/a.ts", "./view.jsx") == "src/view.tsx"
    assert resolver.resolve("src/a.ts", "./util/index.js") == "src/util/index.ts"
    assert resolver.resolve("src/a.ts", "./missing.js") == "./missing.js"
