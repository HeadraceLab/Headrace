"""The seams between the clusters of batch 1 of the follow-up round of 2026-11-13, tested where they meet after the
integration (branch fix/designer-followups-1): V1's verdict line beside S1's "Not checked:" line, V4's skipped directories
and S1's count, X1's Python project with one C++ file and S1's count, and P2's operation scope over two projects;
after the reworks (integration 1b): RV's counts of checked and not checked files beside S1's line in check and report,
and RP's staged reader with a staged file under a skipped directory and RV4's closing line."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli import main


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _check(root: Path, monkeypatch, capsys, *args):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args])
    code = main()
    return code, capsys.readouterr().out


# ---------- (a) V1 and S1 in one directory ----------

MIXED = {
    "pyproject.toml": "[project]\nname = 'app'\n",
    "app/__init__.py": "",
    "app/core.py": "def run():\n    return 1\n",
    "native/x.c": "int x;\n",
}
NOT_CHECKED = "Not checked: 1 source file no language of this project reads (.c 1)"
C_SUMMARY = "⏭️ not checked, Headrace has no checks for .c files: native/x.c"


def test_the_directory_names_the_unread_file_and_the_file_reads_its_own_verdict(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", MIXED)
    code, out = _check(root, monkeypatch, capsys, ".")
    assert code == 0 and NOT_CHECKED in out.splitlines(), out
    assert C_SUMMARY not in out
    code, out = _check(root, monkeypatch, capsys, ".", "--format", "json")
    assert json.loads(out)["unread_sources"] == {"total": 1, "by_extension": {".c": 1}}
    code, out = _check(root, monkeypatch, capsys, "native/x.c")
    lines = out.splitlines()
    assert code == 0 and f"Verdict: {C_SUMMARY}" in lines, out
    assert not any(line.startswith(("Risk score:", "Not checked:")) for line in lines), out
    code, out = _check(root, monkeypatch, capsys, "native/x.c", "--format", "json")
    result = json.loads(out)
    assert result["summary"] == C_SUMMARY and "unread_sources" not in result


# ---------- (b) V4's skipped directories are not in S1's count ----------

def test_a_file_under_a_skipped_directory_is_not_checked_and_not_counted(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", {**MIXED, "node_modules/q/q.c": "int q;\n", "node_modules/q/q.py": "x = 1\n",
                                   "build/b.c": "int b;\n"})
    guard = Headrace(str(root))
    assert guard.unread_files() == ["native/x.c"]
    result = guard.check_file("node_modules/q/q.py")
    assert result.summary == "⏭️ not checked, under a directory the scan skips (node_modules): node_modules/q/q.py"
    code, out = _check(root, monkeypatch, capsys, ".", "--format", "json")
    assert json.loads(out)["unread_sources"] == {"total": 1, "by_extension": {".c": 1}}


# ---------- (c) X1: a Python project with one C++ file; S1 does not count the C++ file ----------

X1 = {**{f"m{i}.py": f"def f{i}():\n    return {i}\n" for i in range(6)},
      "Makefile": "all:\n\ttrue\n", "ext.cpp": "int add(int a, int b) { return a + b; }\n"}


def test_the_cpp_file_of_a_python_project_is_checked_and_not_counted(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", X1)
    guard = Headrace(str(root))
    assert guard.unread_files() == []
    result = guard.check_file("ext.cpp")
    assert not result.summary.startswith("⏭️"), result.summary
    assert not any(item.startswith("all checks") for item in result.skipped_checks), result.skipped_checks
    assert [v.type for v in result.violations] == ["test_presence"]
    code, out = _check(root, monkeypatch, capsys, ".", "--format", "json")
    report = json.loads(out)
    assert report["unread_sources"] == {"total": 0, "by_extension": {}}
    assert report["languages"] == {"cpp": 1, "python": 6}
    assert "ext.cpp" in {item["file"] for item in report["violations"]}


# ---------- (d) P2: two projects inside one operation() ----------

LAYERS = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""


def _two_projects(tmp_path: Path):
    common = {".headrace/rules.yaml": LAYERS, "app/__init__.py": "", "app/low_b.py": "from .lowpkg import f\n"}
    given = _write(tmp_path / "given", {**common, "app/lowpkg/__init__.py": "def f():\n    return 1\n"})
    not_given = _write(tmp_path / "not_given", {**common, "app/lowpkg/__init__.py": "x = 1\n"})
    return Headrace(str(given)), Headrace(str(not_given))


def _findings(guard: Headrace) -> list:
    return [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"]


NOT_BOUND = ["dependency from the 'low' layer on the 'rest' layer is forbidden (from .lowpkg import f)"]


@pytest.mark.parametrize("outer", ["given", "not_given"])
def test_two_projects_in_one_operation_give_what_they_give_outside_it(tmp_path, outer):
    given, not_given = _two_projects(tmp_path)
    outside = (_findings(given), _findings(not_given))
    assert outside == ([], NOT_BOUND)
    scope = given if outer == "given" else not_given
    with scope.operation():
        inside = [(_findings(given), _findings(not_given)) for _ in range(2)]
        reversed_order = (_findings(not_given), _findings(given))
    assert inside == [outside, outside]
    assert reversed_order == (outside[1], outside[0])
    layer_edges = [guard.get_dependency_report() for guard in (given, not_given)]
    with scope.operation():
        assert [guard.get_dependency_report() for guard in (given, not_given)] == layer_edges


# ---------- Integration 1b: the reworks RP, RJ, RV where they meet the clusters ----------

EXEMPT = {**MIXED, "app/__init__.py": None, "legacy/old.py": "def Bad():\n    return 1\n",
          ".headrace/rules.yaml": "exemptions:\n  - pattern: \"legacy/**\"\n    reason: kept as is\n"}
COUNTS = "1 checked file passes"
NOT_CHECKED_KINDS = "1 file not checked (exempt 1)"
UNREAD = "Not checked: 1 source file no language of this project reads (.c 1)"


def _exempt_project(root: Path) -> Path:
    return _write(root, {rel: text for rel, text in EXEMPT.items() if text is not None})


def _cli(root: Path, monkeypatch, capsys, *args):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().out


@pytest.mark.parametrize("fmt", ["text", "markdown"])
def test_a_directory_check_counts_checked_and_not_checked_beside_the_unread_line(tmp_path, monkeypatch, capsys, fmt):
    """RV2 with S1 and V4: one checked file, one exempt file, one file of a type no language reads"""
    root = _exempt_project(tmp_path / "p")
    code, out = _cli(root, monkeypatch, capsys, "check", ".", "--format", fmt)
    assert code == 0
    for line in (COUNTS, NOT_CHECKED_KINDS, UNREAD):
        assert line in out, out


def test_the_json_of_check_and_report_count_the_same_and_the_exempt_file_is_not_checked(tmp_path, monkeypatch, capsys):
    """RV2, RV3 and RV5 with S1: the JSON of check <dir> and of report give the same counts and the unread
    sources; the exempt file's risk_level is not_checked"""
    root = _exempt_project(tmp_path / "p")
    code, out = _cli(root, monkeypatch, capsys, "check", ".", "--format", "json")
    check = json.loads(out)
    assert code == 0 and check["files_checked"] == 1
    assert check["files_not_checked"] == {"total": 1, "by_kind": {"exempt": 1}}
    assert check["unread_sources"] == {"total": 1, "by_extension": {".c": 1}}
    assert {item["file"]: item["risk_level"] for item in check["files"]} == {
        "app/core.py": "low", "legacy/old.py": "not_checked"}
    code, out = _cli(root, monkeypatch, capsys, "report", ".", "--format", "json")
    summary = json.loads(out)["summary"]
    assert code == 0 and summary["files_checked"] == 1 and summary["files_not_checked"] == check["files_not_checked"]
    assert summary["unread_sources"] == check["unread_sources"]
    assert summary["verdict"] == f"✅ {COUNTS}; {NOT_CHECKED_KINDS}"
    for fmt in ("markdown", "html"):
        code, out = _cli(root, monkeypatch, capsys, "report", ".", "--format", fmt)
        assert code == 0 and f"✅ {COUNTS}; {NOT_CHECKED_KINDS}" in out and UNREAD in out, out


