"""Mixed-language projects: a project may hold Python and JS/TS source side by side.

- The scan collects the files of both families every project may hold (Python, JS/TS) whatever the project language,
  plus the project language's own extensions (in a Go project .go, in a Java or Kotlin project .java and .kt, Kotlin
  scripts left out, in a Rust project .rs, the target and vendor directories of cargo left out); each file is parsed by its own extension, the same rule as single-file checks
  (checkers.base.language_for_path), so the dependency graph, cycle detection and duplicate detection see the whole
  project.
- Each file entry records its language, and the scan results count files per language.
- Duplicate detection compares only files of the same language family; layer checks resolve each file's imports by
  its own language.
- When the scan finds no file of the project language, a warning is logged and scan_project returns it.
- get_supported_extensions() gives the extensions the scan collects.
- Cache entries written before file entries recorded their language (incremental format 3, parallel format 4), and
  entries written before JS/TS type-only imports left the scan dependencies (incremental format 4, parallel format 5),
  are parsed again by a new process.
- Headrace's own package has no file-level circular dependency.
"""
import shutil
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace import scanning as scanning_module
from headrace.checkers import base
from headrace.checkers.base import is_code_file, language_for_path
from headrace.scanner import JS_TS_SUFFIXES, PYTHON_SUFFIXES, ProjectScanner
from headrace.scanning import ProjectScanning
from headrace.tools.scan_tools import AnalyzeArchitectureTool, ScanProjectTool

from _mixed_language_scan import SRC_PACKAGE, _write, _js_extra_line

CANDIDATE_EXTENSIONS = sorted(
    {ext for exts in ProjectScanner.EXTENSION_MAP.values() for ext in exts}
    | set(base.PYTHON_EXTENSIONS + base.JAVASCRIPT_EXTENSIONS + base.TYPESCRIPT_EXTENSIONS)
    | {".pyx", ".pxd", ".kts", ".md", ".json", ".txt", ".yaml", ".toml", ".html", ".css"}
)


MIXED_FILES = {
    "server/app.py": "from server import store\n\n\ndef handle_request():\n    return store.load_items()\n",
    "server/store.py": "def load_items():\n    return []\n",
    "web/main.js": "const api = require('./api');\nfunction renderPage() { return api.fetchItems(); }\n",
    "web/api.js": "export function fetchItems() { return []; }\n",
}


@pytest.fixture
def python_marked(tmp_path):
    """A mixed project whose marker files make it a Python project"""
    return _write(tmp_path, {"pyproject.toml": "", **MIXED_FILES})


@pytest.fixture
def js_marked(tmp_path):
    """The same mixed project with a package.json only: a JavaScript project"""
    return _write(tmp_path, {"package.json": "{}", **MIXED_FILES})


def _paths(project_map):
    return sorted(entry["path"] for entry in project_map["files"])


# ---------- Scan scope ----------

@pytest.mark.parametrize("language", sorted(ProjectScanner.EXTENSION_MAP))
def test_scanned_extensions_are_the_code_files_of_that_project_language(language):
    """The scanner collects exactly the extensions that single-file checks treat as code files for that project language"""
    scanned = set(ProjectScanner(Path("."), language, gitignore=None).supported_extensions)
    expected = {ext for ext in CANDIDATE_EXTENSIONS if is_code_file("pkg/mod" + ext, language)}
    assert scanned == expected, (language, sorted(scanned ^ expected))


@pytest.mark.parametrize("language", sorted(ProjectScanner.EXTENSION_MAP))
def test_scan_always_covers_python_and_js_ts(language):
    scanned = set(ProjectScanner(Path("."), language, gitignore=None).supported_extensions)
    assert set(PYTHON_SUFFIXES) | set(JS_TS_SUFFIXES) | set(ProjectScanner.EXTENSION_MAP[language]) == scanned


