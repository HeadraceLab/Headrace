"""Check results list the checks that did not run for a file (skipped_checks), and JS/TS files get a function length
check when tree-sitter can parse them.

- CheckResult.skipped_checks: one English sentence per check that did not run; empty when every check ran. It reaches
  the Python API, the MCP tools check_file / check_new_code / pre_flight_check / safe_write, and the text, Markdown,
  and JSON output of the `check` command.
- JS/TS function length: in tests/test_skipped_checks_js.py.
- Languages other than Python and JS/TS: naming no longer falls back to the Python rules, and the checks that do not
  run for them are listed as skipped.
- A rules file without layers lists the layer dependency check as skipped; so does a file that matches none of the
  layers in effect (including the built-in default layers), with its own note.
"""
import json
import sys

import pytest

from headrace import Headrace, cli
from headrace import tree_sitter_parser
from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.core import CheckResult
from headrace.skip_notes import PARSE_ERROR_NOTE
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import SafeWriteTool
from headrace.tree_sitter_parser import TSFileResult

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a)): unused imports for
# JS/TS, whose methods per class is off by default and says so after the size step's notes (class-methods-check)
NOT_MADE = "unused imports: not made for this language"
OFF = "methods per class: off by default for this language (set size.max_class_methods)"

INSTALL_NOTE = ("function length for JavaScript/TypeScript "
                "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
# The duplicate body check's notes, which follow the function length note (CONFIG section 5)
INSTALL_BODY_NOTE = INSTALL_NOTE.replace("function length for ", "duplicate bodies for ", 1)
NO_LAYERS_NOTE = "layer dependencies (no layers configured)"
NO_LAYER_MATCH_NOTE = "layer dependencies (the file matches no layer)"
RULES_WITHOUT_LAYERS = "size:\n  max_function_lines: 5\n"
RULES_WITH_LAYERS = ("layers:\n  - name: app\n    pattern: \"src/**\"\n    forbidden_dependencies: []\n"
                     "size:\n  max_function_lines: 5\n")

# An 8-line function declaration, a 7-line arrow function, and a short function
LONG_JS = ("function longOne() {\n" + "  let a = 1;\n" * 6 + "}\n"
           "const shortOne = () => 1;\n")


def _project(tmp_path, rules=RULES_WITH_LAYERS, files=None, marker="package.json"):
    root = tmp_path / "proj"
    root.mkdir()
    (root / marker).write_text("{}\n" if marker == "package.json" else "", encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for rel, text in (files or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


class _FakeTreeSitter:
    """Stands in for the tree-sitter parser: supports every JS/TS file and reports the given function records"""

    def __init__(self, functions, supported=True, error_lines=()):
        self.functions = functions
        self.supported = supported
        self.error_lines = [list(span) for span in error_lines]
        self.parsed = []

    def is_available(self):
        return self.supported

    def get_supported_languages(self):
        return ["javascript", "typescript", "tsx"] if self.supported else []

    def supports_file(self, file_path):
        return self.supported

    def parse_file(self, file_path, content):
        self.parsed.append(file_path)
        return TSFileResult(path=file_path, language="javascript", functions=[dict(f) for f in self.functions],
                            error_lines=[list(span) for span in self.error_lines])


def _use_parser(monkeypatch, parser):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", parser)


# ---------- The field itself ----------

def test_check_result_has_an_empty_skipped_checks_list_by_default():
    result = CheckResult(file="a.py")
    assert result.skipped_checks == []
    assert CheckResult(file="b.py").skipped_checks is not result.skipped_checks


def test_python_file_with_layers_skips_nothing(tmp_path):
    root = _project(tmp_path, files={"src/a.py": "def run():\n    return 1\n"}, marker="pyproject.toml")
    result = Headrace(str(root)).check_file("src/a.py")
    assert result.skipped_checks == []


def test_built_in_default_rules_have_layers_so_their_files_skip_nothing(tmp_path):
    root = _project(tmp_path, rules=None, marker="pyproject.toml",
                    files={"src/views/a.py": "def run():\n    return 1\n", "a.py": "def run():\n    return 1\n"})
    guard = Headrace(str(root))
    assert guard.check_file("src/views/a.py").skipped_checks == []
    # The built-in layers are in effect, so a file outside them lists the layer check with the other note
    assert guard.check_file("a.py").skipped_checks == [NO_LAYER_MATCH_NOTE]


def test_non_source_files_list_that_nothing_was_checked(tmp_path):
    """Decision D8 of 2026-11-12: one note in place of an empty list"""
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"README.md": "# x\n"}, marker="pyproject.toml")
    assert Headrace(str(root)).check_file("README.md").skipped_checks == [
        "all checks (Headrace has no checks for .md files)"]


# ---------- Layers ----------

def test_rules_file_without_layers_lists_the_layer_check_as_skipped(tmp_path):
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"a.py": "def run():\n    return 1\n"},
                    marker="pyproject.toml")
    guard = Headrace(str(root))
    assert guard.check_file("a.py").skipped_checks == [NO_LAYERS_NOTE]
    assert guard.check_new_code("b.py", "x = 1\n").skipped_checks == [NO_LAYERS_NOTE]


