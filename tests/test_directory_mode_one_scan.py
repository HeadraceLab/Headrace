"""Directory mode of check and report, and pre-commit, take one scan snapshot per command

Before, every file checked read Headrace.project_map, and every read walked the whole project tree to look for added,
modified and deleted files, so a directory of N files cost N walks of the tree (quadratic in the number of files). The
walks are counted here through ProjectScanner.list_files, the one place the scan lists the project's source files."""
import json
import os
import subprocess
from argparse import Namespace

import pytest

from headrace import core_directory_listing
from headrace.cli_commands import cmd_check, cmd_report, run_pre_commit
from headrace.guard import Headrace
from headrace.scanner import ProjectScanner

RULES = """\
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [repositories]
  - name: repositories
    pattern: "src/repositories/**"
"""


def _write_project(root, n):
    """A project of n view files and n repository files: every view imports a repository (a forbidden dependency),
    every repository defines the same exported function name (duplicates) and odd files break the naming rules"""
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    views, repos = root / "src" / "views", root / "src" / "repositories"
    views.mkdir(parents=True)
    repos.mkdir(parents=True)
    for i in range(n):
        name = f"BadName{i}" if i % 2 else f"good_name_{i}"
        (repos / f"repo_{i}.py").write_text(f"def load():\n    return {i}\n\n\ndef {name}():\n    return {i}\n",
                                            encoding="utf-8")
        (views / f"view_{i}.py").write_text(f"from src.repositories.repo_{i} import load\n\n\n"
                                            f"def show_{i}():\n    return load()\n", encoding="utf-8")


@pytest.fixture
def walks(monkeypatch):
    """The number of times the project's source files are listed (each listing walks the whole tree)"""
    count = [0]
    real = ProjectScanner.list_files

    def counting(self):
        count[0] += 1
        return real(self)

    monkeypatch.setattr(ProjectScanner, "list_files", counting)
    return count


def _check_args(path, fmt="json"):
    return Namespace(path=str(path), config=None, language=None, format=fmt, severity="info")


@pytest.mark.parametrize("n", [3, 12])
def test_directory_check_walks_the_tree_once(tmp_path, capsys, walks, n):
    _write_project(tmp_path, n)
    cmd_check(_check_args(tmp_path))
    capsys.readouterr()
    assert walks[0] == 1


@pytest.mark.parametrize("n", [3, 12])
def test_report_walks_the_tree_a_fixed_number_of_times(tmp_path, walks, n):
    _write_project(tmp_path, n)
    cmd_report(Namespace(path=str(tmp_path), format="json", output=str(tmp_path / "report.json")))
    # scan_project walks the tree once, and the file checks, suggest_refactoring and get_dependency_report share
    # one snapshot, whatever the number of files
    assert walks[0] == 2


@pytest.mark.parametrize("n", [3, 12])
def test_the_check_project_tool_walks_the_tree_once(tmp_path, walks, n):
    """The MCP tool check_project, the builder of check <dir>: the files' checks and the directory's result (the links
    its walk did not enter) are read in one snapshot (links-named, round 4)"""
    from headrace.tools.project_tools import CheckProjectTool
    _write_project(tmp_path, n)
    CheckProjectTool().execute_tool(Headrace(str(tmp_path)), {"path": ".", "detail": "full"})
    assert walks[0] == 1


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)


@pytest.mark.parametrize("staged", [True, False])
def test_pre_commit_walks_the_tree_once(tmp_path, monkeypatch, walks, staged):
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    _write_project(tmp_path, 6)
    _git(tmp_path, "init", "-q")
    if staged:
        _git(tmp_path, "add", "-A")
    else:
        _git(tmp_path, "add", "pyproject.toml")
        for path in sorted((tmp_path / "src").rglob("*.py")):
            _git(tmp_path, "add", "--intent-to-add", str(path.relative_to(tmp_path)))
    monkeypatch.chdir(tmp_path)
    run_pre_commit(staged=staged)
    assert walks[0] == 1


def test_directory_check_gives_the_verdicts_of_per_file_checks(tmp_path, capsys):
    _write_project(tmp_path, 8)
    cmd_check(_check_args(tmp_path))
    directory = json.loads(capsys.readouterr().out)

    guard = Headrace(str(tmp_path))
    expected_files, expected_violations = [], []
    for rel in core_directory_listing._code_files_under(tmp_path, tmp_path, guard.language, guard.in_scope, gitignore=None)[0]:
        result = guard.check_file(rel)
        expected_violations.extend({"type": v.type, "severity": v.severity, "message": v.message, "line": v.line,
                                    "file": v.file, "suggestion": v.suggestion,
                                    **{key: v.__dict__[key] for key in ("rule_id", "rule_source") if key in v.__dict__}}
                                   for v in result.violations)
        expected_files.append({"file": result.file, "risk_score": result.risk_score, "go_ahead": result.go_ahead,
                               "risk_level": result.risk_level, "violations_count": len(result.violations),
                               "skipped_checks": list(result.skipped_checks), "skips": [],  # no cut (design K3)
                               # present when not empty (feature wish W2, ruling A2 of 2026-11-20)
                               **({"score_points": result.score_points} if result.score_points else {}),
                               **({"block_reason": result.block_reason} if result.block_reason else {}),
                               # present when a check ran for the file (step 5b of the result design)
                               **({"analysis_mode": result.analysis_mode} if result.analysis_mode else {})})
    assert directory["violations"] == expected_violations
    assert directory["files"] == expected_files
    # The project is built so that the checks that read the scan results find something
    types = {v["type"] for v in directory["violations"]}
    assert {"dependency", "duplication", "naming"} <= types