@pytest.mark.parametrize("fixture", ["python_marked", "js_marked"])
def test_mixed_project_scan_lists_both_languages(fixture, request):
    root = request.getfixturevalue(fixture)
    project_map = Headrace(str(root)).scan_project()
    assert _paths(project_map) == ["server/app.py", "server/store.py", "web/api.js", "web/main.js"]
    assert project_map["languages"] == {"javascript": 2, "python": 2}
    languages = {entry["path"]: entry["language"] for entry in project_map["files"]}
    assert languages == {"server/app.py": "python", "server/store.py": "python",
                         "web/api.js": "javascript", "web/main.js": "javascript"}
    for entry in project_map["files"]:
        assert "parse_error" not in entry, entry


@pytest.mark.parametrize("fixture", ["python_marked", "js_marked"])
def test_each_file_is_parsed_by_its_own_extension(fixture, request):
    root = request.getfixturevalue(fixture)
    project_map = Headrace(str(root)).scan_project()
    by_path = {entry["path"]: entry for entry in project_map["files"]}
    assert by_path["server/app.py"]["functions"] == ["handle_request"]
    assert by_path["web/main.js"]["functions"] == ["renderPage"]
    assert by_path["web/api.js"]["functions"] == ["fetchItems"]
    assert project_map["imports"]["server/app.py"] == ["server.store"]
    assert project_map["imports"]["web/main.js"] == ["./api"]


