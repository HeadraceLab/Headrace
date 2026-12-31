"""The per-file warnings of the scan results are folded by kind in the default results of the MCP tools
scan_project, dependency_report and analyze_architecture (the designer's round, rework RS1, review finding L3-1).

A per-file warning is the line "<path>: <warning>" the scan results hold for each file entry that carries a warning.
Its kind is the warning without the file name and without its numbers: "tree-sitter could not read 1 function of
this file ..." of two files is one kind, "... could not read 3 functions ..." and "... 7 functions ..." are one kind
as well, and so are the singular and the plural sentence of the unread-functions warning (rework RS8). A kind of one file keeps its line; a kind of several files is one entry: the count of files, the sentence
once (with N for a number that differs between the files) and the first five files. The project-level warnings stay
as they are. detail "full" of scan_project keeps every line, and path narrows the per-file warnings to the files under
it.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import io
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, mcp_server
from headrace.scanner import ProjectScanner
from headrace.tools.scan_tools import AnalyzeArchitectureTool, ScanProjectTool
from headrace.tools.visualization_tools import DependencyReportTool
from headrace.tree_sitter_parser import FAILURE_WARNINGS, TIMED_OUT, unreadable_warning

ONE = unreadable_warning(1)
TIMEOUT = FAILURE_WARNINGS[TIMED_OUT]
# The warning each file is given by the patched parser: 12 files of one kind, two of the plural kind with different
# numbers, one timeout (a kind of one file)
WARNED = {f"src/feature/component_{number:02d}.py": ONE for number in range(12)}
WARNED.update({"src/other/big.py": unreadable_warning(3), "src/other/huge.py": unreadable_warning(7),
               "lib/slow.py": TIMEOUT})
PLURAL_FOLDED = ("tree-sitter could not read N functions of this file; they are not measured (a name shared with a "
                 "measured function keeps that function's length in function_lines)")


def _write(root: Path, files) -> Path:
    for rel in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def guard(tmp_path, monkeypatch):
    """A Python project whose files carry the warnings of WARNED, as tree-sitter would record them on the entries"""
    original = ProjectScanner._parse_file

    def warned(self, file_path, rel_path):
        info = original(self, file_path, rel_path)
        if rel_path in WARNED:
            info.warning = WARNED[rel_path]
        return info

    monkeypatch.setattr(ProjectScanner, "_parse_file", warned)
    root = _write(tmp_path / "proj", ["pyproject.toml", "main.py", *WARNED])
    (root / "pyproject.toml").write_text("[project]\nname = 'proj'\n", encoding="utf-8")
    return Headrace(str(root))


def _server_call(guard, tool, args):
    """Run a tool through the server's real call path: (decoded result, the result text)"""
    name = tool.get_tool_name()
    saved = sys.stdout
    sys.stdout = buffer = io.StringIO()
    try:
        mcp_server._handle_tool_call(1, {"name": name, "arguments": args}, guard, {name: tool})
    finally:
        sys.stdout = saved
    result = json.loads(buffer.getvalue())["result"]
    assert result["isError"] is False, result
    text = result["content"][0]["text"]
    return json.loads(text), text


def _folded_unread():
    """The one entry of the unread-functions warnings: the singular and the plural sentence are one kind (RS8)"""
    files = sorted(path for path, warning in WARNED.items() if warning != TIMEOUT)
    return (f"{len(files)} files: {PLURAL_FOLDED}; the first five: {', '.join(files[:5])} (scan_project with detail "
            "\"full\" lists the warning of each file)")


def test_the_full_result_keeps_one_line_per_warned_file(guard):
    """The premise: detail "full" lists each file's line. Mutant: the full result folded as well"""
    warnings = ScanProjectTool().execute(guard, {"detail": "full"})["warnings"]
    assert [line for line in warnings if ": tree-sitter" in line] == \
        [f"{path}: {WARNED[path]}" for path in sorted(WARNED)]


def test_the_summary_folds_the_warnings_of_one_kind_into_one_entry(guard):
    """Mutant: the summary copies the warnings of the full result (the 15 lines come back)"""
    warnings = _server_call(guard, ScanProjectTool(), {})[0]["warnings"]
    assert warnings == [f"lib/slow.py: {TIMEOUT}", _folded_unread()]


def test_a_kind_is_the_sentence_without_its_numbers(guard):
    """Two files whose warnings differ only by a number are one entry, the number shown as N; a kind of one file keeps
    its line. Mutant: the kind keyed by the whole sentence (two entries for big.py and huge.py)"""
    assert _server_call(guard, ScanProjectTool(), {"path": "src/other"})[0]["warnings"] == \
        [f"2 files: {PLURAL_FOLDED}; the files: src/other/big.py, src/other/huge.py"]
    assert f"lib/slow.py: {TIMEOUT}" in _server_call(guard, ScanProjectTool(), {})[0]["warnings"]


def test_the_singular_and_the_plural_unread_sentence_are_one_kind(guard):
    """Rework RS8: "could not read 1 function ... it is" and "could not read 7 functions ... they are" are one kind,
    given as the plural sentence with N. Mutant: the kind keyed by the sentence without its numbers only (the
    singular files and the plural files are two entries)"""
    warnings = _server_call(guard, ScanProjectTool(), {})[0]["warnings"]
    unread = [line for line in warnings if "tree-sitter could not read" in line]
    assert unread == [_folded_unread()]
    assert _server_call(guard, ScanProjectTool(), {"path": "src/feature"})[0]["warnings"][0].startswith(
        f"12 files: {ONE}; the first five: ")


