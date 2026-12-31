"""Semantics of mixed-language projects after the scan started to cover every language.

- Duplicate detection compares files within one language family only: a file of another family (for example a .go
  file for a Python or JS/TS file, or a .kt file for a Python file) never counts as a source of duplicates, and in a
  Go project unexported functions take no part.
- Long-function suggestions judge each file's function lengths on their own, as check_file does: every long function
  of a name is listed, in Python, JS/TS, Go, Java, Kotlin, Rust and PHP files (the languages the function length check
  covers);
  results that record no language take each file's family from its extension; analyze_architecture counts the
  (file, function) pairs of each family, as graph.json has function nodes, and the report's function count and the
  trend's functions metric are the same number.
- A file that belongs to none of the layers in effect (including the built-in default layers) lists
  "layer dependencies (the file matches no layer)" in skipped_checks; a rules file without layers keeps the
  "no layers configured" note, and the two never appear together.
- Scan results carry "warnings" (empty when the scan found files of the project language), and the MCP tools
  scan_project, dependency_report and analyze_architecture return them as they are.
"""
from pathlib import Path

import pytest

from _size_limits import FUNCTION, limit
from headrace import Headrace
from headrace import tree_sitter_parser
from headrace.checkers.duplication import DuplicationChecker
from headrace import scanner
from headrace.scanner import FileInfo, ProjectScanner, build_project_map, function_lengths_by_file
from headrace.tools.scan_tools import AnalyzeArchitectureTool, ScanProjectTool
from headrace.tools.visualization_tools import DependencyReportTool
from headrace.tree_sitter_parser import TSFileResult

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
# unused imports alone for JS/TS and C++, whose methods per class runs off by default and says so (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

NO_LAYERS_NOTE = "layer dependencies (no layers configured)"
NO_LAYER_MATCH_NOTE = "layer dependencies (the file matches no layer)"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _duplicates(guard, rel):
    return [v.message for v in guard.check_file(rel).violations if v.type == "duplication"]


# ---------- 1. Duplicate detection stays within a language family ----------

GO_PROJECT = {
    "go.mod": "module x\n",
    "cmd/main.go": "package main\n\nfunc Register() int { return 1 }\nfunc helper() int { return 2 }\n",
    "cmd/other.go": "package main\n\nfunc helper() int { return 3 }\n",
    "scripts/tool.py": "def helper():\n    return 1\n\n\ndef Register():\n    return 2\n",
    "scripts/a.js": "function helper() { return 1; }\nmodule.exports = {helper};\n",
}


def test_go_project_functions_are_not_duplicates_of_python_or_js_functions(tmp_path):
    guard = Headrace(str(_write(tmp_path, GO_PROJECT)))
    assert guard.language == "go"
    assert _duplicates(guard, "scripts/tool.py") == []
    assert _duplicates(guard, "scripts/a.js") == []
    assert _duplicates(guard, "cmd/main.go") == []


