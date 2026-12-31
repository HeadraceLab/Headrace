"""A file over the tree-sitter size limit leaves its trace in the scan (queue row AZL-23).

The check of such a file says that its functions were not measured ("function length for Go (file larger than
HEADRACE_TREE_SITTER_MAX_KB)", and the duplicate body note in the same words); before AZL-23 the scan recorded nothing
for it, so scan_project, suggest_refactoring, analyze_architecture and dependency_report said nothing. Now the scan
records the fact once, as the file entry's warning, in the check's words: the function length note and, when the
scan hashes bodies (the duplicate body check is on), the duplicate body note, joined by "; ". Each tool that reports
the scan's warnings folds it with the others of its kind. The content and the size limit (both in the key
of the entry) decide it, so the entry is cached with its warning, and a cache an earlier program wrote is not read.

Without tree-sitter (or its grammar) the size limit does not apply and the scan records no such warning: each test
holds that in such an environment instead of being skipped, so the skips of docs/TESTING.md stay as they are.
Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import os
import time
from pathlib import Path

import pytest

from headrace import cli, scanning, tree_sitter_parser
from headrace.guard import Headrace
from headrace.scanner import ProjectScanner
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace.tools.scan_tools import AnalyzeArchitectureTool, ScanProjectTool
from headrace.tools.visualization_tools import DependencyReportTool

import _cache_tokens

LIMIT = "file larger than HEADRACE_TREE_SITTER_MAX_KB"
JS = (f"function length for JavaScript/TypeScript ({LIMIT}); duplicate bodies for JavaScript/TypeScript ({LIMIT})")
JS_LENGTH_ONLY = f"function length for JavaScript/TypeScript ({LIMIT})"
GO = f"function length for Go ({LIMIT}); duplicate bodies for Go ({LIMIT})"
_BODY = "".join(f"  const v{i} = {i} * k;\n" for i in range(60))
# Three functions of 63 lines each: about 3.4 KB, over a limit of 1 KB
BIG_JS = "".join(f"function f{k}(k) {{\n{_BODY}  return k;\n}}\n\n" for k in range(3)) + "module.exports = { f0 };\n"
BIG_GO = "package main\n\n" + "".join(
    f"func F{k}(k int) int {{\n" + "".join(f"\tv{i} := {i} * k\n\t_ = v{i}\n" for i in range(30)) + "\treturn k\n}\n\n"
    for k in range(3))
JS_FILES = {"package.json": "{}\n", "src/big.js": BIG_JS, "src/big2.ts": BIG_JS.replace("module.exports = { f0 };", ""),
            "src/small.js": "function g() {\n  return 1;\n}\nmodule.exports = { g };\n",
            "src/nofunctions.js": "".join(f"const c{i} = {i};\n" for i in range(200))}
GO_FILES = {"go.mod": "module example.com/demo\n\ngo 1.21\n", "main.go": BIG_GO}


def _reads(name: str) -> bool:
    parser = tree_sitter_parser.get_tree_sitter_parser()
    return parser.is_available() and parser.supports_file(name)


def _project(root: Path, files) -> Path:
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


@pytest.fixture
def limit(monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")


def _entry_warnings(root: Path):
    return {entry["path"]: entry.get("warning") for entry in Headrace(str(root)).scan_project()["files"]}


def test_the_scan_records_a_js_file_over_the_limit_once_in_the_words_of_the_check(tmp_path, limit):
    """Mutant: the scanner ignores reason TOO_LARGE (main): the two big files have no warning"""
    root = _project(tmp_path, JS_FILES)
    expected = JS if _reads("a.js") else None
    assert _entry_warnings(root) == {"src/big.js": expected, "src/big2.ts": expected, "src/nofunctions.js": None,
                                     "src/small.js": None}
    lines = [line for line in Headrace(str(root)).scan_project()["warnings"] if LIMIT in line]
    assert lines == ([f"src/big.js: {JS}", f"src/big2.ts: {JS}"] if expected else [])


def test_the_scan_records_a_go_file_over_the_limit(tmp_path, limit):
    """Go measures its functions on its own path (scan_entries/go.py). Mutant: that path ignores TOO_LARGE"""
    root = _project(tmp_path, GO_FILES)
    assert _entry_warnings(root) == {"main.go": GO if _reads("a.go") else None}


def test_the_warning_is_the_notes_of_the_check_of_the_file(tmp_path, limit, monkeypatch, capsys):
    """The words are those of the single-file check: its skipped_checks notes about the size limit, joined by "; "
    (mutant: a sentence of its own, such as "file larger than HEADRACE_TREE_SITTER_MAX_KB; functions not measured")"""
    root = _project(tmp_path, JS_FILES)
    monkeypatch.chdir(root)
    monkeypatch.setattr("sys.argv", ["headrace", "check", "src/big.js", "--no-baseline", "--format", "json"])
    cli.main()
    notes = [note for note in json.loads(capsys.readouterr().out)["skipped_checks"] if LIMIT in note]
    assert _entry_warnings(root)["src/big.js"] == ("; ".join(notes) if notes else None)


@pytest.mark.parametrize("bodies", [True, False])
def test_the_words_are_those_of_the_check_for_every_language_tree_sitter_measures(bodies):
    """The scan builds the warning below the checks' notes (the layers of .headrace/rules.yaml): for each language of
    the function length notes it is those notes, joined. Mutant: TS labelled TypeScript"""
    from headrace.skip_notes import (FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS, content_tree_sitter_skip,
                                   function_length_skip)
    measured = {language: label for language, label in FUNCTION_LENGTH_LABELS.items() if label in FUNCTION_LENGTH_SKIPS}
    assert len(measured) == 10  # JS, TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++
    for language, label in measured.items():
        notes = [function_length_skip(label, tree_sitter_parser.TOO_LARGE)]
        notes += [content_tree_sitter_skip(label, tree_sitter_parser.TOO_LARGE)] if bodies else []
        assert tree_sitter_parser.too_large_warning(language, bodies) == "; ".join(notes), language


def test_without_the_duplicate_body_check_the_warning_names_function_length_alone(tmp_path, limit):
    """With the body check off the scan hashes no bodies and the check gives no duplicate body note, so neither does
    the warning. Mutant: the duplicate body note always added"""
    root = _project(tmp_path, {**JS_FILES, ".headrace/rules.yaml": "duplication:\n  content:\n    enabled: false\n"})
    assert _entry_warnings(root)["src/big.js"] == (JS_LENGTH_ONLY if _reads("a.js") else None)


def test_a_file_within_the_limit_has_no_warning(tmp_path):
    """The default limit, 256 KB: no warning. Mutant: the warning for every measured file"""
    root = _project(tmp_path, JS_FILES)
    assert set(_entry_warnings(root).values()) == {None}


def _tool_lines(root: Path):
    guard = Headrace(str(root))
    answers = {"scan_project": ScanProjectTool().execute_tool(guard, {}),
               "analyze_architecture": AnalyzeArchitectureTool().execute_tool(guard, {}),
               "suggest_refactoring": SuggestRefactoringTool().execute_tool(guard, {}),
               "dependency_report": DependencyReportTool().execute_tool(guard, {"detail": "summary"})}
    return {name: [line for line in answer["warnings"] if LIMIT in line] for name, answer in answers.items()}


def test_every_tool_that_reports_the_scan_warnings_folds_the_two_files_into_one_line(tmp_path, limit):
    """scan_project, analyze_architecture, suggest_refactoring and dependency_report give one folded line for the two
    files of one kind. Mutant: the scanner ignores TOO_LARGE (every list empty)"""
    root = _project(tmp_path, JS_FILES)
    folded = [f"2 files: {JS}; the files: src/big.js, src/big2.ts"] if _reads("a.js") else []
    assert _tool_lines(root) == {name: folded for name in ("scan_project", "analyze_architecture",
                                                            "suggest_refactoring", "dependency_report")}


def test_a_single_file_keeps_its_line_and_path_narrows_it(tmp_path, limit):
    """A kind of one file keeps its "<path>: <warning>" line; path narrows the per-file warnings to the files under it"""
    root = _project(tmp_path, {**JS_FILES, "lib/big.js": BIG_JS})
    guard = Headrace(str(root))
    expected = [f"lib/big.js: {JS}"] if _reads("a.js") else []
    for tool, args in ((ScanProjectTool(), {"path": "lib"}), (SuggestRefactoringTool(), {"path": "lib"})):
        assert [line for line in tool.execute_tool(guard, args)["warnings"] if LIMIT in line] == expected


def _parsed(root: Path, scan):
    """The JS/TS files a scan parses"""
    parsed = []
    original = ProjectScanner._extract_js

    def counting(self, info, content):
        parsed.append(info.path)
        return original(self, info, content)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(ProjectScanner, "_extract_js", counting)
        result = scan()
    return parsed, result


SCANS = {"incremental": lambda root: scanning.ProjectScanning(root, "javascript", gitignore=None).project_map,
         "parallel": lambda root: scanning.ProjectScanning(root, "javascript", gitignore=None).scan_parallel()}


def _warning(result, path: str):
    files = result["files"] if isinstance(result, dict) else [info.to_entry() for info in result]
    return next(entry.get("warning") for entry in files if entry["path"] == path)


@pytest.mark.parametrize("path", sorted(SCANS))
def test_the_warning_survives_the_cache(tmp_path, limit, path):
    """A second scan reads the entry back from the cache, warning included, and parses nothing. Mutant: the entry
    marked transient (kept out of the disk caches): the second scan parses the file again"""
    root = _project(tmp_path, {"package.json": "{}\n", "src/big.js": BIG_JS})
    SCANS[path](root)
    parsed, result = _parsed(root, lambda: SCANS[path](root))
    assert parsed == [] and _warning(result, "src/big.js") == (JS if _reads("a.js") else None)


@pytest.mark.parametrize("path", sorted(SCANS))
def test_a_cache_an_earlier_program_wrote_is_not_read(tmp_path, limit, path):
    """A cache written by a program whose scanner recorded nothing for the file (main before AZL-23) is refused: the
    file is parsed again and its warning is there; the cache written then is read as usual"""
    root = _project(tmp_path, {"package.json": "{}\n", "src/big.js": BIG_JS})
    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr("headrace.scanner.too_large_warning", lambda language, bodies: None)
        assert _warning(SCANS[path](root), "src/big.js") is None
    parsed, result = _parsed(root, lambda: SCANS[path](root))
    assert parsed == ["src/big.js"] and _warning(result, "src/big.js") == (JS if _reads("a.js") else None)
    parsed, result = _parsed(root, lambda: SCANS[path](root))
    assert parsed == [] and _warning(result, "src/big.js") == (JS if _reads("a.js") else None)