def test_the_project_level_warnings_stay_as_they_are(tmp_path, monkeypatch):
    """A warning that names no file (here: no Python file in a project read as Python) is kept in its place, before
    the folded entries. Mutant: lines without a file entry dropped"""
    original = ProjectScanner._parse_file

    def warned(self, file_path, rel_path):
        info = original(self, file_path, rel_path)
        info.warning = ONE
        return info

    monkeypatch.setattr(ProjectScanner, "_parse_file", warned)
    root = tmp_path / "js"
    root.mkdir()
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    for number in range(3):
        (root / f"app{number}.js").write_text("function run() {\n  return 1;\n}\n", encoding="utf-8")
    guard = Headrace(str(root), language="python")
    warnings = _server_call(guard, ScanProjectTool(), {})[0]["warnings"]
    # (without the tree-sitter extra the line of lengths not measured stands before them)
    assert warnings[-2] == "no python source files found under the project; the scan covered 3 javascript files"
    assert warnings[-1] == f"3 files: {ONE}; the files: app0.js, app1.js, app2.js"


def test_dependency_report_and_analyze_architecture_fold_them_the_same_way(guard):
    """Mutant: either tool returns the warnings of the scan results unfolded"""
    summary = _server_call(guard, ScanProjectTool(), {})[0]["warnings"]
    assert _server_call(guard, DependencyReportTool(), {})[0]["warnings"] == summary
    assert _server_call(guard, AnalyzeArchitectureTool(), {})[0]["warnings"] == summary


def test_path_narrows_the_per_file_warnings_to_the_part(guard):
    """Mutant: path left out of the folding (the warnings of the whole project come back)"""
    assert _server_call(guard, ScanProjectTool(), {"path": "src/other"})[0]["warnings"] == \
        [f"2 files: {PLURAL_FOLDED}; the files: src/other/big.py, src/other/huge.py"]
    assert _server_call(guard, ScanProjectTool(), {"path": "lib/slow.py"})[0]["warnings"] == \
        [f"lib/slow.py: {TIMEOUT}"]
    assert _server_call(guard, DependencyReportTool(), {"path": "src/other"})[0]["warnings"] == \
        [f"2 files: {PLURAL_FOLDED}; the files: src/other/big.py, src/other/huge.py"]
    assert _server_call(guard, ScanProjectTool(), {"path": "main.py"})[0]["warnings"] == []


# ---------- the reviewer's reproduction: 300 Flow files that tree-sitter cannot fully read ----------

FLOW = """// @flow
export default component MatchStmtSelfRefConst(x: string) {
  match (x) {
    'a' => {
      const handler = () => {
        handler();
      };
      document.addEventListener('click', handler);
    }
    _ => {}
  }
  return <div />;
}
"""


def _real_grammars():
    pytest.importorskip("tree_sitter")
    from headrace import tree_sitter_parser
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


def test_the_default_results_stay_small_for_300_flow_files(tmp_path, monkeypatch):
    """Lens 3's reproduction (L3-1): 300 files in 20 directories, each with one function the grammar cannot read. Before
    the rework the three default results were about 70 KB each (one 230-byte line per file); now each is a few KB.
    Mutant: the summary copies the warnings of the full result"""
    _real_grammars()
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    root = tmp_path / "p4"
    root.mkdir()
    (root / "package.json").write_text('{"name":"p4"}', encoding="utf-8")
    for number in range(300):
        path = root / "src" / f"feature_with_a_longer_name_{number % 20}" / f"component_number_{number}.js"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(FLOW, encoding="utf-8")
    guard = Headrace(str(root))
    for tool in (ScanProjectTool(), DependencyReportTool(), AnalyzeArchitectureTool()):
        result, text = _server_call(guard, tool, {})
        assert len(text.encode("utf-8")) < 6_000, tool.get_tool_name()
        assert [line for line in result["warnings"] if "tree-sitter could not read" in line] == \
            [line for line in result["warnings"] if line.startswith("300 files: ")]
    # Nothing is lost without a word: detail "full" folds nothing and lists the first 20 lines (the designer's Ruled 13 of
    # 2026-12-22), counts every one and says where the others are, which gives all 300; each file's entry keeps its own
    full = _server_call(guard, ScanProjectTool(), {"detail": "full"})[0]
    every = guard.scan_project()["warnings"]
    assert sum("tree-sitter could not read" in line for line in every) == 300
    assert len(full["warnings"]) == 20 and full["warnings_count"] == len(every) >= 300
    assert full["warnings"] == every[:20]
    assert full["warnings_omitted"].endswith("; Headrace.scan_project() of the Python API gives every warning of the scan")
    assert sum("tree-sitter could not read" in entry.get("warning", "") for entry in full["files"]) == 300


def test_the_descriptions_tell_the_agent_about_the_folding():
    """Mutant: dependency_report's description still says its warnings stay those of the whole project"""
    for tool in (ScanProjectTool(), DependencyReportTool(), AnalyzeArchitectureTool()):
        assert "folded into one entry with the count and the first five files" in \
            tool.get_tool_schema()["description"], tool.get_tool_name()
    report = DependencyReportTool().get_tool_schema()["description"]
    assert "the warnings stay" not in report
    assert "the warnings of files under path only" in report


def test_the_documents_describe_the_folding():
    """Mutant: docs/API.md keeps "return it as it is" for the three tools"""
    root = Path(__file__).resolve().parent.parent
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "`analyze_architecture` return it as it is" not in api
    assert ("fold the lines of several files whose warnings differ at most in their numbers (the singular and the "
            "plural sentence of one warning are one kind) into one entry") in api
    assert readme.count("folded into one entry with the count and the first five files") >= 3
    assert "the statistics, the cycles and the warnings cover the whole project" not in readme
