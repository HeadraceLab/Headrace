"""The independent look at line k2-scan (2026-12-22 evening; findings k2scan-1 to k2scan-4, the checker's report):

- k2scan-1: a project given by a RELATIVE path with a directory part is read as the same project given absolutely;
  the source row's reads are judged against the project's absolute place, so no file is dropped in silence (main
  read them: the regression of the line, held on every road).
- k2scan-2: an entry of the scan caches made before the line (which read a link's target) is never
  used: the key of an entry holds the program that wrote it (tests/test_key_by_the_code.py).
- k2scan-3: no sentence of the unreleased CHANGELOG says that the scan reads a source file through a link wherever it
  leads.
- k2scan-4: one place decides whether the edges of scan results are whole (resolution.edge_cut_notes, and the
  predicate of a record that leaves the edges short, Cut.leaves_edges_short, which the build of the map asks too);
  every output that shows the map (the trend, graph.json, the diagram, the cycle suggestions) takes its notes there,
  so the record of a link not read is said in each."""
import json
import os
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links of POSIX")

BODY = ("    count = 0\n    total = 0\n    data = {}\n    with open(path) as handle:\n        for line in handle:\n"
        "            count += 1\n            total += len(line)\n            data[line.strip()] = count\n"
        "    return json.dumps(data) + os.sep\n")
NOTE = ("cannot read src/a.py: a symbolic link that leads outside the project; its names, imports and bodies are not in "
        "the scan's results and no check of another file reads it, so a duplicate body with it is not found and a "
        "dependency cycle through its imports is not seen")


def _relative_project(tmp_path, monkeypatch):
    """tmp_path/proj holding a cycle a <-> b and two files with one body (sub/x.py, sub/y.py); the current directory
    tmp_path, so that "proj" is a relative path with a directory part; the project's absolute path"""
    root = tmp_path / "proj"
    (root / "sub").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "a.py").write_text("import b\n\n\ndef fa():\n    return b.fb\n", encoding="utf-8")
    (root / "b.py").write_text("import a\n\n\ndef fb():\n    return a.fa\n", encoding="utf-8")
    (root / "sub" / "x.py").write_text("import os\nimport json\n\n\ndef one(path):\n" + BODY, encoding="utf-8")
    (root / "sub" / "y.py").write_text("import os\nimport json\n\n\ndef two(path):\n" + BODY, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return root


def _paths(project_map):
    return sorted(entry["path"] for entry in project_map["files"])


# ---------- k2scan-1: a relative project ----------

def test_the_scanner_of_a_relative_project_reads_every_file(tmp_path, monkeypatch):
    from headrace.scanner import ProjectScanner
    root = _relative_project(tmp_path, monkeypatch)
    relative = ProjectScanner(Path("proj"), gitignore=None).scan()
    absolute = ProjectScanner(root, gitignore=None).scan()
    assert _paths(relative) == _paths(absolute) == ["a.py", "b.py", "sub/x.py", "sub/y.py"]
    assert relative["functions"].keys() == absolute["functions"].keys() and relative["functions"]


def test_the_dependency_graph_of_a_relative_project_finds_the_cycle(tmp_path, monkeypatch):
    from headrace.dep_graph import build_dep_graph
    root = _relative_project(tmp_path, monkeypatch)
    cycles = build_dep_graph("proj", gitignore=None).detect_cycles()
    assert cycles and cycles == build_dep_graph(str(root), gitignore=None).detect_cycles()


def test_the_scanning_and_the_checker_of_a_relative_project_read_the_files(tmp_path, monkeypatch):
    from headrace.scanning import ProjectScanning
    root = _relative_project(tmp_path, monkeypatch)
    scanning = ProjectScanning("proj", language="python", gitignore=None)
    assert _paths(scanning.project_map) == _paths(ProjectScanning(str(root), language="python",
                                                                  gitignore=None).project_map)
    from headrace import Headrace
    from headrace.core import CoreChecker
    guard = Headrace(str(root))
    checker = CoreChecker(Path("proj"), "python", guard._checker.config, gitignore=None)
    result = checker.check_file("sub/x.py", guard.project_map)
    assert not [v for v in result.violations if v.type == "file"], result.violations


def test_the_api_the_mcp_and_the_command_line_of_a_relative_project_read_the_files(tmp_path, monkeypatch, capsys):
    from headrace import Headrace, cli
    from headrace.tools import get_all_tools
    root = _relative_project(tmp_path, monkeypatch)
    assert _paths(Headrace("proj").scan_project()) == ["a.py", "b.py", "sub/x.py", "sub/y.py"]
    tool = next(t for t in get_all_tools() if t.get_name() == "scan_project")
    answer = tool.execute_tool(Headrace("proj"), {"detail": "full"})
    assert sorted(entry["path"] for entry in answer["files"]) == ["a.py", "b.py", "sub/x.py", "sub/y.py"]
    for argv, cwd in ((["check", "proj/sub", "--format", "json"], tmp_path), (["check", ".", "--format", "json"], root)):
        monkeypatch.chdir(cwd)
        monkeypatch.setattr(sys, "argv", ["headrace", *argv])
        cli.main()
        found = json.loads(capsys.readouterr().out)
        assert [v for v in found["violations"] if v["type"] == "duplicate_content"], (argv, found["violations"])


# ---------- k2scan-2: the scan caches made before the line are not used ----------

# ---------- k2scan-3: one version, one sentence ----------

def test_no_unreleased_sentence_says_the_scan_reads_a_link_wherever_it_leads():
    from _changelog import section
    unreleased = section("0.1.0")
    assert "a source file the scan lists is read through a link wherever it leads" not in unreleased


# ---------- k2scan-4: one place decides whether the edges are whole ----------

def _linked_project(tmp_path):
    project, outside = tmp_path / "work" / "proj", tmp_path / "outside"
    (project / "src").mkdir(parents=True)
    outside.mkdir()
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "src" / "b.py").write_text("import a\n", encoding="utf-8")
    (outside / "x.py").write_text("import b\n", encoding="utf-8")
    os.symlink("../../../outside/x.py", project / "src" / "a.py")
    return project