def test_typescript_files_are_labelled_typescript(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n", "ui/view.ts": "export function show() {}\n"})
    project_map = Headrace(str(root)).scan_project()
    assert project_map["languages"] == {"python": 1, "typescript": 1}


def test_other_project_language_keeps_its_own_files_and_adds_python_and_js(tmp_path):
    root = _write(tmp_path, {"go.mod": "module example.com/demo\n",
                             "main.go": "package main\n\nfunc main() {}\n",
                             "tools/gen.py": "def generate():\n    return 1\n",
                             "web/app.js": "function start() {}\n"})
    guard = Headrace(str(root))
    assert guard.language == "go"
    project_map = guard.scan_project()
    assert _paths(project_map) == ["main.go", "tools/gen.py", "web/app.js"]
    assert project_map["languages"] == {"go": 1, "javascript": 1, "python": 1}
    by_path = {entry["path"]: entry for entry in project_map["files"]}
    assert by_path["main.go"]["functions"] == ["main"]
    assert by_path["tools/gen.py"]["functions"] == ["generate"]
    assert by_path["web/app.js"]["functions"] == ["start"]


@pytest.mark.parametrize("marker, language", [("pom.xml", "java"), ("build.gradle.kts", "kotlin")])
def test_a_jvm_project_keeps_both_jvm_extensions_and_adds_python_and_js(tmp_path, marker, language):
    """A Java project scans its .kt files too and a Kotlin project its .java files, each labelled by its extension;
    build.gradle.kts is a build script, not a source file"""
    root = _write(tmp_path, {marker: "\n",
                             "src/com/acme/Main.java": "package com.acme;\n\nclass Main {\n    void run() {}\n}\n",
                             "src/com/acme/Jobs.kt": "package com.acme\n\nfun schedule() {}\n",
                             "tools/gen.py": "def generate():\n    return 1\n",
                             "web/app.js": "function start() {}\n"})
    guard = Headrace(str(root))
    assert guard.language == language
    project_map = guard.scan_project()
    assert _paths(project_map) == ["src/com/acme/Jobs.kt", "src/com/acme/Main.java", "tools/gen.py", "web/app.js"]
    assert project_map["languages"] == {"java": 1, "javascript": 1, "kotlin": 1, "python": 1}
    by_path = {entry["path"]: entry for entry in project_map["files"]}
    assert by_path["src/com/acme/Main.java"]["functions"] == ["run"]
    assert by_path["src/com/acme/Jobs.kt"]["functions"] == ["schedule"]
    assert project_map["warnings"] == []


def test_a_rust_project_keeps_its_rs_files_and_adds_python_and_js(tmp_path):
    """A Rust project scans its .rs files with their module and crate, and its Python and JS files; target/ and vendor/
    next to a Cargo.toml are build output and vendored crates, at any depth"""
    root = _write(tmp_path, {"Cargo.toml": "[workspace]\nmembers = [\"core\"]\n",
                             "core/Cargo.toml": "[package]\nname = \"app-core\"\n",
                             "core/src/lib.rs": "pub mod store;\n",
                             "core/src/store.rs": "pub fn load() {}\n",
                             "core/target/debug/build/out.rs": "pub fn generated() {}\n",
                             "core/vendor/dep/src/lib.rs": "pub fn vendored() {}\n",
                             "tools/gen.py": "def generate():\n    return 1\n",
                             "web/app.js": "function start() {}\n"})
    guard = Headrace(str(root))
    assert guard.language == "rust"
    project_map = guard.scan_project()
    assert _paths(project_map) == ["core/src/lib.rs", "core/src/store.rs", "tools/gen.py", "web/app.js"]
    assert project_map["languages"] == {"javascript": 1, "python": 1, "rust": 2}
    by_path = {entry["path"]: entry for entry in project_map["files"]}
    assert (by_path["core/src/store.rs"]["module"], by_path["core/src/store.rs"]["crate"]) == ("store", "app_core")
    assert by_path["core/src/store.rs"]["functions"] == ["load"]
    # each directory a file switched off is named with that file (design K5, line L1)
    assert project_map["warnings"] == [
        "core/Cargo.toml: marks core/target as the build output of a Rust crate, a directory the scan does not enter; "
        "no file under it is checked",
        "core/Cargo.toml: marks core/vendor as vendored dependencies, a directory the scan does not enter; no file "
        "under it is checked"]


@pytest.mark.parametrize("fixture", ["python_marked", "js_marked"])
def test_full_warm_start_and_parallel_scans_agree_on_mixed_projects(fixture, request):
    root = request.getfixturevalue(fixture)
    full = Headrace(str(root)).scan_project()
    # A new instance reuses the incremental cache on disk (warm start)
    warm = Headrace(str(root)).scan_project()
    parallel = ProjectScanning(root, gitignore=None).scan_parallel()
    assert warm == full
    assert parallel == full


def test_dependency_report_and_architecture_cover_every_file(python_marked):
    _write(python_marked, {"web/api.js": "const main = require('./main');\nexport function fetchItems() { return main; }\n"})
    guard = Headrace(str(python_marked))
    report = guard.get_dependency_report()
    assert report["total_files"] == 4
    assert report["file_cycles"] == [["web/api.js", "web/main.js"]] or \
        report["file_cycles"] == [["web/main.js", "web/api.js"]]
    assert AnalyzeArchitectureTool().execute(guard, {})["file_count"] == 4


@pytest.mark.parametrize("language", sorted(ProjectScanner.EXTENSION_MAP))
def test_get_supported_extensions_gives_what_the_scan_collects(tmp_path, language):
    """One file per candidate extension: the extensions of the files the scan lists are get_supported_extensions()"""
    _write(tmp_path, {f"src/m{index}{ext}": "\n" for index, ext in enumerate(CANDIDATE_EXTENSIONS)})
    guard = Headrace(str(tmp_path), language=language)
    collected = sorted({Path(entry["path"]).suffix for entry in guard.scan_project()["files"]})
    assert guard.get_supported_extensions() == collected
    if language == "go":
        assert {".go", ".py", ".ts"} <= set(collected)
    if language in ("java", "kotlin"):
        assert {".java", ".kt", ".py", ".ts"} <= set(collected) and ".kts" not in collected
    if language == "rust":
        assert {".rs", ".py", ".ts"} <= set(collected)


# ---------- Duplicate and layer checks stay within each language ----------

def test_duplicates_are_reported_only_within_a_language_family(tmp_path):
    root = _write(tmp_path, {
        "pyproject.toml": "",
        "pkg/loader.py": "def load_config():\n    return {}\n",
        "pkg/other.py": "def load_config():\n    return {}\n",
        "web/loader.js": "function load_config() { return {}; }\n",
        "web/other.js": "function load_config() { return {}; }\n",
    })
    guard = Headrace(str(root))

    def duplicates(rel):
        return [v.message for v in guard.check_file(rel).violations if v.type == "duplication"]

    assert len(duplicates("pkg/loader.py")) == 1 and "pkg/other.py" in duplicates("pkg/loader.py")[0]
    assert "web/" not in duplicates("pkg/loader.py")[0]
    assert len(duplicates("web/loader.js")) == 1 and "web/other.js" in duplicates("web/loader.js")[0]
    assert "pkg/" not in duplicates("web/loader.js")[0]


LAYER_RULES = ("layers:\n"
               "  - {name: ui, pattern: 'web/**', forbidden_dependencies: []}\n"
               "  - {name: core, pattern: 'core/**', forbidden_dependencies: [ui]}\n")


def test_layer_checks_resolve_each_file_by_its_own_language(tmp_path):
    root = _write(tmp_path, {
        "pyproject.toml": "",
        ".headrace/rules.yaml": LAYER_RULES,
        "core/__init__.py": "",
        "core/model.py": "def make_model():\n    return 1\n",
        "core/bad.js": "import { draw } from '../web/view.js';\nexport function leak() { return draw; }\n",
        "core/bad.py": "from web import view\n",
        "web/__init__.py": "",
        "web/view.py": "from core import model\n",
        "web/view.js": "export function draw() { return 1; }\n",
    })
    guard = Headrace(str(root))

    def layer_violations(rel):
        return [v for v in guard.check_file(rel).violations if v.type == "dependency"]

    assert len(layer_violations("core/bad.js")) == 1
    assert len(layer_violations("core/bad.py")) == 1
    assert layer_violations("web/view.py") == []
    assert layer_violations("web/view.js") == []
    report = guard.get_dependency_report()
    assert report["layer_cycles"] == [["core", "ui"]] or report["layer_cycles"] == [["ui", "core"]]


# ---------- Warning when the project language has no files ----------

def test_scan_project_warns_when_no_file_is_in_the_project_language(tmp_path, monkeypatch):
    logged = []
    monkeypatch.setattr(scanning_module, "write_log", lambda msg, level="info": logged.append((level, msg)))
    root = _write(tmp_path, {"pyproject.toml": "", "web/a.js": "function a() {}\n", "web/b.js": "function b() {}\n"})
    guard = Headrace(str(root))
    result = ScanProjectTool().execute(guard, {"detail": "full"})
    expected = "no python source files found under the project; the scan covered 2 javascript files"
    assert result["warnings"] == _js_extra_line() + [expected]  # that line first (Told 8 of 2026-12-24)
    assert ("warning", expected) in logged
    assert [path for path in _paths(result)] == ["web/a.js", "web/b.js"]


def test_scan_project_warning_with_language_from_the_caller(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n"})
    result = ScanProjectTool().execute(Headrace(str(root), language="typescript"), {"detail": "full"})
    assert result["warnings"] == ["no typescript source files found under the project; the scan covered 1 python file"]


def test_scan_project_warning_for_a_project_without_source_files(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "README.md": "# demo\n"})
    result = ScanProjectTool().execute(Headrace(str(root)), {"detail": "full"})
    assert result["warnings"] == ["no python source files found under the project; the scan found no source files"]


@pytest.mark.parametrize("files, language", [
    ({"pyproject.toml": "", "a.py": "x = 1\n", "b.js": "var b;\n"}, None),
    ({"package.json": "{}", "tsconfig.json": "{}", "a.js": "var a;\n"}, None),
    ({"package.json": "{}", "a.ts": "let a = 1;\n"}, "javascript"),
])
def test_no_warning_when_the_project_language_family_has_files(tmp_path, monkeypatch, files, language):
    logged = []
    monkeypatch.setattr(scanning_module, "write_log", lambda msg, level="info": logged.append((level, msg)))
    root = _write(tmp_path, files)
    result = ScanProjectTool().execute(Headrace(str(root), language=language), {"detail": "full"})
    assert result["warnings"] == _js_extra_line()
    assert not [msg for level, msg in logged if "source files found" in msg]


def test_scan_project_tool_returns_the_cached_scan_results_with_unknown_lengths_as_null(tmp_path):
    """The tool returns a copy of the cached scan results, a function length the scan did not measure (0 there) as
    null and, without the extra, one more warning line (end-to-end campaign 1, P-011)"""
    root = _write(tmp_path, {"pyproject.toml": "", "web/a.js": "function a() {}\n"})
    guard = Headrace(str(root))
    result = ScanProjectTool().execute_tool(guard, {"detail": "full"})
    cached = guard.project_map
    assert result is not cached
    rest = ("files", "functions", "warnings", "warnings_count", "unread_sources")
    assert result["unread_sources"] == {"total": 0, "by_extension": {}}  # follow-up ruling S1
    assert {k: v for k, v in result.items() if k not in rest} == {k: v for k, v in cached.items() if k not in rest}
    assert result["files"] == [{**entry, "function_lines": {name: lines or None for name, lines
                                                            in entry["function_lines"].items()}}
                               for entry in cached["files"]]
    assert result["functions"] == {name: {**info, "lines": info["lines"] or None}
                                   for name, info in cached["functions"].items()}
    assert result["warnings"] == _js_extra_line() + [
        "no python source files found under the project; the scan covered 1 javascript file"]


def test_the_empty_scan_warning_is_logged_once_per_change(tmp_path, monkeypatch):
    logged = []
    monkeypatch.setattr(scanning_module, "write_log", lambda msg, level="info": logged.append((level, msg)))
    root = _write(tmp_path, {"pyproject.toml": "", "web/a.js": "function a() {}\n"})
    guard = Headrace(str(root))
    guard.scan_project()
    guard.scan_project()
    # A rebuild after a change that leaves the warning as it was does not log it again
    _write(root, {"web/a.js": "function a() { return 1; }\n"})
    assert guard.scan_project()["files"][0]["functions"] == ["a"]
    guard.invalidate_cache()
    guard.scan_project()
    first = "no python source files found under the project; the scan covered 1 javascript file"
    warnings = [msg for level, msg in logged if level == "warning" and "source files found" in msg]
    assert warnings == [first]
    # A changed warning is logged
    _write(root, {"web/b.js": "function b() {}\n"})
    guard.scan_project()
    warnings = [msg for level, msg in logged if level == "warning" and "source files found" in msg]
    assert warnings == [first, "no python source files found under the project; the scan covered 2 javascript files"]


# ---------- Command line directory mode ----------

def _run_cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.mark.parametrize("command", ["check", "report"])
def test_directory_mode_warns_when_no_code_file_was_checked(tmp_path, monkeypatch, capsys, command):
    _write(tmp_path, {"pyproject.toml": "", "docs/guide.md": "# guide\n", "src/a.py": "x = 1\n"})
    code, out, err = _run_cli([command, "docs"], monkeypatch, capsys, tmp_path)
    assert "warning: no code files found under docs, nothing was checked" in err
    assert "no code files found" not in out


@pytest.mark.parametrize("command", ["check", "report"])
def test_directory_mode_does_not_warn_when_code_files_were_checked(tmp_path, monkeypatch, capsys, command):
    _write(tmp_path, {"pyproject.toml": "", "src/a.py": "x = 1\n"})
    code, out, err = _run_cli([command, "src"], monkeypatch, capsys, tmp_path)
    assert "no code files found" not in err


def test_directory_mode_checks_both_languages_of_a_mixed_project(python_marked, monkeypatch, capsys):
    code, out, err = _run_cli(["check", ".", "--format", "json"], monkeypatch, capsys, python_marked)
    assert "no code files found" not in err
    for rel in MIXED_FILES:
        assert rel in out


# ---------- Headrace's own package ----------

def test_headrace_package_has_no_file_level_cycles(tmp_path):
    shutil.copytree(SRC_PACKAGE, tmp_path / "src" / "headrace",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    report = Headrace(str(tmp_path), language="python").get_dependency_report()
    assert report["total_files"] > 30
    assert report["file_cycles"] == []


def test_language_for_path_agrees_with_the_scanner_for_every_language():
    """A file the scanner collects is checked in the language it was parsed in"""
    for language in ProjectScanner.EXTENSION_MAP:
        scanner = ProjectScanner(Path("."), language, gitignore=None)
        for ext in scanner.supported_extensions:
            assert scanner.file_language("pkg/mod" + ext) == language_for_path("pkg/mod" + ext, language), (language, ext)