def test_scan_snapshot_holds_the_results_only_within_the_block(tmp_path, walks):
    _write_project(tmp_path, 2)
    guard = Headrace(str(tmp_path))
    with guard.scan_snapshot() as snapshot:
        (tmp_path / "src" / "views" / "late.py").write_text("x = 1\n", encoding="utf-8")
        assert guard.project_map is snapshot
        assert "src/views/late.py" not in {f["path"] for f in guard.project_map["files"]}
    assert walks[0] == 1
    # Outside the block every read looks for changes again
    assert "src/views/late.py" in {f["path"] for f in guard.project_map["files"]}
    assert walks[0] == 2


JVM_RULES = """\
layers:
  - name: web
    pattern: "src/main/java/com/acme/web/**"
    forbidden_dependencies: [repo]
  - name: repo
    pattern: "src/main/java/com/acme/repo/**"
scope: ["src/main/java/com/acme/web/**"]
"""


def _write_scoped_java_project(root, n):
    """A Java project with layers and a scope: n web classes in scope, each importing one of n repository classes
    outside it"""
    (root / "pom.xml").write_text("<project/>", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(JVM_RULES, encoding="utf-8")
    web, repo = root / "src/main/java/com/acme/web", root / "src/main/java/com/acme/repo"
    web.mkdir(parents=True)
    repo.mkdir(parents=True)
    for i in range(n):
        (repo / f"Repo{i}.java").write_text(f"package com.acme.repo;\n\npublic class Repo{i} {{}}\n",
                                            encoding="utf-8")
        (web / f"View{i}.java").write_text(f"package com.acme.web;\n\nimport com.acme.repo.Repo{i};\n\n"
                                           f"public class View{i} {{}}\n", encoding="utf-8")


@pytest.mark.parametrize("n", [3, 12])
def test_directory_check_of_a_scoped_java_project_reads_the_disk_signature_once(tmp_path, capsys, monkeypatch, n):
    """With a scope, the JVM package index is checked against the Java and Kotlin files on disk (their paths,
    sizes and mtimes): within one scan snapshot that signature is read once, not once per checked file"""
    from headrace.core import CoreChecker
    _write_scoped_java_project(tmp_path, n)
    count = [0]
    real = CoreChecker._family_signature

    def counting(self, family):
        count[0] += 1
        return real(self, family)

    monkeypatch.setattr(CoreChecker, "_family_signature", counting)
    cmd_check(_check_args(tmp_path))
    out = json.loads(capsys.readouterr().out)
    assert sum(v["type"] == "dependency" for v in out["violations"]) == n
    assert count[0] == 1


def test_the_disk_signature_is_read_on_every_check_outside_a_snapshot(tmp_path, monkeypatch):
    """Outside a snapshot each check looks at the files on disk again, so a long-running process sees every change"""
    from headrace.core import CoreChecker
    _write_scoped_java_project(tmp_path, 2)
    count = [0]
    real = CoreChecker._family_signature

    def counting(self, family):
        count[0] += 1
        return real(self, family)

    monkeypatch.setattr(CoreChecker, "_family_signature", counting)
    guard = Headrace(str(tmp_path))
    guard.check_file("src/main/java/com/acme/web/View0.java")
    first = count[0]
    guard.check_file("src/main/java/com/acme/web/View1.java")
    assert first >= 1 and count[0] > first
    with guard.scan_snapshot():
        before = count[0]
        guard.check_file("src/main/java/com/acme/web/View0.java")
        guard.check_file("src/main/java/com/acme/web/View1.java")
        assert count[0] - before == 1
    guard.check_file("src/main/java/com/acme/web/View0.java")
    assert count[0] - before == 2


def test_directory_check_with_layers_classifies_files_in_linear_time(tmp_path, capsys, monkeypatch):
    """Which configured layer matches no scanned file is worked out once per scan snapshot, not once per checked
    file (which made the directory mode grow with the square of the number of files): four times the files cost
    about four times the layer classifications"""
    from headrace.checkers.dependency import DependencyChecker
    count = [0]
    real = DependencyChecker._get_layer

    def counting(self, file_path):
        count[0] += 1
        return real(self, file_path)

    monkeypatch.setattr(DependencyChecker, "_get_layer", counting)
    counts = {}
    for n in (6, 24):
        root = tmp_path / str(n)
        root.mkdir()
        _write_project(root, n)
        count[0] = 0
        cmd_check(_check_args(root))
        capsys.readouterr()
        counts[n] = count[0]
    # Each check classifies its own file and its imports, and the scan's cycle detection every file
    assert counts[24] <= 4.5 * counts[6], counts
    assert counts[24] <= 6 * 48, counts


# ---------- docs/API.md ----------

def test_api_md_documents_scan_snapshot(tmp_path):
    """The Headrace table has one row for scan_snapshot: a context manager, project_map is the scan results of its
    start, a nested call reuses the snapshot, and outside the block project_map refreshes again"""
    from pathlib import Path
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    rows = [line for line in api.splitlines() if line.startswith("| `scan_snapshot()`")]
    assert len(rows) == 1, rows
    for phrase in ("A context manager", "`project_map` is the scan results taken when the block starts",
                   "a nested `scan_snapshot()` reuses the snapshot of the outer one",
                   "after the block, `project_map` looks for changes on every access again"):
        assert phrase in rows[0], phrase
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    with guard.scan_snapshot() as outer:
        assert guard.project_map is outer
        (tmp_path / "b.py").write_text("def g():\n    return 2\n", encoding="utf-8")
        with guard.scan_snapshot() as inner:
            assert inner is outer and guard.project_map is outer
    assert any(entry["path"] == "b.py" for entry in guard.project_map["files"])