def test_empty_layers_list_lists_the_layer_check_as_skipped(tmp_path):
    root = _project(tmp_path, rules="layers: []\n", files={"a.py": "x = 1\n"}, marker="pyproject.toml")
    assert Headrace(str(root)).check_file("a.py").skipped_checks == [NO_LAYERS_NOTE]


def test_python_parse_error_still_lists_the_skipped_layer_check(tmp_path):
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, marker="pyproject.toml")
    result = Headrace(str(root)).check_new_code("a.py", "def f(:\n")
    assert [v.type for v in result.violations][:1] == ["parse_error"]
    assert result.skipped_checks == [NO_LAYERS_NOTE, PARSE_ERROR_NOTE]


# ---------- Other languages ----------

# Since the C++ milestone every language value is checked: a language no check covers is the .zig stand-in of
# tests/conftest.py (fake_language)

def test_languages_without_naming_rules_do_not_fall_back_to_python(fake_language):
    assert NamingChecker.default_naming(fake_language) == {}
    assert NamingChecker({}, fake_language).config.get("functions") is None
    assert NamingChecker.default_naming("python")["functions"] == "snake_case"
    assert NamingChecker.default_naming("typescript")["functions"] == "camelCase"


def test_languages_without_test_patterns_do_not_fall_back_to_python(tmp_path, fake_language):
    assert TestCoverageChecker(tmp_path, fake_language, gitignore=None).test_patterns == []
    assert TestCoverageChecker(tmp_path, "python", gitignore=None).test_patterns == ["test_{stem}.py", "{stem}_test.py"]


def test_naming_ignore_still_accepted_for_other_languages(fake_language):
    checker = NamingChecker({"ignore": ["legacy_*"]}, fake_language)
    assert checker.ignore == ["legacy_*"]
    assert checker.check("fn legacy_thing() void {}\n", "src/lib.zig") == []


@pytest.mark.parametrize("rel, code", [
    ("src/app.zig", "const App = struct { fn run() void {} };\n"),
])
def test_other_languages_list_the_checks_that_do_not_run(tmp_path, fake_language, rel, code):
    language = fake_language
    root = _project(tmp_path, files={rel: code}, marker="README")
    result = Headrace(str(root), language=language).check_file(rel)
    assert result.skipped_checks == [
        f"naming (not checked for {language})",
        f"layer dependencies (not checked for {language})",
        f"function length (not checked for {language})",
        f"duplicate detection (not checked for {language})",
        f"test file check (not checked for {language})",
    ]