def test_duplicates_within_the_family_are_still_reported_in_a_go_project(tmp_path):
    files = {**GO_PROJECT, "scripts/b.py": "def helper():\n    return 3\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    messages = _duplicates(guard, "scripts/tool.py")
    assert len(messages) == 1 and "scripts/b.py" in messages[0]
    assert ".go" not in messages[0] and ".js" not in messages[0]


KOTLIN_PROJECT = {
    "build.gradle.kts": "plugins {\n    kotlin(\"jvm\")\n}\n",
    "src/main/kotlin/com/acme/Tools.kt": "package com.acme\n\nfun helper(): Int = 1\n",
    "scripts/tool.py": "def helper():\n    return 1\n",
}


def test_kotlin_project_functions_are_not_duplicates_of_python_functions(tmp_path):
    guard = Headrace(str(_write(tmp_path, KOTLIN_PROJECT)))
    assert guard.language == "kotlin"
    assert _duplicates(guard, "scripts/tool.py") == []
    assert _duplicates(guard, "src/main/kotlin/com/acme/Tools.kt") == []


def test_python_duplicates_are_still_reported_in_a_kotlin_project(tmp_path):
    files = {**KOTLIN_PROJECT, "scripts/b.py": "def helper():\n    return 3\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    messages = _duplicates(guard, "scripts/tool.py")
    assert len(messages) == 1 and "scripts/b.py" in messages[0]
    assert ".kt" not in messages[0]


def test_index_leaves_out_the_files_of_other_languages():
    """A file of another family (here a Go file in the scan results) is not same-family"""
    project_map = {"files": [
        {"path": "cmd/main.go", "language": "go", "top_level_functions": ["helper"]},
        {"path": "scripts/tool.py", "language": "python", "top_level_functions": ["helper"]},
        {"path": "scripts/a.js", "language": "javascript", "top_level_functions": ["helper"]},
        {"path": "scripts/b.py", "language": "python", "top_level_functions": ["helper"]},
    ]}
    python = DuplicationChecker("python")._index(project_map)
    assert python["helper"] == {"scripts/tool.py", "scripts/b.py"}
    js = DuplicationChecker("javascript")._index(project_map)
    assert js["helper"] == {"scripts/a.js"}


def test_old_format_index_also_leaves_out_the_files_of_other_languages():
    project_map = {"functions": {"helper": {"file": "cmd/main.go"}, "other": {"file": "pkg/x.py"}}}
    assert DuplicationChecker("python")._index(project_map) == {"other": {"pkg/x.py"}}
    assert DuplicationChecker("javascript")._index(project_map) == {}


# ---------- 2. Functions shared across languages ----------

PY = limit("python", FUNCTION)  # Python's built-in function limit, asked of the product (design A)

def _info(path, language, function_lines):
    return FileInfo(path=path, language=language, lines=10, functions=list(function_lines),
                    top_level_functions=list(function_lines), function_lines=dict(function_lines))


MIXED_INFOS = [
    _info("a/short.py", "python", {"render": 3, "load": 4}),
    _info("web/long.js", "javascript", {"render": 80}),
    _info("web/other.ts", "typescript", {"render": 90, "paint": 2}),
]


def test_suggest_refactoring_reports_the_long_js_function_behind_a_short_python_namesake(tmp_path):
    guard = Headrace(str(_write(tmp_path, {"pyproject.toml": ""})))
    large = [s for s in guard._checker.suggest_refactoring(build_project_map(MIXED_INFOS)) if s["type"] == "large_function"]
    # web/other.ts has a longer render() of its own: file by file, it is listed as well
    assert [(s["function"], s["file"], s["lines"]) for s in large] == [("render", "web/long.js", 80),
                                                                        ("render", "web/other.ts", 90)]


def _large(guard, infos):
    return [(s["function"], s["file"], s["lines"])
            for s in guard._checker.suggest_refactoring(build_project_map(infos)) if s["type"] == "large_function"]


def test_suggest_refactoring_lists_every_long_function_of_a_name_file_by_file(tmp_path):
    """Each file's function_lines is judged on its own, as check_file judges each file"""
    guard = Headrace(str(_write(tmp_path, {"pyproject.toml": ""})))
    infos = [_info("a/one.py", "python", {"render": PY + 10}), _info("a/two.py", "python", {"render": PY + 5})]
    assert _large(guard, infos) == [("render", "a/one.py", PY + 10), ("render", "a/two.py", PY + 5)]


def test_a_short_function_does_not_hide_a_long_namesake_in_a_later_file(tmp_path):
    guard = Headrace(str(_write(tmp_path, {"package.json": "{}"})))
    infos = [_info("web/a_short.js", "javascript", {"same": 3}), _info("web/z_long.js", "javascript", {"same": 62})]
    assert _large(guard, infos) == [("same", "web/z_long.js", 62)]


def test_long_function_suggestions_cover_java_and_kotlin_files(tmp_path):
    """Function length is checked for Java and Kotlin with the tree-sitter extra, so a Java method and a Kotlin
    function with a line count are suggested, in a project of either language, as a Python function is"""
    guard = Headrace(str(_write(tmp_path, {"pom.xml": "<project/>\n"})))
    assert guard.language == "java"
    infos = [_info("src/main/java/com/acme/Report.java", "java", {"render": 80}),
             _info("src/main/kotlin/com/acme/Jobs.kt", "kotlin", {"runAll": 60}),
             _info("tools/gen.py", "python", {"generate": PY + 10})]
    assert _large(guard, infos) == [("render", "src/main/java/com/acme/Report.java", 80),
                                    ("runAll", "src/main/kotlin/com/acme/Jobs.kt", 60),
                                    ("generate", "tools/gen.py", PY + 10)]


def test_long_function_suggestions_cover_rust_files(tmp_path):
    """Function length is checked for Rust with the tree-sitter extra, so a Rust function with a line count is
    suggested, as a Python function is (needs the function length work of the Rust milestone)"""
    guard = Headrace(str(_write(tmp_path, {"Cargo.toml": "[package]\nname = \"app\"\n"})))
    assert guard.language == "rust"
    infos = [_info("src/report.rs", "rust", {"render": 80}), _info("tools/gen.py", "python", {"generate": PY + 10})]
    assert _large(guard, infos) == [("render", "src/report.rs", 80), ("generate", "tools/gen.py", PY + 10)]


def test_long_function_suggestions_cover_the_languages_of_the_length_check_only(tmp_path, fake_language):
    """Function length is checked for Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift and C++, so a function
    with a line count of a language outside them (the .zig stand-in) is not suggested"""
    guard = Headrace(str(_write(tmp_path, {"pyproject.toml": ""})))
    infos = [_info("src/main.zig", fake_language, {"run": 80}),
             _info("tools/gen.py", "python", {"generate": PY + 10}), _info("web/app.ts", "typescript", {"start": 55})]
    assert _large(guard, infos) == [("generate", "tools/gen.py", PY + 10), ("start", "web/app.ts", 55)]



def _method(name, body_lines):
    return f"    def {name}(self):\n" + "        x = 1\n" * body_lines


def test_namesakes_within_one_file_give_one_suggestion_each(tmp_path):
    """Two classes of one file each define a long run(): the file's functions list names run twice, and the
    suggestions list each definition with its own line count, as the function length check reports each one (section
    4 of CONFIG.md; the designer's reports, wo-23)"""
    code = "class A:\n" + _method("run", PY + 5) + "\n\nclass B:\n" + _method("run", PY + 10)
    guard = Headrace(str(_write(tmp_path, {"pyproject.toml": "", "jobs.py": code})))
    assert [e["functions"] for e in guard.scan_project()["files"] if e["path"] == "jobs.py"] == [["run", "run"]]
    large = [(s["function"], s["file"], s["lines"]) for s in guard.suggest_refactoring() if s["type"] == "large_function"]
    assert large == [("run", "jobs.py", PY + 6), ("run", "jobs.py", PY + 11)]


def test_old_format_results_suggest_long_functions_of_the_languages_of_the_length_check_only(tmp_path, fake_language):
    """Results whose files entries carry no functions fall back to the functions table, with the language taken
    from each file's extension: an 80-line function of a language outside the length check (the .zig stand-in) is
    not suggested"""
    guard = Headrace(str(_write(tmp_path, {"pyproject.toml": ""})))
    project_map = {"files": [{"path": "src/main.zig", "lines": 100}, {"path": "tools/gen.py", "lines": 90},
                             {"path": "web/app.ts", "lines": 80}],
                   "functions": {"run": {"file": "src/main.zig", "lines": 80},
                                 "generate": {"file": "tools/gen.py", "lines": PY + 10},
                                 "start": {"file": "web/app.ts", "lines": 55}},
                   "imports": {}}
    assert function_lengths_by_file(project_map) == [("tools/gen.py", "generate", PY + 10), ("web/app.ts", "start", 55)]
    large = [(s["function"], s["file"], s["lines"])
             for s in guard._checker.suggest_refactoring(project_map) if s["type"] == "large_function"]
    assert large == [("generate", "tools/gen.py", PY + 10), ("start", "web/app.ts", 55)]


@pytest.mark.parametrize("path, family", [
    ("tools/gen.py", "python"), ("web/app.js", "js"), ("web/app.tsx", "js"), ("cmd/main.go", "go"),
    ("src/main/java/A.java", "jvm"), ("src/main/kotlin/B.kt", "jvm"), ("build.gradle.kts", None), ("src/lib.rs", "rust"),
    ("README.md", None),
])
def test_the_family_of_an_entry_without_a_language_comes_from_its_extension(path, family):
    """Results that record no language take each file's family from its extension, for every family whose files the
    scan collects in a project of its language, not only Go's: .java and .kt are jvm, and a Kotlin script (.kts) is no
    source file"""
    assert scanner._extension_family(path) == family


def test_old_format_results_suggest_long_java_and_kotlin_functions(tmp_path):
    """The functions table of results whose files entries carry no functions gives the Java and Kotlin functions
    too, with the language taken from each file's extension"""
    guard = Headrace(str(_write(tmp_path, {"pom.xml": "<project/>\n"})))
    project_map = {"files": [{"path": "src/Report.java", "lines": 100}, {"path": "src/Jobs.kt", "lines": 90}],
                   "functions": {"render": {"file": "src/Report.java", "lines": 80},
                                 "runAll": {"file": "src/Jobs.kt", "lines": 60}},
                   "imports": {}}
    assert function_lengths_by_file(project_map) == [("src/Report.java", "render", 80), ("src/Jobs.kt", "runAll", 60)]
    large = [(s["function"], s["file"], s["lines"])
             for s in guard._checker.suggest_refactoring(project_map) if s["type"] == "large_function"]
    assert large == [("render", "src/Report.java", 80), ("runAll", "src/Jobs.kt", 60)]


def test_a_files_entry_without_a_language_takes_it_from_the_extension(fake_language):
    """An entry of a language outside the length check (the .zig stand-in) that records functions but no language
    is left out; a .cpp entry without a language is C++, one of the languages of the length check"""
    assert scanner._extension_family("src/main.cpp") == "cpp"
    project_map = {"files": [{"path": "src/main.zig", "functions": ["run"], "function_lines": {"run": 80}},
                             {"path": "tools/gen.py", "functions": ["generate"], "function_lines": {"generate": 70}}]}
    assert function_lengths_by_file(project_map) == [("tools/gen.py", "generate", 70)]

def test_analyze_architecture_counts_functions_per_file_within_each_language_family(tmp_path, monkeypatch):
    guard = Headrace(str(_write(tmp_path, {"pyproject.toml": ""})))
    project_map = build_project_map(MIXED_INFOS)
    monkeypatch.setattr(type(guard), "project_map", property(lambda self: project_map))
    monkeypatch.setattr(guard, "scan_project", lambda: project_map)
    result = AnalyzeArchitectureTool().execute_tool(guard, {})
    # python: a/short.py render, load; JS/TS: web/long.js render, web/other.ts render, paint
    assert result["function_count"] == 5


class _FakeTreeSitter:
    """Stands in for tree-sitter: supports every JS/TS file and reports the given function records"""

    def __init__(self, functions):
        self.functions = functions

    def is_available(self):
        return True

    def get_supported_languages(self):
        return ["javascript", "typescript", "tsx"]

    def supports_file(self, file_path):
        return True

    def parse_file(self, file_path, content):
        return TSFileResult(path=file_path, language="javascript", functions=[dict(f) for f in self.functions])


LONG_JS = "function render() {\n" + "  let a = 1;\n" * 58 + "}\n"


def test_the_js_long_function_check_file_reports_is_also_a_refactoring_suggestion(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _FakeTreeSitter([{"name": "render", "line": 1, "length": 60}]))
    root = _write(tmp_path, {"pyproject.toml": "", "a/short.py": "def render():\n    return 1\n", "web/long.js": LONG_JS})
    guard = Headrace(str(root))
    reported = [v.message for v in guard.check_file("web/long.js").violations if v.type == "size"]
    assert reported == ["function 'render' exceeds 50 lines (60 lines)"]
    large = [s for s in guard.suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function"], s["file"], s["lines"]) for s in large] == [("render", "web/long.js", 60)]
    assert AnalyzeArchitectureTool().execute_tool(guard, {})["function_count"] == 2


class _PerFileTreeSitter(_FakeTreeSitter):
    """Reports the function records given for each file name"""

    def __init__(self, by_name):
        self.by_name = by_name

    def parse_file(self, file_path, content):
        functions = [dict(f) for f in self.by_name.get(Path(file_path).name, [])]
        return TSFileResult(path=file_path, language="javascript", functions=functions)


def test_the_long_js_function_in_the_later_file_is_suggested_as_check_file_reports_it(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _PerFileTreeSitter({
        "a_short.js": [{"name": "same", "line": 1, "length": 3}],
        "z_long.js": [{"name": "same", "line": 1, "length": 62}]}))
    root = _write(tmp_path, {"package.json": "{}", "web/a_short.js": "function same() {\n  return 1;\n}\n",
                             "web/z_long.js": "function same() {\n" + "  let a = 1;\n" * 60 + "}\n"})
    guard = Headrace(str(root))
    assert [v.message for v in guard.check_file("web/z_long.js").violations if v.type == "size"] == [
        "function 'same' exceeds 50 lines (62 lines)"]
    large = [s for s in guard.suggest_refactoring() if s["type"] == "large_function"]
    assert [(s["function"], s["file"], s["lines"]) for s in large] == [("same", "web/z_long.js", 62)]


# ---------- 2b. The report counts functions as analyze_architecture does ----------

MIXED_SOURCES = {"pyproject.toml": "", "server/render.py": "def render():\n    return 1\n\n\ndef load():\n    return 2\n",
                 "web/render.js": "function render() { return 1; }\nfunction paint() { return 2; }\n"}


def _report(root, fmt, capsys):
    from unittest.mock import MagicMock
    from headrace.cli_commands import cmd_report
    args = MagicMock()
    args.path, args.format, args.output = str(root), fmt, None
    cmd_report(args)
    return capsys.readouterr().out


def test_report_counts_functions_as_analyze_architecture_does(tmp_path, capsys):
    import json
    import re
    root = _write(tmp_path, MIXED_SOURCES)
    function_count = AnalyzeArchitectureTool().execute_tool(Headrace(str(root)), {})["function_count"]
    assert function_count == 4  # python: render, load; JS/TS: render, paint
    markdown = _report(root, "markdown", capsys)
    assert re.search(r"^- \*\*Functions\*\*: (\d+)$", markdown, re.M).group(1) == str(function_count)
    assert json.loads(_report(root, "json", capsys))["summary"]["total_functions"] == function_count


def test_report_analyze_architecture_and_the_trend_count_functions_as_graph_json_has_nodes(tmp_path, capsys):
    """A function name declared in several files of one family counts once per file, as graph.json has one function
    node for each (file, function) pair"""
    import json
    import re
    from headrace.sync import DataSync
    from headrace.trend import build_snapshot
    root = _write(tmp_path, {"pyproject.toml": "", "a.py": "def run():\n    return 1\n",
                             "b.py": "def run():\n    return 2\n\n\ndef stop():\n    return 3\n",
                             "web/x.js": "function run() { return 1; }\n", "web/y.js": "function run() { return 2; }\n"})
    guard = Headrace(str(root))
    project_map = guard.scan_project()
    nodes = [node for node in DataSync(str(root))._to_graph_json(project_map)["nodes"] if node["kind"] == "function"]
    assert len(nodes) == 5
    assert AnalyzeArchitectureTool().execute_tool(guard, {})["function_count"] == 5
    assert build_snapshot(project_map)["functions"] == 5
    markdown = _report(root, "markdown", capsys)
    assert re.search(r"^- \*\*Functions\*\*: (\d+)$", markdown, re.M).group(1) == "5"
    assert json.loads(_report(root, "json", capsys))["summary"]["total_functions"] == 5


def test_function_count_falls_back_to_the_functions_table_of_old_results():
    old = {"files": [{"path": "a.py"}, {"path": "b.py"}],
           "functions": {"run": {"file": "a.py", "lines": 3}, "stop": {"file": "b.py", "lines": 2}}}
    assert scanner.function_count(old) == 2


# ---------- 3. A file that matches no layer ----------

def test_built_in_default_layers_list_the_files_they_do_not_match(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "a.py": "def run():\n    return 1\n",
                             "src/views/page.py": "def show():\n    return 1\n"})
    guard = Headrace(str(root))
    assert guard.check_file("a.py").skipped_checks == [NO_LAYER_MATCH_NOTE]
    assert guard.check_new_code("lib/b.py", "x = 1\n").skipped_checks == [NO_LAYER_MATCH_NOTE]
    assert guard.skipped_checks("lib/b.py", "x = 1\n") == [NO_LAYER_MATCH_NOTE]
    assert guard.check_file("src/views/page.py").skipped_checks == []


def test_configured_layers_list_the_files_they_do_not_match(tmp_path):
    rules = "layers:\n  - name: app\n    pattern: \"src/**\"\n    forbidden_dependencies: []\n"
    root = _write(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": rules,
                             "src/a.py": "x = 1\n", "tools/b.py": "x = 1\n", "tools/c.js": "export const a = 1;\n"})
    guard = Headrace(str(root))
    assert guard.check_file("src/a.py").skipped_checks == []
    assert guard.check_file("tools/b.py").skipped_checks == [NO_LAYER_MATCH_NOTE]
    assert guard.check_file("tools/c.js").skipped_checks == [NO_LAYER_MATCH_NOTE, OFF, NOT_MADE]


def test_the_two_layer_notes_never_appear_together(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": "layers: []\n", "a.py": "x = 1\n"})
    notes = Headrace(str(root)).check_file("a.py").skipped_checks
    assert notes == [NO_LAYERS_NOTE]
    assert NO_LAYER_MATCH_NOTE not in notes


def test_a_language_without_layer_checks_keeps_its_own_note(tmp_path, fake_language):
    """The .zig stand-in (tests/conftest.py fake_language): every language of the code has layer checks"""
    root = _write(tmp_path, {"src/main.zig": "pub fn main() void {}\n"})
    guard = Headrace(str(root), language=fake_language)
    notes = guard.check_file("src/main.zig").skipped_checks
    assert f"layer dependencies (not checked for {fake_language})" in notes
    assert NO_LAYER_MATCH_NOTE not in notes and NO_LAYERS_NOTE not in notes


# ---------- 4. Scan warnings in the scan results ----------

EXPECTED_WARNING = "no python source files found under the project; the scan covered 2 javascript files"


def _js_extra_line() -> list:
    """The warning line scan_project adds when this environment has no tree-sitter grammar for JavaScript (end-to-end
    campaign 1, P-011); none with the extra"""
    from headrace import tree_sitter_parser
    from headrace.skip_notes import UNMEASURED_FUNCTION_LENGTHS
    if tree_sitter_parser.get_tree_sitter_parser().supports_file("x.js"):
        return []
    return [UNMEASURED_FUNCTION_LENGTHS.format(labels="JavaScript/TypeScript")]


def _js_only(tmp_path):
    return _write(tmp_path, {"pyproject.toml": "", "web/a.js": "function a() {}\n", "web/b.js": "function b() {}\n"})


def test_scan_results_carry_the_empty_scan_warning(tmp_path):
    guard = Headrace(str(_js_only(tmp_path)))
    assert guard.scan_project()["warnings"] == [EXPECTED_WARNING]
    assert guard.project_map["warnings"] == [EXPECTED_WARNING]
    assert ProjectScanner(guard.project_path, "python", gitignore=None).scan()["warnings"] == [EXPECTED_WARNING]
    assert guard._scanner.scan_parallel()["warnings"] == [EXPECTED_WARNING]


def test_scan_results_warnings_are_empty_when_the_project_language_has_files(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n"})
    assert Headrace(str(root)).scan_project()["warnings"] == []


def test_the_three_tools_return_the_warnings_of_the_scan_results(tmp_path):
    guard = Headrace(str(_js_only(tmp_path)))
    assert ScanProjectTool().execute_tool(guard, {})["warnings"] == _js_extra_line() + [EXPECTED_WARNING]
    assert DependencyReportTool().execute_tool(guard, {})["warnings"] == [EXPECTED_WARNING]
    # analyze_architecture gives the warnings of scan_project, the sentence of the missing extra too (AZL-20, U3)
    assert AnalyzeArchitectureTool().execute_tool(guard, {})["warnings"] == _js_extra_line() + [EXPECTED_WARNING]
    assert guard.get_dependency_report()["warnings"] == [EXPECTED_WARNING]


def test_the_three_tools_return_an_empty_list_without_warnings(tmp_path):
    guard = Headrace(str(_write(tmp_path, {"pyproject.toml": "", "a.py": "x = 1\n"})))
    for tool in (ScanProjectTool(), DependencyReportTool(), AnalyzeArchitectureTool()):
        assert tool.execute_tool(guard, {})["warnings"] == []
