"""Round 4, K1: directory mode (check <directory>, report) checks every code file under the directory whose language can be recognized.

- Round-3 leftover: directory mode checked only files in the project's main language, while single-file checks and pre-commit check all code files.
  Directory mode now picks the language by extension (as single-file mode does), so all three paths give the same verdicts for the same files;
  unreadable subdirectories produce a warning (stderr, and unreadable_dirs in the JSON output) instead of being skipped silently.
- FC-25: scope is matched by path component (src does not include src2).
- FC-50: the risk score of a directory result is the maximum across its files.
"""
import json
import os
import subprocess
import sys

import pytest

from headrace import Headrace, cli
from headrace.core_directory import combine_results as _combine_results
from headrace.core import CheckResult

SNAKE_JS = "".join(f"function do_{c}() {{ return 1 }}\n" for c in "abcdef")
BAD_PY = "def f(:\n"
GOOD_PY = "def fine():\n    return 1\n"
needs_posix_permissions = pytest.mark.skipif(
    os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="requires POSIX permission bits and a non-root user")


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def python_project(tmp_path):
    root = tmp_path / "py"
    root.mkdir()
    write(root, "pyproject.toml", "")
    write(root, "pkg/core.py", GOOD_PY)
    write(root, "pkg/gui.pyw", GOOD_PY)
    write(root, "web/app.mjs", SNAKE_JS)          # outside the project's language family; fails the single-file check
    write(root, "web/types.ts", "export const x = 1\n")
    write(root, "docs/readme.md", "# x\n")
    return root


@pytest.fixture
def js_project(tmp_path):
    root = tmp_path / "js"
    root.mkdir()
    write(root, "package.json", "{}")
    write(root, "src/index.js", "function main() { return 1 }\n")
    write(root, "scripts/build.py", BAD_PY)       # outside the project's language family; fails the single-file check
    write(root, "scripts/tool.pyw", GOOD_PY)
    return root


def check_json(target, monkeypatch, capsys, cwd):
    code, out, err = run(["check", target, "--format", "json"], monkeypatch, capsys, cwd)
    return code, json.loads(out), err


# ---------- Directory mode checks all code files ----------

def test_python_project_directory_check_includes_javascript_files(python_project, monkeypatch, capsys):
    code, data, _ = check_json(".", monkeypatch, capsys, python_project)
    files = {f["file"]: f["go_ahead"] for f in data["files"]}
    assert set(files) == {"pkg/core.py", "pkg/gui.pyw", "web/app.mjs", "web/types.ts"}
    assert files["web/app.mjs"] is False
    assert code == 1 and data["go_ahead"] is False


def test_javascript_project_directory_check_includes_python_files(js_project, monkeypatch, capsys):
    code, data, _ = check_json(".", monkeypatch, capsys, js_project)
    files = {f["file"]: f["go_ahead"] for f in data["files"]}
    assert set(files) == {"src/index.js", "scripts/build.py", "scripts/tool.pyw"}
    assert files["scripts/build.py"] is False
    assert code == 1


def test_report_includes_files_of_other_languages(js_project, monkeypatch, capsys):
    code, out, _ = run(["report", ".", "--format", "json"], monkeypatch, capsys, js_project)
    data = json.loads(out)
    assert {f["file"] for f in data["files"]} == {"src/index.js", "scripts/build.py", "scripts/tool.pyw"}
    assert data["summary"]["go_ahead"] is False


