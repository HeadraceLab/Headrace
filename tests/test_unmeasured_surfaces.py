"""Every command and tool whose result rests on function lengths or function bodies names what was not measured
(requirement LX-CHK-011; queue rows AZL-16 and AZL-20, ruling U5).

ROWS is the table of the search of AZL-16's ruling Q4 as a list: one row per command or MCP tool that gives a result
resting on function lengths, each run on the same trial project and required to name what was not measured:

- a JS project of one 83-line function: without the tree-sitter extra, every row names the extra; with it, every row
  names the tree-sitter size limit (HEADRACE_TREE_SITTER_MAX_KB) set below the file's size (scan_project and the two
  tools that answer from the scan through the scan's warning for such a file, queue row AZL-23);
- the PHP fixture of three functions tree-sitter cannot read: with the extra and its PHP grammar every row names the
  functions tree-sitter could not read; without it, every row names the extra.

A new command or tool that reports on functions, sizes or duplicate bodies gets a row here: a surface added without
the note is then found by this file.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli, tree_sitter_parser
from headrace.guard import Headrace
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool
from headrace.tools.refactor_tools import SuggestRefactoringTool
from headrace.tools.scan_tools import AnalyzeArchitectureTool, ScanProjectTool

from _hooks_sh_wrapper import git_env  # noqa: F401  (a fixture)
from test_check_unmeasured_functions import ONE, TWO

BIG = "function big() {\n" + "".join(f"  let v{i} = {i};\n" for i in range(81)) + "}\nmodule.exports = { big };\n"
INSTALL = "install the tree-sitter extra"
LIMIT = "file larger than HEADRACE_TREE_SITTER_MAX_KB"
UNREAD = "tree-sitter could not read"
JS_LABEL, PHP_LABEL = "JavaScript/TypeScript", "PHP"
CASES = {"js": ("package.json", {"src/app.js": BIG}, "src/app.js"),
         "php": ("composer.json", {"src/Two.php": TWO, "src/One.php": ONE}, "src/Two.php")}


def _reads(name: str) -> bool:
    parser = tree_sitter_parser.get_tree_sitter_parser()
    return parser.is_available() and parser.supports_file(name)


def _project(tmp_path, case: str) -> Path:
    """The trial project of the case as a Git repository with its files staged (pre-commit reads the index)"""
    marker, files, _ = CASES[case]
    root = tmp_path / case
    for rel, text in {marker: "{}\n", **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def _cli(*argv, file: bool = False):
    """A command line run in the project; with file, the case's file is added as the last argument"""
    def run(root, monkeypatch, capsys, case):
        monkeypatch.chdir(root)
        monkeypatch.setattr(sys, "argv", ["headrace", *argv, *([CASES[case][2]] if file else [])])
        cli.main()
        return capsys.readouterr().out
    return run


def _tool(tool, file_key: str = "", code_key: str = "", new_file: bool = False):
    """An MCP tool's answer as JSON text: file_key names the case's file (a new file beside it with new_file), code_key
    carries the file's content"""
    def run(root, monkeypatch, capsys, case):
        rel = CASES[case][2]
        args = {file_key: rel.replace("src/", "src/new_") if new_file else rel} if file_key else {}
        if code_key:
            args[code_key] = (root / rel).read_text(encoding="utf-8")
        return json.dumps(tool.execute_tool(Headrace(str(root)), args), ensure_ascii=False)
    return run


# (surface, how it is run)
ROWS = [
    ("check <dir> (text)", _cli("check", ".")),
    ("check <dir> --format json", _cli("check", ".", "--format", "json")),
    ("check <dir> --format markdown", _cli("check", ".", "--format", "markdown")),
    ("check <file>", _cli("check", file=True)),
    ("pre-commit --staged", _cli("pre-commit", "--staged")),
    ("report (Markdown)", _cli("report", ".")),
    ("report --format json", _cli("report", ".", "--format", "json")),
    ("report --format html", _cli("report", ".", "--format", "html")),
    ("report <file> --format json", _cli("report", "--format", "json", file=True)),
    ("baseline (create)", _cli("baseline")),
    ("baseline --force", _cli("baseline", "--force")),
    ("MCP check_file", _tool(CheckFileTool(), "file_path")),
    ("MCP pre_flight_check", _tool(PreFlightCheckTool(), "file_path", "code")),
    ("MCP check_new_code", _tool(CheckNewCodeTool(), "file_path", "code")),
    ("MCP enforcement_check", _tool(EnforcementCheckTool(), "file_path", "content")),
    ("MCP safe_write", _tool(SafeWriteTool(), "file_path", "content", new_file=True)),
    ("MCP scan_project", _tool(ScanProjectTool())),
    ("MCP suggest_refactoring", _tool(SuggestRefactoringTool())),
    ("MCP analyze_architecture", _tool(AnalyzeArchitectureTool())),
]


def _expected(case: str, monkeypatch):
    """The words that name what was not measured in this environment (the size limit set for the JS case with the
    extra)"""
    if case == "php":
        return (PHP_LABEL, UNREAD) if _reads("a.php") else (PHP_LABEL, INSTALL)
    if not _reads("a.js"):
        return JS_LABEL, INSTALL
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.01")
    return JS_LABEL, LIMIT


# Every row with each case (before AZL-23, where tree-sitter measured JS, the JS case of the three rows that answer from
# the scan was left out: the scan recorded nothing for a file over the size limit)
CELLS = [pytest.param(case, surface, run, id=f"{surface}-{case}") for surface, run in ROWS for case in sorted(CASES)]


@pytest.mark.parametrize("case,surface,run", CELLS)
def test_every_surface_names_what_was_not_measured(tmp_path, git_env, monkeypatch, capsys, case, surface, run):  # noqa: F811  (the fixture)
    """Each row names the language and the reason its functions were not measured. Before AZL-20, the rows of
    report (four), baseline (two), suggest_refactoring and analyze_architecture failed; mutant: report without the
    notes of the whole (its Markdown and HTML rows fail; the JSON rows still find each file's notes)"""
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    expected = _expected(case, monkeypatch)
    out = run(_project(tmp_path, case), monkeypatch, capsys, case)
    label, reason = expected
    # The label in any case: the folded warning of the scan names the files (src/One.php), not the language
    named = [line for line in out.replace("\\n", "\n").splitlines() if label.lower() in line.lower() and reason in line]
    assert named, f"{surface} does not name what was not measured:\n{out[-3000:]}"
