"""The scan of a multi-language repository (design item 24, cluster C2): every language of the project's set is
scanned, the scan results name the set and the sub-projects, and the warnings keep today's sentence for the primary.

Design tests 18 (a Go module in a Python repository), 19 (an explicit go), 20 (file_language with a set), 24 (the H3
warnings), 28 (the .h rule in the scan), 29 (the sorted family token of the cache keys) and 32 (the precedence of the
API argument over the rules key over detection).
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace import scanning
from headrace.detected_languages import DETECTION_STOPPED_EARLY, detect_languages
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


PYTHON_WITH_GO = {
    "pyproject.toml": "[project]\nname = 'app'\n",
    "app/main.py": "def run():\n    return 1\n",
    "services/api/go.mod": "module example.com/api\n\ngo 1.21\n",
    "services/api/main.go": 'package main\n\nimport "example.com/api/handlers"\n\nfunc main() { handlers.Serve() }\n',
    "services/api/handlers/serve.go": "package handlers\n\nfunc Serve() {}\n",
}


# ---------- 18. A Go module scanned in a Python repository ----------

def test_a_go_module_below_a_python_root_is_scanned(tmp_path):
    guard = Headrace(str(_write(tmp_path, PYTHON_WITH_GO)))
    assert guard.language == "python"
    assert guard.languages == ("python", "go")
    result = guard.scan_project()
    assert result["languages"] == {"go": 2, "python": 1}
    assert result["project_languages"] == ["python", "go"]
    assert result["go_modules"] == {"services/api": "example.com/api"}
    assert result["subprojects"] == {
        "roots": {"go": [{"root": "services/api", "manifest": "services/api/go.mod", "kind": "module"}]},
        "loose": {}}
    assert result["go_links"] == {"workspaces": {}, "replaces": {}}
    assert result["warnings"] == []


def test_the_scan_keys_are_there_for_a_one_language_repository(tmp_path):
    result = Headrace(str(_write(tmp_path, {"app.py": "x = 1\n"}))).scan_project()
    assert result["project_languages"] == ["python"]
    assert result["subprojects"] == {"roots": {}, "loose": {}}
    assert result["go_links"] == {"workspaces": {}, "replaces": {}}


def test_go_links_carry_a_local_replace(tmp_path):
    files = dict(PYTHON_WITH_GO)
    files["services/api/go.mod"] = ("module example.com/api\n\ngo 1.21\n\n"
                                    "replace example.com/lib => ../lib\n")
    files["services/lib/go.mod"] = "module example.com/lib\n"
    files["services/lib/lib.go"] = "package lib\n"
    result = Headrace(str(_write(tmp_path, files))).scan_project()
    assert result["go_links"] == {"workspaces": {},
                                  "replaces": {"services/api": {"example.com/lib": "services/lib"}}}


# ---------- 19. An explicit go ----------

def test_an_explicit_go_scans_exactly_today_s_set(tmp_path):
    files = dict(PYTHON_WITH_GO, **{"web/package.json": "{}\n", "web/src/a.ts": "export const a = 1\n",
                                    "crate/Cargo.toml": "[package]\nname = 'c'\n", "crate/src/lib.rs": "fn f() {}\n"})
    guard = Headrace(str(_write(tmp_path, files)), language="go")
    assert (guard.language, guard.languages) == ("go", ("go",))
    result = guard.scan_project()
    assert result["project_languages"] == ["go"]
    assert set(result["languages"]) == {"go", "python", "typescript"}


def test_an_explicit_list_is_the_exact_set_in_its_order(tmp_path):
    scanning_ = ProjectScanning(_write(tmp_path, PYTHON_WITH_GO), "go, Python", gitignore=None)
    assert (scanning_.language, scanning_.languages) == ("go", ("go", "python"))
    assert ProjectScanning(tmp_path, languages=["typescript", "go"], gitignore=None).languages == ("typescript", "go")


def test_an_explicit_list_with_an_unknown_name_raises(tmp_path):
    with pytest.raises(ValueError, match="language should be .*, not 'fortran'$"):
        ProjectScanning(tmp_path, "go,fortran", gitignore=None)


def test_without_a_language_the_set_is_detected(tmp_path):
    _write(tmp_path, PYTHON_WITH_GO)
    scanning_ = ProjectScanning(tmp_path, gitignore=None)
    assert scanning_.languages == detect_languages(tmp_path, gitignore=None).languages == ("python", "go")


# ---------- 20. file_language with a set ----------

def test_file_language_follows_the_set(tmp_path):
    scanner = ProjectScanner(tmp_path, languages=("typescript", "rust"), gitignore=None)
    assert scanner.language == "typescript"
    assert scanner.file_language("crate/src/lib.rs") == "rust"
    assert scanner.file_language("web/a.ts") == "typescript"
    # The primary only for a suffix of no family
    assert scanner.file_language("notes.txt") == "typescript"
    assert scanner.supported_extensions >= {".rs", ".ts", ".py"}


def test_file_language_of_a_string_is_today_s(tmp_path):
    scanner = ProjectScanner(tmp_path, "typescript", gitignore=None)
    assert scanner.languages == ("typescript",)
    assert scanner.file_language("crate/src/lib.rs") == "typescript"


# ---------- 24. The H3 warnings ----------

TS_ONLY = {"package.json": "{}\n", "tsconfig.json": "{}\n", "src/a.ts": "export const a = 1\n"}


def test_the_primary_warning_stays_and_each_further_explicit_name_without_files_gets_one(tmp_path):
    result = Headrace(str(_write(tmp_path, TS_ONLY)), language="typescript,go,rust").scan_project()
    assert result["warnings"] == [
        "no go source files found under the project; the scan covered 1 typescript file",
        "no rust source files found under the project; the scan covered 1 typescript file"]


def test_the_primary_warning_is_today_s_for_an_explicit_list(tmp_path):
    result = Headrace(str(_write(tmp_path, TS_ONLY)), language="go,typescript").scan_project()
    assert result["warnings"] == ["no go source files found under the project; the scan covered 1 typescript file"]


def test_a_detection_that_stopped_early_adds_its_sentence(tmp_path, monkeypatch):
    files = dict(TS_ONLY)
    files.update({f"pkg/m{i}/go.mod": f"module example.com/m{i}\n" for i in range(40)})
    files["pkg/m0/a.go"] = "package a\n"
    _write(tmp_path, files)
    real = scanning.detect_languages
    monkeypatch.setattr(scanning, "detect_languages",
                        lambda path, *, gitignore: real(path, gitignore=gitignore, budget=60))
    result = Headrace(str(tmp_path)).scan_project()
    assert result["warnings"][-1] == DETECTION_STOPPED_EARLY
    assert DETECTION_STOPPED_EARLY.startswith("language detection stopped early")


def test_a_detected_further_language_adds_no_warning(tmp_path):
    result = Headrace(str(_write(tmp_path, PYTHON_WITH_GO))).scan_project()
    assert result["warnings"] == []


# ---------- 28. The .h rule in the scan ----------

TS_WITH_CPP = {
    "package.json": "{}\n", "tsconfig.json": "{}\n", "src/a.ts": "export const a = 1\n",
    "native/CMakeLists.txt": "project(n)\n",
    "native/src/core.cpp": '#include "core.h"\nint core() { return 1; }\n',
    "native/src/core.h": "int core();\n",
    "ios/Bridge.h": "#import <Foundation/Foundation.h>\n",
    "ios/Bridge.m": "\n",
}


def test_a_header_outside_every_cpp_root_is_dropped_but_known(tmp_path):
    guard = Headrace(str(_write(tmp_path, TS_WITH_CPP)))
    assert guard.languages == ("typescript", "cpp")
    assert guard.cpp_roots == ("native",)
    result = guard.scan_project()
    paths = [entry["path"] for entry in result["files"]]
    assert "native/src/core.h" in paths and "ios/Bridge.h" not in paths
    assert result["cpp_projects"]["unchecked_headers"] == ["ios/Bridge.h"]


def test_a_dropped_header_says_why_it_is_not_checked(tmp_path):
    # review L7: a .h the .h rule leaves out gets a note, not an empty result; a header inside a C++ root is checked
    from headrace.skip_notes import DROPPED_HEADER_NOTE
    assert DROPPED_HEADER_NOTE == ("all checks (a .h outside every C++ sub-project root is not checked as C++; see the "
                                   ".h rule in CONFIG.md section 13)")
    guard = Headrace(str(_write(tmp_path, TS_WITH_CPP)))
    assert guard.check_file("ios/Bridge.h").skipped_checks == [DROPPED_HEADER_NOTE]
    assert DROPPED_HEADER_NOTE not in guard.check_file("native/src/core.h").skipped_checks
    # without C++ among the project languages a .h is not checked either, and says so (decision D8 of 2026-11-12)
    alone = Headrace(str(_write(tmp_path / "ts", {k: v for k, v in TS_WITH_CPP.items() if not k.startswith("native/")})))
    assert alone.languages == ("typescript",)
    assert alone.check_file("ios/Bridge.h").skipped_checks == [
        "all checks (a .h file is checked as C++ only in a C++ project)"]


def test_a_cpp_primary_keeps_every_header(tmp_path):
    guard = Headrace(str(_write(tmp_path, TS_WITH_CPP)), language="cpp")
    assert guard.cpp_roots == ()
    paths = [entry["path"] for entry in guard.scan_project()["files"]]
    assert "ios/Bridge.h" in paths


def test_the_parallel_scan_drops_the_header_too(tmp_path):
    scanning_ = ProjectScanning(_write(tmp_path, TS_WITH_CPP), gitignore=None)
    result = scanning_.scan_parallel()
    assert "ios/Bridge.h" not in [entry["path"] for entry in result["files"]]
    assert result["cpp_projects"]["unchecked_headers"] == ["ios/Bridge.h"]


# ---------- 29. The sorted family token of the cache keys ----------

def test_the_cache_keys_carry_the_sorted_family_tokens(tmp_path):
    scanning_ = ProjectScanning(tmp_path, languages=("typescript", "go"), gitignore=None)
    assert scanning_._entry_key().split(":")[2] == "go+js"  # after the tokens of the program and the interpreter
    assert ProjectScanning(tmp_path, "kotlin", gitignore=None)._entry_key().split(":")[2] == "jvm"


def test_a_primary_change_within_the_set_keeps_the_records(tmp_path):
    one = ProjectScanning(tmp_path, languages=("typescript", "go"), gitignore=None)
    other = ProjectScanning(tmp_path, languages=("go", "javascript"), gitignore=None)
    assert one._entry_key() == other._entry_key()
    assert (ProjectScanning(tmp_path, "java", gitignore=None)._entry_key()
            == ProjectScanning(tmp_path, "kotlin", gitignore=None)._entry_key())


def test_a_new_family_in_the_set_parses_again(tmp_path):
    _write(tmp_path, PYTHON_WITH_GO)
    first = Headrace(str(tmp_path), language="python")
    first.scan_project()
    second = ProjectScanning(tmp_path, languages=("python", "go"), gitignore=None)
    assert second._entry_key() != first._scanner._entry_key()
    assert second.project_map["languages"] == {"go": 2, "python": 1}


# ---------- 32. The precedence: API argument, rules key, detection ----------

def test_the_api_argument_wins_over_the_rules_key(tmp_path):
    files = dict(PYTHON_WITH_GO, **{".headrace/rules.yaml": "language: [python, go]\n"})
    guard = Headrace(str(_write(tmp_path, files)), language="go")
    assert guard.languages == ("go",)
    assert guard._config_manager.languages == ("go",)


def test_the_rules_key_wins_over_detection(tmp_path):
    files = dict(PYTHON_WITH_GO, **{".headrace/rules.yaml": "language: go\n"})
    guard = Headrace(str(_write(tmp_path, files)))
    assert guard._config_manager.get_languages() == ("go",)
    assert (guard.language, guard.languages) == ("go", ("go",))
    assert guard._config_manager.language == "go"


def test_a_wrong_rules_key_falls_back_to_detection(tmp_path):
    files = dict(PYTHON_WITH_GO, **{".headrace/rules.yaml": "language: fortran\n"})
    guard = Headrace(str(_write(tmp_path, files)))
    assert guard.languages == ("python", "go")
    assert guard._config_manager.languages == ("python", "go")
