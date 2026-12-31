"""Minified JavaScript (*.min.js, *.min.mjs, *.min.cjs) is generated code: the scan does not collect it, the directory
mode of check does not check it, and a check of such a file lists the skip in skipped_checks."""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, core
from headrace.cli import main
from headrace.config import ConfigManager

# Duplicates app.js (render), has no test file, and its function name breaks the naming rules: a hand-written file with
# this content would get violations
MINIFIED = "function render(){return 1}function Bad_Name(){return 2}export{render,Bad_Name};\n"
MINIFIED_NAMES = ("public/lib.min.js", "public/mod.min.mjs", "public/common.min.cjs", "public/UPPER.MIN.JS")


def minified_note():
    # looked up at call time, so a missing constant fails the test and not the collection of the module
    return core.MINIFIED_FILE_SKIP


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "app.js").write_text("export function render() {\n  return 0;\n}\n", encoding="utf-8")
    (root / "public").mkdir()
    for name in MINIFIED_NAMES:
        (root / name).write_text(MINIFIED, encoding="utf-8")
    (root / "public" / "plain.js").write_text("export function helper() {\n  return 3;\n}\n", encoding="utf-8")
    return root


def test_scan_leaves_out_minified_files(tmp_path):
    root = _project(tmp_path / "p")
    paths = [entry["path"] for entry in Headrace(str(root)).project_map["files"]]
    assert paths == ["public/plain.js", "src/app.js"]


def test_parallel_and_incremental_scans_leave_out_minified_files(tmp_path):
    from headrace.scanning import ProjectScanning
    root = _project(tmp_path / "p")
    assert [entry["path"] for entry in ProjectScanning(root, "javascript", gitignore=None).scan_parallel()["files"]] == [
        "public/plain.js", "src/app.js"]
    scanning = ProjectScanning(root, "javascript", gitignore=None)
    scanning.project_map
    (root / "public" / "late.min.js").write_text(MINIFIED, encoding="utf-8")
    assert [entry["path"] for entry in scanning.project_map["files"]] == ["public/plain.js", "src/app.js"]


def test_a_minified_file_is_no_source_of_duplicates(tmp_path):
    root = _project(tmp_path / "p")
    assert [v for v in Headrace(str(root)).check_file("src/app.js").violations if v.type == "duplication"] == []


@pytest.mark.parametrize("name", MINIFIED_NAMES)
def test_check_of_a_minified_file_lists_the_skip(tmp_path, name):
    root = _project(tmp_path / "p")
    result = Headrace(str(root)).check_file(name)
    assert result.violations == []
    assert result.go_ahead is True
    assert result.skipped_checks == [minified_note()]


def test_new_code_and_safe_write_notes_for_a_minified_file(tmp_path):
    root = _project(tmp_path / "p")
    guard = Headrace(str(root))
    # web/, not a root dist/, which the scan skips (ruling V4 of 2026-11-13)
    assert guard.check_new_code("web/new.min.js", MINIFIED).skipped_checks == [minified_note()]
    assert guard.skipped_checks("web/new.min.js", MINIFIED) == [minified_note()]


def test_the_note_reads_like_the_generated_file_notes():
    assert minified_note() == "all checks (generated file: minified JavaScript)"


def test_directory_mode_of_check_leaves_out_minified_files(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path / "p")
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(root), "--format", "json"])
    main()
    report = json.loads(capsys.readouterr().out)
    assert sorted(entry["file"] for entry in report["files"]) == ["public/plain.js", "src/app.js"]


def test_files_named_like_minified_files_in_other_ways_are_scanned(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    for name in ("admin.js", "min.js", "terminal.js", "page.minified.js", "a.min.ts"):
        (root / name).write_text("export const x = 1;\n", encoding="utf-8")
    paths = [entry["path"] for entry in Headrace(str(root)).project_map["files"]]
    assert paths == ["a.min.ts", "admin.js", "min.js", "page.minified.js", "terminal.js"]


def test_a_directory_of_minified_files_alone_is_no_inferred_layer(tmp_path):
    root = tmp_path / "p"
    (root / "static" / "views").mkdir(parents=True)
    (root / "static" / "views" / "bundle.min.js").write_text(MINIFIED, encoding="utf-8")
    assert ConfigManager(root).infer_layers(gitignore=None) == []
