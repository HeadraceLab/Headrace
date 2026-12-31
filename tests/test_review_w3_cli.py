"""Review round 2, W3-6 / W3-7 / W3-17: per-file CLI verdicts, exit codes consistent with status, project-root discovery, hook templates."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli
from headrace.hooks import GitHooks, POST_COMMIT_SCRIPT, PRE_COMMIT_SCRIPT

SRC = Path(__file__).resolve().parent.parent / "src"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1"}

LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: ["repositories"]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
"""
SIX_BAD_NAMES = "".join(f"def do{c}():\n    return 1\n\n" for c in "ABCDEF")
BAD_IMPORT = "from src.repositories.repo import get_user\n\ndef render():\n    return get_user()\n"


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


def git(repo, *args, check=True):
    env = os.environ.copy()
    env.update(GIT_ENV)
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=check)


def _status_passed(text):
    return "✅ pass" in text


# ---------- W3-6 directory checks decide per file ----------

def _clean_modules(root: Path, count=12) -> Path:
    for i in range(count):
        (root / f"mod_{i}.py").write_text(f"def func_{i}():\n    return {i}\n", encoding="utf-8")
    return root


@pytest.mark.parametrize("severity", ["error", "warning", "info"])
def test_clean_modules_without_tests_pass(tmp_path, monkeypatch, capsys, severity):
    _clean_modules(tmp_path)
    code, out, _ = run(["check", ".", "--severity", severity], monkeypatch, capsys, tmp_path)
    assert code == 0, out
    assert _status_passed(out)


def test_directory_risk_is_max_not_sum(tmp_path, monkeypatch, capsys):
    _clean_modules(tmp_path)
    code, out, _ = run(["check", ".", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out)
    assert code == 0 and data["go_ahead"] is True
    assert data["risk_score"] == 5
    assert len(data["files"]) == 12 and all(f["go_ahead"] for f in data["files"])


def test_one_blocked_file_blocks_the_directory(tmp_path, monkeypatch, capsys):
    _clean_modules(tmp_path, 3)
    (tmp_path / "many.py").write_text(SIX_BAD_NAMES, encoding="utf-8")
    code, out, _ = run(["check", ".", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out)
    assert code == 1 and data["go_ahead"] is False and data["risk_level"] == "high"
    blocked = [f["file"] for f in data["files"] if not f["go_ahead"]]
    assert blocked == ["many.py"]


def test_severity_filter_applies_before_deciding(tmp_path, monkeypatch, capsys):
    (tmp_path / "many.py").write_text(SIX_BAD_NAMES, encoding="utf-8")
    code, out, _ = run(["check", "."], monkeypatch, capsys, tmp_path)
    assert code == 1 and "❌ does not pass" in out
    code, out, _ = run(["check", ".", "--severity", "error"], monkeypatch, capsys, tmp_path)
    assert code == 0 and _status_passed(out)
    code, out, _ = run(["check", "many.py", "--severity", "error"], monkeypatch, capsys, tmp_path)
    assert code == 0 and _status_passed(out)


@pytest.mark.parametrize("fmt", ["text", "markdown", "json"])
def test_printed_status_matches_exit_code(tmp_path, monkeypatch, capsys, fmt):
    (tmp_path / "many.py").write_text(SIX_BAD_NAMES, encoding="utf-8")
    for target in (".", "many.py"):
        code, out, _ = run(["check", target, "--format", fmt], monkeypatch, capsys, tmp_path)
        assert code == 1
        if fmt == "json":
            assert json.loads(out)["go_ahead"] is False
        else:
            assert "❌ does not pass" in out and "✅ pass" not in out


# ---------- W3-7 paths and project root ----------

def _layered(root: Path) -> Path:
    (root / ".git").mkdir()
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(LAYER_RULES, encoding="utf-8")
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "repositories").mkdir(parents=True)
    (root / "other").mkdir()
    (root / "src" / "repositories" / "repo.py").write_text("def get_user():\n    return 1\n", encoding="utf-8")
    (root / "src" / "views" / "page.py").write_text(BAD_IMPORT, encoding="utf-8")
    (root / "other" / "bad.py").write_text("def f(:\n", encoding="utf-8")
    return root


def _snapshot(root: Path):
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if ".headrace/cache" not in p.as_posix()}


@pytest.mark.parametrize("target", ["srcc/main.py", "missing_dir", "src/views/nope.py"])
def test_missing_path_is_an_error(tmp_path, monkeypatch, capsys, target):
    _layered(tmp_path)
    before = _snapshot(tmp_path)
    code, out, err = run(["check", target], monkeypatch, capsys, tmp_path)
    assert code == 2
    assert target in err
    assert _snapshot(tmp_path) == before
    assert not (tmp_path / target).exists()