def _git(root: Path, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                   capture_output=True)


STAGED_RULES = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_a_staged_check_with_a_file_under_a_skipped_directory(tmp_path, monkeypatch, capsys):
    """RP-1's staged reader, V4 and RV4's closing line: a staged file under node_modules is not checked and counted
    apart; the checked file's package names come from the index (staged __init__.py without f fails, while the
    working tree's binds f)"""
    root = _write(tmp_path / "p", {"pyproject.toml": "[project]\nname = 'app'\n", ".headrace/rules.yaml": STAGED_RULES,
                                   "app/__init__.py": "", "app/lowpkg/__init__.py": "def f():\n    return 1\n",
                                   "app/low_b.py": "from .lowpkg import f\n", "node_modules/q/q.py": "x = 1\n"})
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "add", "-f", "node_modules/q/q.py")
    _git(root, "commit", "-qm", "init")
    (root / "app" / "low_b.py").write_text("from .lowpkg import f\n\nz = 3\n", encoding="utf-8")
    (root / "node_modules" / "q" / "q.py").write_text("x = 2\n", encoding="utf-8")
    _git(root, "add", "-f", "app/low_b.py", "node_modules/q/q.py")
    code, out = _cli(root, monkeypatch, capsys, "pre-commit", "--staged")
    assert code == 0 and out.strip().splitlines()[-1] == "✅ check passed: 1 file checked, 1 file not checked", out
    (root / "app" / "lowpkg" / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    _git(root, "add", "app/lowpkg/__init__.py")
    (root / "app" / "lowpkg" / "__init__.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    code, out = _cli(root, monkeypatch, capsys, "pre-commit", "--staged")
    assert code == 1 and "forbidden (from .lowpkg import f)" in out, out