def test_test_coverage_patterns_apply_to_python_and_js_ts_source_files_only(tmp_path, fake_language):
    """Configured patterns name the tests of Python and JS/TS source files; a source file of a language without test
    names (the .zig stand-in) gets no test file check and still lists it as skipped"""
    rules = RULES_WITH_LAYERS + "test_presence:\n  patterns:\n    - \"tests/check_{stem}_*.py\"\n"
    root = _project(tmp_path, rules=rules, files={"lib.zig": "fn a() void {}\n", "web/app.js": "var a;\n"},
                    marker="README")
    guard = Headrace(str(root), language=fake_language)
    zig_result = guard.check_file("lib.zig")
    assert [v for v in zig_result.violations if v.type == "test_presence"] == []
    assert "test file check (not checked for zig)" in zig_result.skipped_checks
    js_result = guard.check_file("web/app.js")
    assert [v.suggestion for v in js_result.violations if v.type == "test_presence"] == [
        "consider adding a test file (for example tests/check_app_*.py), or adjust test_presence.patterns"]


def test_other_language_without_layers_lists_the_missing_layers_once(tmp_path):
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"main.go": "package main\n"}, marker="README")
    notes = Headrace(str(root), language="go").check_file("main.go").skipped_checks
    assert NO_LAYERS_NOTE in notes
    assert not any(n.startswith("layer dependencies (not checked") for n in notes)


def test_disabled_test_check_is_not_listed_as_skipped(tmp_path):
    rules = RULES_WITH_LAYERS + "test_presence:\n  enabled: false\n"
    root = _project(tmp_path, rules=rules, files={"main.go": "package main\n"}, marker="README")
    notes = Headrace(str(root), language="go").check_file("main.go").skipped_checks
    assert not any(n.startswith("test file check") for n in notes)


# ---------- MCP tools ----------

def test_mcp_check_tools_return_skipped_checks(tmp_path, monkeypatch):
    _use_parser(monkeypatch, _FakeTreeSitter([], supported=False))
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"a.js": LONG_JS})
    guard = Headrace(str(root))
    expected = [NO_LAYERS_NOTE, INSTALL_NOTE, OFF, INSTALL_BODY_NOTE]
    assert CheckFileTool().execute_tool(guard, {"file_path": "a.js"})["skipped_checks"] == expected + [NOT_MADE]
    assert CheckNewCodeTool().execute_tool(guard, {"file_path": "b.js", "code": LONG_JS})["skipped_checks"] == expected + [
        NOT_MADE]
    assert PreFlightCheckTool().execute_tool(guard, {"file_path": "b.js", "code": LONG_JS})["skipped_checks"] == expected + [
        NOT_MADE]


def test_mcp_check_tools_return_an_empty_list_when_nothing_is_skipped(tmp_path):
    root = _project(tmp_path, files={"src/a.py": "x = 1\n"}, marker="pyproject.toml")
    guard = Headrace(str(root))
    assert CheckFileTool().execute_tool(guard, {"file_path": "src/a.py"})["skipped_checks"] == []
    assert PreFlightCheckTool().execute_tool(guard, {"file_path": "src/b.py", "code": "x = 1\n"})["skipped_checks"] == []


def test_safe_write_returns_skipped_checks(tmp_path, monkeypatch):
    _use_parser(monkeypatch, _FakeTreeSitter([], supported=False))
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS)
    guard = Headrace(str(root))
    written = SafeWriteTool().execute_tool(guard, {"file_path": "a.js", "content": "const shortOne = () => 1;\n"})
    assert written["action"] == "written"
    assert written["skipped_checks"] == [NO_LAYERS_NOTE, INSTALL_NOTE, OFF, INSTALL_BODY_NOTE] + [NOT_MADE]
    blocked = SafeWriteTool().execute_tool(guard, {"file_path": "b.py", "content": "def f(:\n"})
    assert blocked["action"] == "blocked"
    assert blocked["skipped_checks"] == [NO_LAYERS_NOTE, PARSE_ERROR_NOTE]
    rejected = SafeWriteTool().execute_tool(guard, {"file_path": "../outside.py", "content": "x = 1\n"})
    assert rejected["action"] == "rejected"
    assert rejected["skipped_checks"] == []


# ---------- Command line ----------