def test_a_record_that_leaves_the_edges_short_is_decided_in_one_place():
    from headrace.result_notes import Cut
    assert Cut(cause="budget", rule="r", words="w").leaves_edges_short()
    assert Cut(cause="budget", rule="r", words="w", checks=("dependency_cycle",)).leaves_edges_short()
    assert not Cut(cause="budget", rule="r", words="w", checks=("size",)).leaves_edges_short()


def test_every_output_that_shows_the_map_says_the_link_not_read(tmp_path):
    from headrace import Headrace
    from headrace.dep_graph import build_dep_graph
    from headrace.resolution import edge_cut_notes
    project = _linked_project(tmp_path)
    guard = Headrace(str(project))
    assert NOTE in edge_cut_notes(guard.project_map, guard.project_path)
    assert NOTE in guard.edge_notes  # the trend's not_checked, the cycle suggestions, the diagrams and MCP notes
    assert NOTE in build_dep_graph(str(project), gitignore=None).edge_notes  # the diagram of the dependency graph
    from headrace.sync import DataSync  # the graph object of an exported graph.json
    assert NOTE in DataSync(str(project))._to_graph_json(guard.project_map)["graph"].get("notes", [])


# ---------- the second look (k2scanb-1, k2scanb-x1, k2scanb-2) ----------

def _moving_link(tmp_path):
    """proj/src/a.py a link to ../lib/x.py; proj/lib a real directory of the project. The file's stat is made old, so
    that a kept record of it is outside the racy window"""
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "lib").mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    target = root / "lib" / "x.py"
    target.write_text("def inside_or_not():\n    return 1\n", encoding="utf-8")
    os.utime(target, (1_000_000_000, 1_000_000_000))
    os.symlink("../lib/x.py", root / "src" / "a.py")
    return root


def _lib_moves_out(root):
    """lib moves out of the project and proj/lib becomes a link to it: x.py keeps its inode, size and times, and its
    real path through src/a.py now leaves the project"""
    os.rename(root / "lib", root.parent / "lib_out")
    os.symlink("../lib_out", root / "lib")


def _lib_comes_in(root):
    os.unlink(root / "lib")
    os.rename(root.parent / "lib_out", root / "lib")


def _kept(root):
    from headrace.incremental import IncrementalScanner
    scanner = IncrementalScanner(str(root), gitignore=None)
    st = os.stat(root / "src" / "a.py")
    scanner.update_cache("src/a.py", {"functions": ["inside_or_not"]}, save=False,
                         fingerprint=(st.st_mtime, st.st_size, st.st_ino, st.st_ctime), file_hash="abc")
    scanner._cache["src/a.py"].last_scan_time = st.st_mtime + 10_000
    return scanner


def test_a_kept_record_is_not_reused_once_the_project_no_longer_holds_the_file(tmp_path):
    """k2scanb-1: the record kept while the link's real path was inside is not used once it leads outside, neither
    by a new process (reusable_result) nor by a running one (is_changed): the read judges it again"""
    root = _moving_link(tmp_path)
    scanner = _kept(root)
    assert scanner.reusable_result("src/a.py") is not None and not scanner.is_changed("src/a.py")  # the twin
    _lib_moves_out(root)
    assert scanner.reusable_result("src/a.py") is None
    assert scanner.is_changed("src/a.py")


def test_a_kept_record_of_a_link_not_read_is_not_kept_once_the_project_holds_the_file(tmp_path):
    """k2scanb-x1, the mirror: a record made while the link led outside is changed once its real path comes inside"""
    root = _moving_link(tmp_path)
    _lib_moves_out(root)
    scanner = _kept(root)
    assert not scanner.is_changed("src/a.py")
    _lib_comes_in(root)
    assert scanner.is_changed("src/a.py")


def test_the_trend_says_the_cause_of_a_cut_in_the_words_of_its_own_record(tmp_path):
    """k2scanb-2: a snapshot cut by a link not read names no Rust glob search; the record's own words say why"""
    from headrace import trend
    root = tmp_path / "proj"
    root.mkdir()
    for now in (1.0, 120.0):
        trend.append_snapshot(root, trend.build_snapshot({"files": []}, now=now, not_checked=[NOTE], cycles=int(now)))
    notes = trend.trend_report(root)["notes"]
    assert NOTE in notes and not [note for note in notes if "Rust glob" in note], notes