def test_check_subdirectory_uses_root_rules_and_only_its_files(tmp_path, monkeypatch, capsys):
    root = _layered(tmp_path)
    code, out, _ = run(["check", "src", "--format", "json"], monkeypatch, capsys, root)
    data = json.loads(out)
    assert code == 1
    assert any(v["type"] == "dependency" and v["file"] == "src/views/page.py" for v in data["violations"])
    assert all(f["file"].startswith("src/") for f in data["files"])
    assert not (root / "src" / ".headrace").exists()


def test_check_subdirectory_from_inside_it(tmp_path, monkeypatch, capsys):
    root = _layered(tmp_path)
    code, out, _ = run(["check", ".", "--format", "json"], monkeypatch, capsys, root / "src" / "views")
    data = json.loads(out)
    assert code == 1 and [f["file"] for f in data["files"]] == ["src/views/page.py"]
    assert not (root / "src" / "views" / ".headrace").exists()


def test_cache_only_headrace_dir_is_not_a_root_marker(tmp_path, monkeypatch, capsys):
    root = _layered(tmp_path)
    (root / "src" / ".headrace" / "cache").mkdir(parents=True)
    code, out, _ = run(["check", "src/views/page.py", "--format", "json"], monkeypatch, capsys, root)
    data = json.loads(out)
    assert code == 1
    assert any(v["type"] == "dependency" for v in data["violations"])


def test_enforcement_json_marks_the_root(tmp_path, monkeypatch, capsys):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "enforcement.json").write_text("{}", encoding="utf-8")
    (root / "pkg").mkdir()
    (root / "pkg" / "m.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    code, out, _ = run(["check", str(root / "pkg"), "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out)
    assert [f["file"] for f in data["files"]] == ["pkg/m.py"]


# ---------- pre-commit: block when go_ahead is False ----------

@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    return root


def test_pre_commit_blocks_exactly_when_go_ahead_is_false(repo, monkeypatch, capsys):
    (repo / "many.py").write_text(SIX_BAD_NAMES, encoding="utf-8")
    git(repo, "add", "many.py")
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1 and "many.py" in out
    (repo / "many.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    git(repo, "add", "many.py")
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 0, out


def test_pre_commit_from_subdirectory_uses_repository_root(repo, monkeypatch, capsys):
    (repo / "sub").mkdir()
    (repo / "sub" / "bad.py").write_text("def f(:\n", encoding="utf-8")
    git(repo, "add", "-A")
    code, out, _ = run(["pre-commit", "--staged"], monkeypatch, capsys, repo / "sub")
    assert code == 1 and "sub/bad.py" in out
    assert "cannot parse" in out and "file does not exist" not in out, out


def test_report_carries_per_file_decisions(tmp_path, monkeypatch, capsys):
    (tmp_path / "many.py").write_text(SIX_BAD_NAMES, encoding="utf-8")
    (tmp_path / "ok.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    code, out, _ = run(["report", ".", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out)
    assert code == 0
    decisions = {f["file"]: (f["go_ahead"], f["risk_level"]) for f in data["files"]}
    assert decisions == {"many.py": (False, "high"), "ok.py": (True, "low")}
    assert data["summary"]["go_ahead"] is False and data["summary"]["failed_files"] == 1
    code, out, _ = run(["report", "."], monkeypatch, capsys, tmp_path)
    assert "many.py" in out and "❌" in out


# ---------- W3-17 hook templates ----------

def test_pre_commit_template_uses_go_ahead():
    assert "go_ahead" in PRE_COMMIT_SCRIPT


def test_post_commit_template_always_exports():
    assert "export_graph_json" in POST_COMMIT_SCRIPT and "auto_sync" not in POST_COMMIT_SCRIPT


@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_installed_pre_commit_hook_blocks_high_risk_without_errors(repo):
    GitHooks(str(repo)).install(["pre-commit"])
    (repo / "many.py").write_text(SIX_BAD_NAMES, encoding="utf-8")
    git(repo, "add", "many.py")
    env = os.environ.copy()
    env.update(GIT_ENV)
    env["PYTHONPATH"] = str(SRC)
    result = subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "x"], capture_output=True, text=True, env=env)
    assert result.returncode != 0
    assert "many.py" in result.stdout + result.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_installed_post_commit_hook_exports_graph(repo):
    GitHooks(str(repo)).install(["post-commit"])
    (repo / "a.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    git(repo, "add", "a.py")
    env = os.environ.copy()
    env.update(GIT_ENV)
    env["PYTHONPATH"] = str(SRC)
    result = subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "x"], capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    exported = repo / ".headrace" / "graph.json"
    assert exported.is_file(), result.stdout + result.stderr
    assert "a.py" in exported.read_text(encoding="utf-8")
