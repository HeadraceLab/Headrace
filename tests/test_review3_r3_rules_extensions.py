"""Round-3 leftover fix R3R-1: the scanner's extensions for each language match the code-file detection in checkers.base (.pyw belongs to Python),
and directory mode (check <directory>, report) no longer silently skips source files that single-file checks and pre-commit would both block."""
import json
import sys

import pytest

from headrace import Headrace, cli
from headrace import scanner as scanner_module
from headrace.checkers import base
from headrace.checkers.base import is_code_file, language_for_path
from headrace.languages import language_family
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning

# Candidate extensions: every extension in either table, plus a few that are not code (Cython, docs, config)
CANDIDATE_EXTENSIONS = sorted(
    {ext for exts in ProjectScanner.EXTENSION_MAP.values() for ext in exts}
    | set(base.PYTHON_EXTENSIONS + base.JAVASCRIPT_EXTENSIONS + base.TYPESCRIPT_EXTENSIONS)
    | {".pyx", ".pxd", ".md", ".json", ".txt", ".yaml", ".toml", ".html", ".css"}
)


# JS and TS are one family, and so are Java and Kotlin
_family = language_family


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out + out.err


def run_json(argv, monkeypatch, capsys, cwd):
    """JSON output goes only to stdout; warnings (for example files that fail to parse) go to stderr and must not be mixed in when parsing"""
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out


# ---------- The two extension tables agree ----------

@pytest.mark.parametrize("language", sorted(ProjectScanner.EXTENSION_MAP))
def test_scanner_extensions_match_the_code_file_rule(language):
    """Extensions the scanner collects for a project language = extensions checkers.base treats as code files of that language family (JS and TS are one family, Java and Kotlin another)."""
    scanned = set(ProjectScanner.EXTENSION_MAP[language])
    expected = {ext for ext in CANDIDATE_EXTENSIONS
                if _family(language_for_path("pkg/mod" + ext, language)) == _family(language)}
    assert scanned == expected, (language, sorted(scanned ^ expected))


@pytest.mark.parametrize("language", sorted(ProjectScanner.EXTENSION_MAP))
def test_every_scanned_extension_is_a_code_file(language):
    for ext in ProjectScanner.EXTENSION_MAP[language]:
        # The walk compares a suffix as written and the code-file rule lower-cases it, so the table holds the
        # lower-case form of every suffix (R's .R and .Rmd beside .r and .rmd)
        assert ext.lower() in ProjectScanner.EXTENSION_MAP[language] and ext.startswith("."), ext
        assert is_code_file("pkg/mod" + ext, language), (language, ext)


def test_python_suffix_tuple_matches_the_code_file_rule():
    assert set(scanner_module.PYTHON_SUFFIXES) == set(base.PYTHON_EXTENSIONS)
    assert set(scanner_module.JS_TS_SUFFIXES) == set(base.JAVASCRIPT_EXTENSIONS + base.TYPESCRIPT_EXTENSIONS)


def test_python_scanner_takes_pyw_but_not_cython():
    exts = ProjectScanner.EXTENSION_MAP["python"]
    assert ".pyw" in exts
    # Cython is not a code file for checkers.base (no language-specific checks), so the scanner no longer collects it either
    assert ".pyx" not in exts and language_for_path("m.pyx", "python") is None


# ---------- Scan results (full and parallel scans agree) ----------

@pytest.fixture
def py_project(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "gui.pyw").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "pkg" / "tool.pyw").write_text("def run_tool():\n    return 1\n", encoding="utf-8")
    (tmp_path / "pkg" / "stub.pyi").write_text("def stub() -> int: ...\n", encoding="utf-8")
    (tmp_path / "pkg" / "fine.py").write_text("def fine():\n    return 1\n", encoding="utf-8")
    (tmp_path / "pkg" / "fast.pyx").write_text("cdef int x = 1\n", encoding="utf-8")
    return tmp_path


def test_project_map_lists_pyw_files(py_project):
    project_map = Headrace(str(py_project)).scan_project()
    paths = {f["path"] for f in project_map["files"]}
    assert {"pkg/gui.pyw", "pkg/tool.pyw", "pkg/stub.pyi", "pkg/fine.py"} <= paths
    assert "pkg/fast.pyx" not in paths
    assert project_map["functions"]["run_tool"]["file"] == "pkg/tool.pyw"
    broken = next(f for f in project_map["files"] if f["path"] == "pkg/gui.pyw")
    assert "parse_error" in broken


def test_parallel_scan_lists_the_same_files(py_project):
    full = Headrace(str(py_project)).scan_project()
    parallel = ProjectScanning(py_project, "python", gitignore=None).scan_parallel()
    assert sorted(f["path"] for f in parallel["files"]) == sorted(f["path"] for f in full["files"])


def test_javascript_project_scans_typescript_sources(tmp_path):
    # A .ts file in a JS project without tsconfig: the single-file check treats it as TypeScript, so directory mode must collect it too
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.js").write_text("export function a() { return 1 }\n", encoding="utf-8")
    (tmp_path / "src" / "b.ts").write_text("export function b(): number { return 2 }\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert guard.language == "javascript"
    paths = {f["path"] for f in guard.scan_project()["files"]}
    assert {"src/a.js", "src/b.ts"} <= paths


# ---------- CLI in directory mode ----------

def test_directory_check_blocks_a_broken_pyw(py_project, monkeypatch, capsys):
    code, out = run_json(["check", ".", "--format", "json"], monkeypatch, capsys, py_project)
    assert code == 1, out
    data = json.loads(out)
    files = {r["file"]: r for r in data["files"]}
    assert {"pkg/gui.pyw", "pkg/tool.pyw", "pkg/stub.pyi", "pkg/fine.py"} <= set(files)
    assert files["pkg/gui.pyw"]["go_ahead"] is False
    assert data["go_ahead"] is False


def test_directory_check_of_a_subdirectory_blocks_a_broken_pyw(py_project, monkeypatch, capsys):
    code, out = run(["check", "pkg"], monkeypatch, capsys, py_project)
    assert code == 1, out
    assert "pkg/gui.pyw" in out


def test_report_lists_a_broken_pyw(py_project, monkeypatch, capsys):
    code, out = run_json(["report", ".", "--format", "json"], monkeypatch, capsys, py_project)
    assert code == 0, out
    data = json.loads(out)
    files = {r["file"]: r for r in data["files"]}
    assert files["pkg/gui.pyw"]["go_ahead"] is False
    assert data["summary"]["go_ahead"] is False
    assert "pkg/gui.pyw" in {v["file"] for v in data["violations"] if v["type"] == "parse_error"}