@pytest.mark.parametrize("fixture", ["python_project", "js_project"])
def test_directory_single_file_and_pre_commit_agree(fixture, request, monkeypatch, capsys, tmp_path):
    root = request.getfixturevalue(fixture)
    _, data, _ = check_json(".", monkeypatch, capsys, root)
    directory = {f["file"]: f["go_ahead"] for f in data["files"]}
    for rel, go_ahead in directory.items():
        code, single, _ = check_json(rel, monkeypatch, capsys, root)
        assert single["go_ahead"] is go_ahead, rel
    # Verdicts of pre-commit --staged for the same files
    env = {"GIT_CONFIG_GLOBAL": str(tmp_path / "none.gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}
    (tmp_path / "none.gitconfig").write_text("", encoding="utf-8")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, capture_output=True)
    code, out, err = run(["pre-commit", "--staged"], monkeypatch, capsys, root)
    blocked = {rel for rel, ok in directory.items() if not ok}
    assert blocked and code == 1
    for rel in directory:
        assert (f"⛔ {rel} does not pass" in out) is (rel in blocked), (rel, out)


def test_project_language_files_match_the_scanner(tmp_path, monkeypatch, capsys):
    """In directory mode, files in the project language match the scan results (same directory exclusion rules as the scanner)"""
    root = tmp_path / "proj"
    root.mkdir()
    write(root, "pyproject.toml", "")
    for rel in ("a.py", "lib/env/helper.py", "lib/build/gen.py", "pkg/sub/deep.py", ".hidden/x.py",
                "node_modules/m/i.py", "venv_like/pyvenv.cfg", "venv_like/lib/v.py", "build/out.py"):
        write(root, rel, GOOD_PY)
    _, data, _ = check_json(".", monkeypatch, capsys, root)
    checked = {f["file"] for f in data["files"] if f["file"].endswith(".py")}
    scanned = {f["path"] for f in Headrace(str(root)).scan_project()["files"]}
    assert checked == scanned


# ---------- Unreadable subdirectories ----------

@pytest.fixture
def locked_project(python_project):
    locked = python_project / "locked"
    locked.mkdir()
    (locked / "bad.py").write_text(BAD_PY, encoding="utf-8")
    locked.chmod(0)
    yield python_project
    locked.chmod(0o755)


@needs_posix_permissions
@pytest.mark.parametrize("fmt", ["text", "json", "markdown"])
def test_unreadable_subdirectory_is_reported(locked_project, monkeypatch, capsys, fmt):
    os.remove(locked_project / "web" / "app.mjs")
    code, out, err = run(["check", ".", "--format", fmt], monkeypatch, capsys, locked_project)
    assert "locked" in err and "warning" in err.lower(), err
    assert str(locked_project) not in err
    if fmt == "json":
        assert json.loads(out)["unreadable_dirs"] == ["locked"]
    assert code == 0  # all other files pass; the warning does not change the exit code


@needs_posix_permissions
def test_report_reports_unreadable_subdirectory(locked_project, monkeypatch, capsys):
    code, out, err = run(["report", ".", "--format", "json"], monkeypatch, capsys, locked_project)
    assert "locked" in err
    assert json.loads(out)["unreadable_dirs"] == ["locked"]
    code, out, err = run(["report", "."], monkeypatch, capsys, locked_project)
    assert "locked" in out


def test_no_unreadable_dirs_key_when_everything_is_readable(python_project, monkeypatch, capsys):
    _, data, err = check_json(".", monkeypatch, capsys, python_project)
    assert "unreadable_dirs" not in data
    assert "warning" not in err.lower()


# ---------- FC-25: scope limited by path component ----------

def test_directory_scope_is_by_path_component(tmp_path, monkeypatch, capsys):
    root = tmp_path / "proj"
    root.mkdir()
    write(root, "pyproject.toml", "")
    write(root, "src/a.py", GOOD_PY)
    write(root, "src2/b.py", BAD_PY)
    write(root, "src.py", BAD_PY)
    code, data, _ = check_json("src", monkeypatch, capsys, root)
    assert [f["file"] for f in data["files"]] == ["src/a.py"]
    assert code == 0
    code, out, _ = run(["report", "src", "--format", "json"], monkeypatch, capsys, root)
    assert [f["file"] for f in json.loads(out)["files"]] == ["src/a.py"]


# ---------- FC-50: the risk score is the maximum ----------

def _result(name, score, go_ahead=True):
    return CheckResult(file=name, risk_score=score, go_ahead=go_ahead)


def test_directory_risk_is_the_maximum_of_the_files(tmp_path):
    checker = Headrace(str(tmp_path))._checker
    combined = _combine_results(checker, ".", [_result("a.py", 10), _result("b.py", 45), _result("c.py", 0)])
    assert combined.risk_score == 45
    assert combined.go_ahead is True and combined.risk_level == "medium"
    assert "45" in combined.summary
    low = _combine_results(checker, ".", [_result("a.py", 10), _result("b.py", 5)])
    assert low.risk_score == 10 and low.risk_level == "low"
    blocked = _combine_results(checker, ".", [_result("a.py", 10), _result("b.py", 20, go_ahead=False)])
    assert blocked.go_ahead is False and blocked.risk_level == "high" and blocked.risk_score == 20
    empty = _combine_results(checker, ".", [])
    assert empty.go_ahead is True and empty.risk_score == 0