def _run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_cli_text_prints_skipped_checks_after_the_violations(tmp_path, monkeypatch, capsys):
    _use_parser(monkeypatch, _FakeTreeSitter([], supported=False))
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"a.js": "function bad_name() { return 1; }\n"})
    _, out = _run(["check", "a.js"], monkeypatch, capsys, root)
    lines = out.splitlines()
    assert f"Skipped: {NO_LAYERS_NOTE}" in lines
    assert f"Skipped: {INSTALL_NOTE}" in lines
    assert lines.index(f"Skipped: {NO_LAYERS_NOTE}") > max(i for i, line in enumerate(lines) if "[naming]" in line)


def test_cli_text_prints_no_skipped_line_when_nothing_is_skipped(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, files={"src/a.py": "x = 1\n"}, marker="pyproject.toml")
    _, out = _run(["check", "src/a.py"], monkeypatch, capsys, root)
    assert "Skipped" not in out


def test_cli_json_and_markdown_include_skipped_checks(tmp_path, monkeypatch, capsys):
    _use_parser(monkeypatch, _FakeTreeSitter([], supported=False))
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"a.js": "const LIMIT = 3;\n"})
    _, out = _run(["check", "a.js", "--format", "json"], monkeypatch, capsys, root)
    assert json.loads(out)["skipped_checks"] == [NO_LAYERS_NOTE] + [OFF, NOT_MADE]
    _, out = _run(["check", "a.js", "--format", "markdown"], monkeypatch, capsys, root)
    assert "## Skipped checks" in out
    assert f"- {NO_LAYERS_NOTE}" in out.splitlines()


def test_cli_severity_filter_keeps_skipped_checks(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"a.py": "x = 1\n"}, marker="pyproject.toml")
    _, out = _run(["check", "a.py", "--format", "json", "--severity", "error"], monkeypatch, capsys, root)
    assert json.loads(out)["skipped_checks"] == [NO_LAYERS_NOTE]


def test_cli_directory_mode_merges_skipped_checks_and_keeps_them_per_file(tmp_path, monkeypatch, capsys):
    _use_parser(monkeypatch, _FakeTreeSitter([], supported=False))
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS, files={"a.js": LONG_JS, "b.py": "x = 1\n"})
    _, out = _run(["check", ".", "--format", "json"], monkeypatch, capsys, root)
    data = json.loads(out)
    # the note of the checks not made for JavaScript, one per language with its files (ruling Q10 (a))
    assert data["skipped_checks"] == [NO_LAYERS_NOTE, INSTALL_NOTE,
                                      "methods per class: off by default for JavaScript (set size.max_class_methods) "
                                      "(1 file)", INSTALL_BODY_NOTE, "unused imports: not made for JavaScript (1 file)"]
    per_file = {entry["file"]: entry["skipped_checks"] for entry in data["files"]}
    assert per_file == {"a.js": [NO_LAYERS_NOTE, INSTALL_NOTE, OFF, INSTALL_BODY_NOTE, NOT_MADE], "b.py": [NO_LAYERS_NOTE]}


@pytest.mark.parametrize("supported", [True, False])
@pytest.mark.parametrize("rel, code", [
    ("a.js", LONG_JS),
    ("a.js", "export const LIMIT = 3;\n"),
    ("a.ts", LONG_JS + "// padding\n" * 120),
    ("a.py", "def f(:\n"),
    ("a.py", "x = 1\n"),
    ("main.go", "package main\n"),
    ("README.md", "# x\n"),
    ("../outside.js", LONG_JS),
])
def test_guard_skipped_checks_matches_what_the_check_lists(tmp_path, monkeypatch, supported, rel, code):
    """Headrace.skipped_checks lists what check_new_code lists: it makes that check"""
    _use_parser(monkeypatch, _FakeTreeSitter([{"name": "longOne", "line": 1, "length": 8}], supported=supported))
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "1")
    root = _project(tmp_path, rules=RULES_WITHOUT_LAYERS)
    guard = Headrace(str(root), language="go" if rel.endswith(".go") else None)
    assert guard.skipped_checks(rel, code) == guard.check_new_code(rel, code).skipped_checks
