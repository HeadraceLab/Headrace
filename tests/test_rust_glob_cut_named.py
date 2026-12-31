"""A Rust glob search cut at its budget is named in every output that reads the edges it would have given (the
independent look of 2026-12-12, H2; the designer: "a pattern dropped, a budget reached or a file not used must be
**named in the result**, never dropped in silence").

The cut is decided in one place: the module index records the importer of every look-up whose search the budget cut,
and resolution.edge_cut_files (with rust_globs.edge_search_note, the words) gives the cut of a project's edges once a
load; every reader of the edges asks it. The budget is lowered through its one definition
(rust_globs.GLOB_SEARCH_BUDGET). The project: six globbed modules at the crate root, src/b.rs (layer low) uses
crate::Thing that src/a5.rs (layer high) defines, and src/a5.rs uses crate::b::Other; with a budget of 3 the search of
crate::Thing is cut, so the edge b -> a5, the file cycle and the layer cycle through it are missing.
"""
import json
import sys

import pytest

from headrace import Headrace, rust_globs
from headrace.mcp_notes import EDGE_TOOLS

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)

LIB = '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n'
RULES = ("layers:\n  - name: low\n    pattern: src/b.rs\n    forbidden_dependencies: [high]\n"
         "  - name: high\n    pattern: src/a5.rs\n    forbidden_dependencies: []\n"
         "dependency_cycles:\n  enabled: true\n  layers: true\n  commits: true\n")
USES_THING = "use crate::Thing;\npub struct Other;\n"
# The words every output says the cut with (rust_globs.EDGE_SEARCH_NOTE), and the file's own (GLOB_SEARCH_NOTE)
EDGE = "dependency edges of Rust files and the dependency cycles found on them"
FILE = "layer dependencies and forbidden packages for Rust"
# The words of the one note of several cuts, or of a cut only the state before the change has (resolution.EDGES_CUT_NOTE)
COUNTED = "dependency edges and the dependency cycles found on them: "


def _project(root, b_text=USES_THING):
    lib = "mod b;\n" + "".join(f"mod a{i};\npub use a{i}::*;\n" for i in range(6))
    files = {"Cargo.toml": LIB, "src/lib.rs": lib, ".headrace/rules.yaml": RULES, "src/b.rs": b_text,
             **{f"src/a{i}.rs": f"pub struct T{i};\n" for i in range(5)},
             "src/a5.rs": "use crate::b::Other;\npub struct Thing;\n"}
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def cut(monkeypatch):
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 3, raising=False)


def _edge(notes):
    """The edge notes among notes, each checked to name the importer whose look-up was cut and the limit"""
    found = [note for note in notes if EDGE in note]
    assert all("src/b.rs" in note and "3 steps" in note for note in found), found
    return found


# ---------- the control: without a cut nothing is said and every verdict is there ----------

def test_without_a_cut_nothing_is_said(tmp_path):
    guard = Headrace(str(_project(tmp_path)), language="rust")
    report = guard.get_dependency_report(diagrams=())
    assert report["layer_cycles"] == [["high", "low"]]
    assert not [note for note in report["warnings"] if EDGE in note]
    assert getattr(guard, "edge_notes", None) == []
    assert not [note for note in guard.check_file("src/b.rs").skipped_checks if "glob uses" in note]


# ---------- the Python API ----------

def test_the_edge_notes_of_the_project_name_the_cut(tmp_path, cut):
    guard = Headrace(str(_project(tmp_path)), language="rust")
    assert len(_edge(getattr(guard, "edge_notes", None) or [])) == 1


def test_the_check_of_the_importer_names_its_own_checks(tmp_path, cut):
    """The importer's check: the layer dependencies and the forbidden packages of its use paths (wide enough for
    external_path, the look-up of forbidden_packages)"""
    guard = Headrace(str(_project(tmp_path)), language="rust")
    notes = guard.check_file("src/b.rs").skipped_checks
    assert [note for note in notes if FILE in note] == [rust_globs.GLOB_SEARCH_NOTE.format(budget=3)]


def test_the_file_note_comes_from_the_look_ups_of_the_code_checked(tmp_path, cut):
    """The second look's M1: the scan resolved the cut use of src/b.rs (its trend snapshot) through the index the
    check reads; new code without any use path makes no look-up, so its check gives no file note, while new code with
    the cut use, checked after it, gives it again (a cut search is never memoized)"""
    guard = Headrace(str(_project(tmp_path)), language="rust")
    assert guard.project_map  # the scan, whose trend snapshot resolved the scanned use of src/b.rs
    plain = guard.check_new_code("src/b.rs", "pub struct Other;\n").skipped_checks
    assert [note for note in plain if FILE in note] == []
    again = guard.check_new_code("src/b.rs", USES_THING).skipped_checks
    assert [note for note in again if FILE in note] == [rust_globs.GLOB_SEARCH_NOTE.format(budget=3)]


def test_a_check_whose_cycle_step_runs_names_the_cut_of_the_edges(tmp_path, cut):
    """New code for src/b.rs (the use added): the cycle step compares the edges before and after, and both lack the
    cut edge; another file's check of new code with a use of its own names it too, since its cycles are read from the
    same edges"""
    guard = Headrace(str(_project(tmp_path, "pub struct Other;\n")), language="rust")
    assert len(_edge(guard.check_new_code("src/b.rs", USES_THING).skipped_checks)) == 1
    written = Headrace(str(_project(tmp_path / "written")), language="rust")  # the use of src/b.rs scanned
    other = written.check_new_code("src/a3.rs", "use crate::b::Other;\npub struct T3;\n").skipped_checks
    assert len(_edge(other)) == 1 and not [note for note in other if FILE in note]


def test_new_code_that_removes_the_cut_use_names_the_cut_edges_before_it(tmp_path, cut):
    """The cycle step compares the edges before the write, read cut, with those after it: the note is given though
    the code itself holds no cut use (the second look's d10), and says that the cut stands only in the state before the
    change (ledger row N-258: never as if the code still held it)"""
    guard = Headrace(str(_project(tmp_path)), language="rust")
    notes = guard.check_new_code("src/b.rs", "pub struct Other;\n").skipped_checks
    assert _edge(notes) == [] and [note for note in notes if note.startswith(COUNTED)] == [
        COUNTED + "1 file (src/b.rs) is cut (limits reached: rust glob search 1), only in the state before the change, so "
        "an edge, and a cycle through it, may be missing"]


def test_the_note_line_of_a_diagram_follows_its_title_comment():
    """API.md: `%% Not checked: ...` after the title comment, or after the graph line without one (look 2, d07)"""
    from headrace.visualization import with_diagram_notes
    titled = with_diagram_notes("graph TD\n    %% Title\n    a --> b", ["cut"]).split("\n")
    assert titled[:3] == ["graph TD", "    %% Title", "    %% Not checked: cut"]
    plain = with_diagram_notes("graph TD\n    a --> b", ["cut"]).split("\n")
    assert plain[:2] == ["graph TD", "    %% Not checked: cut"]


def test_the_preview_names_what_the_check_would(tmp_path, cut):
    """A body edit keeps the graph record, so the cycle step does not run and no note of the edges is given (the
    lead's ruling on the second look's M2: the list gives what the check gives); the file's own note is given"""
    guard = Headrace(str(_project(tmp_path)), language="rust")
    notes = guard.skipped_checks("src/b.rs", USES_THING + "// changed\n")
    assert [note for note in notes if FILE in note] == [rust_globs.GLOB_SEARCH_NOTE.format(budget=3)]
    assert _edge(notes) == []
    added = guard.skipped_checks("src/b.rs", "use crate::Thing;\nuse crate::a0::T0;\npub struct Other;\n")
    assert len(_edge(added)) == 1  # a use added changes the record: the step runs and reads the cut edges


def test_the_dependency_report_names_the_cut_among_its_warnings(tmp_path, cut):
    guard = Headrace(str(_project(tmp_path)), language="rust")
    report = guard.get_dependency_report()
    assert report["layer_cycles"] == []  # the verdict the cut changed
    assert len(_edge(report["warnings"])) == 1
    for diagram in ("visualization", "cycle_visualization"):
        assert len(_edge(line for line in report[diagram].splitlines() if line.strip().startswith("%%"))) == 1


def test_each_cycle_suggestion_names_the_cut(tmp_path, cut):
    guard = Headrace(str(_project(tmp_path)), language="rust")
    cycles = [item for item in guard.suggest_refactoring() if item.get("type") == "circular_dependency"]
    assert cycles and all(len(_edge(item.get("skipped_checks") or [])) == 1 for item in cycles)


@pytest.mark.parametrize("drawn", ["cycles", "dependencies", "dep_graph"])
def test_each_diagram_of_the_edges_names_the_cut(tmp_path, cut, drawn):
    guard = Headrace(str(_project(tmp_path)), language="rust")
    comments = [line for line in guard.visualize(drawn).splitlines() if line.strip().startswith("%%")]
    assert len(_edge(comments)) == 1


def test_the_dependency_diagram_names_the_cut(tmp_path, cut):
    guard = Headrace(str(_project(tmp_path)), language="rust")
    comments = [line for line in guard.dependency_diagram("t")[0].splitlines() if line.strip().startswith("%%")]
    assert len(_edge(comments)) == 1


def test_a_trend_snapshot_taken_under_a_cut_says_so_and_the_trend_names_the_pair(tmp_path, monkeypatch):
    from headrace.trend import format_trend, read_history, trend_report
    root = _project(tmp_path)
    Headrace(str(root), language="rust")._record_trend(Headrace(str(root), language="rust").project_map)
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 3, raising=False)
    guard = Headrace(str(root), language="rust")
    guard._record_trend(guard.project_map)
    history = read_history(root)
    assert "not_checked" not in history[0] and len(_edge(history[-1].get("not_checked") or [])) == 1
    report = trend_report(root)
    said = [note for note in report.get("notes") or [] if "cycles" in note and history[-1]["timestamp"] in note]
    assert len(said) == 1
    assert said[0] in format_trend(report)
    assert "1 snapshot" in said[0] and "2 snapshots" not in said[0]  # the cut one of the two shown (look 2, d08)


# ---------- the command line and the MCP tools ----------

def _cli(monkeypatch, capsys, root, *argv):
    from headrace import cli
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_check_base_names_the_cut_where_its_cycle_step_ran(tmp_path, cut, monkeypatch, capsys, git_env):  # noqa: F811
    """check --base HEAD after the use is added: without the cut it finds the layer cycle the change closes; with
    it, the result of the file says that the edges its comparison read are cut"""
    root = _project(tmp_path, "pub struct Other;\n")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    (root / "src" / "b.rs").write_text(USES_THING, encoding="utf-8")
    _, out, _ = _cli(monkeypatch, capsys, root, "check", "src/b.rs", "--base", "HEAD", "--format", "json")
    data = json.loads(out)
    assert len(_edge(data.get("skipped_checks") or [])) == 1


def test_check_base_names_a_cut_of_the_revision_side_alone(tmp_path, cut, monkeypatch, capsys, git_env):  # noqa: F811
    """The cut use in the revision only (removed in the working tree): the comparison read the revision's edges
    cut, so the result says so (the second look's d11), and that the cut stands only in the state before the change
    (ledger row N-258: never as if the working tree still held it)"""
    root = _project(tmp_path)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    (root / "src" / "b.rs").write_text("pub struct Other;\n", encoding="utf-8")
    _, out, _ = _cli(monkeypatch, capsys, root, "check", "src/b.rs", "--base", "HEAD", "--format", "json")
    notes = json.loads(out)["skipped_checks"]
    assert _edge(notes) == [] and [note for note in notes if note.startswith(COUNTED)] == [
        COUNTED + "1 file (src/b.rs) is cut (limits reached: rust glob search 1), only in the state before the change, so "
        "an edge, and a cycle through it, may be missing"]


def test_check_base_names_the_cut_only_on_results_whose_cycle_step_ran(tmp_path, cut, monkeypatch, capsys,
                                                                       git_env):  # noqa: F811
    """A Python file of the same change whose family's commit-time cycle step is off gets no note of the cut
    (the second look's d14)"""
    root = _project(tmp_path, "pub struct Other;\n")
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8")
                     + "languages:\n  python:\n    dependency_cycles:\n      enabled: false\n", encoding="utf-8")
    (root / "tools").mkdir()
    (root / "tools" / "x.py").write_text("X = 1\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    (root / "src" / "b.rs").write_text(USES_THING, encoding="utf-8")
    (root / "tools" / "x.py").write_text("X = 2\n", encoding="utf-8")
    _, out, _ = _cli(monkeypatch, capsys, root, "check", "tools/x.py", "--base", "HEAD", "--format", "json")
    assert _edge(json.loads(out).get("skipped_checks") or []) == []
    _, out, _ = _cli(monkeypatch, capsys, root, "check", "src/b.rs", "--base", "HEAD", "--format", "json")
    assert len(_edge(json.loads(out).get("skipped_checks") or [])) == 1


@pytest.mark.parametrize("argv", [("visualize", ".", "--type", "cycles"), ("report", ".")])
def test_the_command_line_says_the_cut_on_stderr(tmp_path, cut, monkeypatch, capsys, argv):
    _, _, err = _cli(monkeypatch, capsys, _project(tmp_path), *argv)
    assert len(_edge([line[len("warning: "):] for line in err.splitlines() if line.startswith("warning: ")])) == 1


@pytest.mark.parametrize("tool", ["suggest_refactoring", "analyze_architecture", "dependency_report",
                                  "visualize_cycles", "visualize_dependencies", "scan_trend", "sync_export"])
def test_every_mcp_tool_over_the_edges_carries_the_cut_in_its_notes(tmp_path, cut, tool):
    from headrace.mcp_notes import with_notes
    from headrace.tools import refactor_tools, scan_tools, sync_tools, trend_tools, visualization_tools
    classes = {"suggest_refactoring": refactor_tools.SuggestRefactoringTool,
               "analyze_architecture": scan_tools.AnalyzeArchitectureTool,
               "dependency_report": visualization_tools.DependencyReportTool,
               "visualize_cycles": visualization_tools.CycleVisualizationTool,
               "visualize_dependencies": visualization_tools.DependencyVisualizationTool,
               "scan_trend": trend_tools.ScanTrendTool, "sync_export": sync_tools.SyncExportTool}
    guard = Headrace(str(_project(tmp_path)), language="rust")
    if tool == "scan_trend":  # the trend shows the snapshots recorded: one taken under the cut
        guard._record_trend(guard.project_map)
    answer = with_notes(tool, guard, classes[tool]().execute_tool(guard, {}))
    assert len(_edge(answer.get("notes") or [])) == 1


@pytest.mark.parametrize("tool", sorted(EDGE_TOOLS))
def test_an_mcp_error_answer_is_left_as_it_is_though_the_edges_are_cut(tmp_path, cut, tool):
    """The notes of the session qualify an answer's content; an error answer has none, so with_notes (the one road by
    which the server adds them) leaves it as it is, as with_unloaded_note, with_rules_note and said_once do (mutant d09)"""
    from headrace.mcp_notes import with_notes
    guard = Headrace(str(_project(tmp_path)), language="rust")
    assert len(_edge(with_notes(tool, guard, {"answer": 1}).get("notes") or [])) == 1  # the edges are cut
    assert with_notes(tool, guard, {"error": "the tool failed"}) == {"error": "the tool failed"}


# ---------- the cost: once a load, nothing for a project without Rust ----------

def _counted(monkeypatch, name):
    from headrace.rust_module_index import RustModuleIndex
    calls, original = [], getattr(RustModuleIndex, name)

    def counting(self, *args, **kwargs):
        calls.append(args[:2])
        return original(self, *args, **kwargs)
    monkeypatch.setattr(RustModuleIndex, name, counting)
    return calls


def test_a_project_without_rust_builds_nothing_for_the_notes(tmp_path, monkeypatch):
    from headrace import resolution
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "a.py").write_text("from pkg import b\n", encoding="utf-8")
    (tmp_path / "pkg" / "b.py").write_text("from pkg import a\n", encoding="utf-8")
    guard = Headrace(str(tmp_path), language="python")
    project_map = guard.project_map
    monkeypatch.setattr(resolution, "_edge_cuts", [])  # the answer the scan's trend snapshot asked for, forgotten
    built = _counted(monkeypatch, "__init__")
    assert resolution.edge_cut_files(project_map, guard.project_path) == frozenset()
    assert built == []


def test_a_rust_project_resolves_each_use_path_once_a_load(tmp_path, cut, monkeypatch):
    from headrace import resolution
    guard = Headrace(str(_project(tmp_path)), language="rust")
    project_map = guard.project_map
    monkeypatch.setattr(resolution, "_edge_cuts", [])  # the answer the scan's trend snapshot asked for, forgotten
    uses = sum(len(held or ()) for path, held in project_map["imports"].items() if path.endswith(".rs"))
    looked_up = _counted(monkeypatch, "_look_up")
    first = resolution.edge_cut_files(project_map, guard.project_path)
    assert first == frozenset({"src/b.rs"}) and len(looked_up) == uses
    assert resolution.edge_cut_files(project_map, guard.project_path) == first and len(looked_up) == uses
    del looked_up[:]
    assert len(_edge(guard.edge_notes)) == 1 and len(_edge(guard.edge_notes)) == 1
    assert looked_up == []  # the load's answer, already given when its scan recorded the trend, read again


def test_rules_inferred_from_the_import_graph_name_the_cut(tmp_path, cut):
    guard = Headrace(str(_project(tmp_path)), language="rust")
    assert len(_edge(guard.generate_rules(layers_from="graph")["notes"])) == 1


def test_the_path_proposals_name_the_cut_of_the_edges_their_measurement_read(tmp_path, cut):
    """Without a rules file the path proposals are measured by a guard of their own (config_proposals.propose): the
    note of a cut comes from that measurement's scan, once; without proposals and without the graph nothing read the
    edges and nothing is said. Mutants: the measurement's note dropped; the note read outside the measurement"""
    root = _project(tmp_path)
    (root / ".headrace" / "rules.yaml").unlink()
    guard = Headrace(str(root), language="rust")
    assert len(_edge(guard.generate_rules(layers_from="names")["notes"])) == 1
    assert _edge(Headrace(str(root), language="rust").generate_rules(layers_from="names", proposals=False)["notes"]) == []


# ---------- the guard: a new reader of the edges cannot forget the note ----------

# The functions that read the dependency edges (or the cycles and diagrams made of them); a function of the package
# that calls one must say a cut of the edges itself (call one of NOTE_CALLS), be an MCP tool of mcp_notes.EDGE_TOOLS,
# or stand in READ_FOR_ANOTHER with the reason its output is said elsewhere
EDGE_READERS = {"resolve_targets", "layer_edges", "detect_file_cycles", "detect_file_cycles_with_sizes", "detect_cycles",
                "_cycle_edges", "file_import_edges", "_file_import_edges", "commit_cycles", "build_dep_graph",
                "_cycle_graph", "_import_links", "dependency_cycles", "ancestor_edges", "edges_of_test_code",
                "_classify_rust", "external_path", "dependency_diagram", "visualize_cycles", "visualize_dependencies",
                "get_dependency_report", "suggest_refactoring", "visualize_project_deps", "_new_layer_cycles",
                "_commit_layer_cycles", "_new_file_cycles", "base_findings", "commit_findings", "project_marks",
                "propose_layers", "unit_edges"}
NOTE_CALLS = {"edge_cut", "edge_cut_notes", "edge_cut_files", "edge_notes", "note_cut_edges", "warn_cut_edges",
              "edge_note"}
_THE_CHECK = "the dependency check of one file: DependencyChecker.check gives the note of its own cut look-ups"
_CYCLE_STEP = "a part of the cycle step: core_cycles._check_cycles (a write) or cli_cycles._findings (a commit) notes it"
_PRIMITIVE = "builds the edges or the cycles; each output over them says the cut"
READ_FOR_ANOTHER = {
    "checkers/dependency.py:DependencyChecker.detect_cycles": _PRIMITIVE,
    "checkers/dependency.py:DependencyChecker.layer_edges": _PRIMITIVE,
    "checkers/dependency_classify.py:_DependencyClassify._classify": _THE_CHECK,
    "checkers/dependency_classify.py:_DependencyClassify._classify_php": "a PHP use: no search through Rust globs",
    "checkers/dependency_languages.py:_DependencyLanguages._check_rust": _THE_CHECK,
    "checkers/dependency_packages.py:_DependencyPackages._import_names_rust": _THE_CHECK + " (forbidden packages)",
    "cli_commands.py:_report_results": "cmd_report says it on stderr; the report's dependency warnings carry it",
    "config_proposal_marks.py:project_marks": "generate_rules (path proposals) says it in its notes",
    "config_proposals.py:propose": "generate_rules (path proposals) says it in its notes",
    "core_cycles.py:_CoreCycles._cycle_graph": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles._before_graph": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles._new_file_cycles": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles._new_layer_cycles": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles.commit_cycles": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles._commit_layer_cycles": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles.old_files": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles.old_layers": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles._layers_in_doubt": _CYCLE_STEP,
    "core_cycles.py:_CoreCycles._import_line": _CYCLE_STEP,
    "core_report.py:_CoreReport.file_import_edges": _PRIMITIVE,
    "core_report.py:_CoreReport._file_import_edges": _PRIMITIVE,
    "core_report.py:_CoreReport.detect_file_cycles": _PRIMITIVE,
    "core_report.py:_CoreReport.detect_file_cycles_with_sizes": _PRIMITIVE,
    "core_report.py:_CoreReport._cycle_edges": _PRIMITIVE,
    "dep_graph.py:_set_cycle_exceptions": "a part of build_dep_graph, which notes it on the graph",
    "graph_json.py:GraphJsonVisualizer.generate_circular_mermaid": ("the cycles of a graph.json read, not of the scan: "
                                                                    "its callers relay the cut the file's graph object "
                                                                    "says (tools _noted, cli visualize)"),
    "guard_analysis.py:_HeadraceAnalysis.suggest_refactoring": "each cycle item carries it (core_report)",
    "guard_analysis.py:_HeadraceAnalysis.visualize": "each diagram carries it (core_report, dep_graph); edge_notes",
    "guard_analysis.py:_HeadraceAnalysis.get_dependency_report": "the report's warnings carry it (core_report)",
    "guard_analysis.py:_HeadraceAnalysis.dependency_cycles": "a list without a place for a note: Headrace.edge_notes",
    "layer_graph_infer.py:propose_layers": "generate_rules (layers from the graph) says it in its notes",
    "resolution.py:ImportResolver.resolve": "one import resolved: its reader says the cut",
    "swift_index_links.py:_IndexLinks._resolve": "Swift's own _import_links, not the scan's edges",
    "sync_graph.py:cycle_marks": "a part of _to_graph_json, which notes it in the graph object",
    "sync_graph.py:_SyncGraph._import_links": "a part of _to_graph_json, which notes it in the graph object",
    "tools/visualization_tools.py:GraphJsonCycleTool.execute_tool": ("the cycles of a graph.json read, not of the scan: "
                                                                     "_noted relays the cut the file's graph object says"),
    "tools/visualization_tools.py:_diagram": "a part of the dependency_report and visualize_dependencies tools (EDGE_TOOLS)",
}


def _made_by(joined, name: str) -> bool:
    """Whether the f-string joined can give name: its constant parts as they are, each value a run of word
    characters"""
    import ast
    import re as regex
    shape = "".join(regex.escape(part.value) if isinstance(part, ast.Constant) else r"\w+" for part in joined.values)
    return regex.fullmatch(shape, name) is not None


def _edge_readers():
    """{'module:Class.function': (whether it calls one of NOTE_CALLS, its MCP tool name or None)} of every function
    of the package that calls one of EDGE_READERS"""
    import ast
    from pathlib import Path
    package = Path(rust_globs.__file__).resolve().parent
    found = {}
    for path in sorted(package.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        owners = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                owners.update({id(item): node for item in node.body})
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            called = {sub.func.attr if isinstance(sub.func, ast.Attribute) else getattr(sub.func, "id", None)
                      for sub in ast.walk(node) if isinstance(sub, ast.Call)}
            called |= {sub.attr for sub in ast.walk(node) if isinstance(sub, ast.Attribute) and sub.attr == "edge_notes"}
            # a call through getattr with a name built in an f-string (the dispatch by the table of languages:
            # getattr(self, f"_classify_{family.name}")) reaches every edge reader whose name that f-string can make
            called |= {reader for sub in ast.walk(node) if isinstance(sub, ast.Call)
                       and getattr(sub.func, "id", None) == "getattr" and len(sub.args) > 1
                       and isinstance(sub.args[1], ast.JoinedStr)
                       for reader in EDGE_READERS if _made_by(sub.args[1], reader)}
            if not called & EDGE_READERS:
                continue
            owner = owners.get(id(node))
            tool = None
            if owner is not None:
                named = [item for item in owner.body if isinstance(item, ast.FunctionDef) and item.name == "get_tool_name"]
                returned = [sub.value.value for item in named for sub in ast.walk(item)
                            if isinstance(sub, ast.Return) and isinstance(sub.value, ast.Constant)]
                tool = returned[0] if returned else None
            name = f"{path.relative_to(package).as_posix()}:{owner.name + '.' if owner is not None else ''}{node.name}"
            found[name] = (bool(called & NOTE_CALLS), tool)
    return found


def test_every_reader_of_the_edges_says_a_cut_or_is_reviewed():
    readers = _edge_readers()
    silent = [name for name, (noted, tool) in readers.items()
              if not noted and tool not in EDGE_TOOLS and name not in READ_FOR_ANOTHER]
    assert silent == []
    assert sorted(set(READ_FOR_ANOTHER) - set(readers)) == []  # no entry outlives its function


def test_pre_commit_names_the_cut_where_its_cycle_step_ran(tmp_path, cut, monkeypatch, capsys, git_env):  # noqa: F811
    root = _project(tmp_path, "pub struct Other;\n")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    (root / "src" / "b.rs").write_text(USES_THING, encoding="utf-8")
    git(root, "add", "-A")
    _, out, _ = _cli(monkeypatch, capsys, root, "pre-commit", "--staged")
    assert len(_edge([line for line in out.splitlines() if EDGE in line])) >= 1


def test_the_cycles_a_stated_entry_keeps_open_are_compared_with_the_cut_said_and_said_once(tmp_path, cut, monkeypatch,
                                                                                           capsys, git_env):  # noqa: F811
    """A project of Rust and Python whose installed name takes an import of a cycle (row C07-5): the second comparison
    (core_stated_cycles) reads the same cut edges, says so itself, and the result names the cut once"""
    from headrace.core_stated_cycles import cuts_of_write
    root = _project(tmp_path)
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + "import_roots: ['.']\ninstalled_names: [redis]\n", encoding="utf-8")
    (root / "proj").mkdir()
    (root / "proj" / "redis.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (root / "proj" / "a.py").write_text("from redis import f\n\nX = f\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    closes = "from a import X\n\n\ndef f():\n    return X\n"
    guard = Headrace(str(root), language="rust")
    core = guard._checker
    maps = core._cycle_maps("proj/redis.py", closes.encode(), "python", guard.project_map)
    assert [record.cause for record in cuts_of_write(core, "proj/redis.py", maps, False)] == ["budget", "stated"]
    written = guard.check_new_code("proj/redis.py", closes)
    assert len(_edge(written.skipped_checks)) == 1 and "installed_names: redis" in " ".join(written.skipped_checks)
    (root / "proj" / "redis.py").write_text(closes, encoding="utf-8")
    git(root, "add", "-A")
    for command in (("pre-commit", "--staged"), ("check", ".", "--base", "HEAD")):
        out = _cli(monkeypatch, capsys, root, *command)[1]
        assert out.count(EDGE) == 1 and out.count("installed_names: redis") == 1, (command, out)


def test_the_exported_graph_json_names_the_cut_in_its_graph_object(tmp_path, cut):
    from headrace.sync import SyncManager
    guard = Headrace(str(_project(tmp_path)), language="rust")
    result = SyncManager(str(guard.project_path)).export(guard)
    graph = json.loads((tmp_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))["graph"]
    assert len(_edge(graph.get("notes") or [])) == 1 and result.details.get("notes") == graph["notes"]


def _exported_as_external(tmp_path):
    """The project under the cut, exported, and its graph.json copied to the place the graph.json tools read by
    default (Headrace's own export is not read there under its own name)"""
    from headrace.sync import SyncManager
    guard = Headrace(str(_project(tmp_path)), language="rust")
    SyncManager(str(guard.project_path)).export(guard)
    exported = (tmp_path / ".headrace" / "graph.json").read_text(encoding="utf-8")
    (tmp_path / ".headrace" / "external-graph.json").write_text(exported, encoding="utf-8")
    return guard


@pytest.mark.parametrize("tool", ["graph_json_cycles", "graph_json_visualize", "graph_json_edge_types"])
def test_the_graph_json_tools_relay_the_cut_headrace_wrote_into_the_file(tmp_path, cut, tool):
    """The second look's M3: a graph.json Headrace wrote under a cut says so in its graph object; each tool that
    reads it says it in notes and in its diagram"""
    from headrace.tools import visualization_tools
    classes = {"graph_json_cycles": visualization_tools.GraphJsonCycleTool,
               "graph_json_visualize": visualization_tools.GraphJsonVisualizationTool,
               "graph_json_edge_types": visualization_tools.GraphJsonEdgeTypeTool}
    guard = _exported_as_external(tmp_path)
    answer = classes[tool]().execute(guard, {})
    assert len(_edge(answer.get("notes") or [])) == 1, answer
    assert len(_edge(line for line in answer["mermaid"].splitlines() if line.strip().startswith("%%"))) == 1


def test_the_graph_json_tools_relay_no_note_of_a_file_another_tool_wrote(tmp_path, cut):
    """Only a file whose generator is headrace speaks for Headrace's cut"""
    from headrace.tools import visualization_tools
    guard = _exported_as_external(tmp_path)
    path = tmp_path / ".headrace" / "external-graph.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["graph"]["generator"] = "another-tool"
    path.write_text(json.dumps(data), encoding="utf-8")
    answer = visualization_tools.GraphJsonCycleTool().execute(guard, {})
    assert "notes" not in answer and "Not checked" not in answer["mermaid"]


def test_the_notes_of_a_headrace_file_in_a_format_this_headrace_does_not_read_are_not_relayed(tmp_path, cut):
    """A file of Headrace's generator in a later format is read as another tool's (format_note): its notes speak
    for no reading this Headrace made, and are not relayed (the third look's f04)"""
    from headrace.tools import visualization_tools
    guard = _exported_as_external(tmp_path)
    path = tmp_path / ".headrace" / "external-graph.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["graph"]["format"] = 99
    path.write_text(json.dumps(data), encoding="utf-8")
    answer = visualization_tools.GraphJsonCycleTool().execute(guard, {})
    assert answer.get("format_note") and "notes" not in answer and "Not checked" not in answer["mermaid"]


@pytest.mark.parametrize("kind", ["cycles", "dependencies"])
def test_visualize_of_a_graph_json_says_the_cut_on_standard_error(tmp_path, cut, monkeypatch, capsys, kind):
    _exported_as_external(tmp_path)
    code, out, err = _cli(monkeypatch, capsys, tmp_path, "visualize", "--source", "graph-json", "--type", kind, ".")
    assert code == 0 and len(_edge(line for line in err.splitlines() if EDGE in line)) == 1


def test_the_note_of_a_glob_search_names_its_one_importer():
    """Several importers are said by the one note of every cut (resolution.edge_cut, tests/test_one_note_of_cut_edges.py):
    no second list of names is bounded here"""
    assert "a use path of src/b.rs stopped" in rust_globs.edge_search_note("src/b.rs")
    assert not hasattr(rust_globs, "EDGE_NOTE_FILES_NAMED")


# ---------- the column of the family indexes decides (the second look's M4) ----------

def test_the_rows_that_search_globs_are_those_whose_index_can_cut_a_search(tmp_path):
    """FamilyIndex.searches_globs is true exactly for the rows whose index answers glob_search_cuts (a PHP row
    marked true is a statement nothing holds)"""
    from headrace.resolution import FAMILY_INDEXES
    marked = {name for name, row in FAMILY_INDEXES.items() if row.searches_globs}
    can_cut = {name for name, row in FAMILY_INDEXES.items()
               if callable(getattr(row.of_project({"files": [], "imports": {}}, tmp_path), "glob_search_cuts", None))}
    assert marked == can_cut and marked


def test_the_reader_of_the_cut_names_no_language_and_no_suffix():
    """edge_cut_files asks the column for the families and the table of languages for their suffixes: no family
    name and no suffix literal in its text"""
    import ast
    import inspect
    from headrace import resolution
    tree = ast.parse(inspect.getsource(resolution.edge_cut_files))
    literals = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    from headrace.languages import EXTENSION_MAP, FAMILY_NAMES
    named = set(FAMILY_NAMES) | set(EXTENSION_MAP) | set().union(*EXTENSION_MAP.values())
    assert [value for value in literals[1:] if value in named] == []  # the docstring apart


# ---------- the list gives the notes of the cut that the check gives (the second look's M2) ----------

_NO_LAYERS = "dependency_cycles:\n  enabled: true\n  layers: true\n"
_EXEMPT = RULES + 'exemptions:\n  - pattern: "src/b.rs"\n    reason: kept\n    checks: [dependency]\n'
_CYCLES_OFF = RULES.replace("dependency_cycles:\n  enabled: true", "dependency_cycles:\n  enabled: false")


_CYCLE_EXEMPT = RULES + 'exemptions:\n  - pattern: "src/b.rs"\n    reason: kept\n    checks: [dependency_cycle]\n'
_USE_ADDED = "use crate::Thing;\nuse crate::a0::T0;\npub struct Other;\n"
_TOOL = "src/tool.py"  # a Python file of the Rust project, whose cycle step reads the same cut edges


@pytest.mark.parametrize("rules, path, code", [
    (RULES, "src/b.rs", USES_THING),  # the scanned content: no change of the graph record
    (RULES, "src/b.rs", USES_THING + "// a comment\n"),  # a body edit that keeps the imports
    (RULES, "src/b.rs", _USE_ADDED),  # a use added
    (RULES, "src/b.rs", "pub struct Other;\n"),  # the cut use removed
    (_NO_LAYERS, "src/b.rs", USES_THING + "// a comment\n"),  # the built-in layers: no layer, no forbidden package
    (_EXEMPT, "src/b.rs", USES_THING + "// a comment\n"),  # the dependency check exempt for the file (mutant d02)
    (_CYCLES_OFF, "src/b.rs", _USE_ADDED),  # the cycle step off (d03)
    (_CYCLE_EXEMPT, "src/b.rs", _USE_ADDED),  # the cycle step exempt for the file (the third look's f05)
    (RULES, _TOOL, "import os\nimport json\n"),  # a Python file whose imports change: the step runs
    (RULES, _TOOL, "def f(:\n"),  # a Python file that does not parse: the check stops before both steps (N1)
], ids=["scanned", "comment", "use-added", "use-removed", "no-layers", "dependency-exempt", "cycles-off",
        "cycle-exempt", "python-changed", "python-syntax-error"])
def test_the_preview_gives_the_notes_of_the_cut_the_check_gives(tmp_path, cut, rules, path, code):
    root = _project(tmp_path)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / _TOOL).write_text("import os\n", encoding="utf-8")
    preview = Headrace(str(root), language="rust").skipped_checks(path, code)
    checked = Headrace(str(root), language="rust").check_new_code(path, code).skipped_checks

    def cut_notes(notes):
        return [note for note in notes if FILE in note or EDGE in note or COUNTED in note]
    assert cut_notes(preview) == cut_notes(checked)
    if path == _TOOL and "import json" in code:  # the case is one where a note is given at all
        assert len(_edge(checked)) == 1


def test_the_answer_kept_for_scan_results_keeps_no_scan_results_alive(tmp_path, cut):
    """The second look's L1: edge_cut_files keeps its answer for later readers of the same scan results without
    holding the scan results themselves"""
    import gc
    import weakref
    from headrace import resolution

    class Scan(dict):  # a dict that can be referred to weakly
        pass
    guard = Headrace(str(_project(tmp_path)), language="rust")
    scan = Scan(guard.project_map)
    alive = weakref.ref(scan)
    resolution._edge_cuts.clear()  # so that this call computes and keeps its answer
    assert resolution.edge_cut_files(scan, guard.project_path) == frozenset({"src/b.rs"})
    del scan
    gc.collect()
    assert alive() is None


def test_a_project_of_families_whose_look_ups_cannot_be_cut_builds_none_of_their_indexes(tmp_path, monkeypatch):
    """edge_cut_files builds the index of the rows marked searches_globs only: a PHP and Rust scan builds the Rust
    one alone"""
    import dataclasses
    from headrace import resolution
    built = []

    def recording(name, row):
        def of_project(project_map, root):
            if not row.searches_globs:
                pytest.fail(f"edge_cut_files built the index of {name}, whose look-ups cannot be cut")
            built.append(name)
            return row.of_project(project_map, root)
        # every row names a model, so that reading an unmarked row reaches its index (not the digest's refusal)
        return dataclasses.replace(row, of_project=of_project, scan_model=row.scan_model or "no_model")
    rows = {name: recording(name, row) for name, row in resolution.FAMILY_INDEXES.items()}
    monkeypatch.setattr(resolution, "FAMILY_INDEXES", rows)
    monkeypatch.setattr(resolution, "_edge_cuts", [])
    scan = {"files": [{"path": "src/a.php", "language": "php"}, {"path": "src/lib.rs", "language": "rust"}],
            "imports": {"src/a.php": ["App\\B"], "src/lib.rs": ["crate::x"]}}
    resolution.edge_cut_files(scan, tmp_path)
    assert built == [name for name, row in rows.items() if row.searches_globs]


def test_a_cut_answer_is_marked_cut_before_it_is_kept(tmp_path, cut):
    """The third look's N3: RustModuleIndex.targets marks a cut look-up's key before it stores the answer, so a
    reader that finds the answer kept also finds it marked (read from the stored state as each store happens)"""
    from headrace.resolution import FAMILY_INDEXES
    guard = Headrace(str(_project(tmp_path)), language="rust")
    index = FAMILY_INDEXES["rust"].of_project(guard.project_map, guard.project_path)
    stored = []

    class Watched(dict):
        def __setitem__(self, key, value):
            stored.append((key, key in index._targets_cut))
            super().__setitem__(key, value)
    index._targets_memo = Watched()
    index.targets("crate::Thing", "src/b.rs", "")
    assert index._targets_cut and set(index._targets_cut) <= {key for key, _ in stored}
    assert all(marked for key, marked in stored if key in index._targets_cut), stored


def test_the_kept_answer_is_told_apart_by_the_crate_model(tmp_path, cut):
    """The third look's f01: scan results that differ only in their crate model get each their own answer, the
    kept one not cleared"""
    from headrace import resolution
    guard = Headrace(str(_project(tmp_path)), language="rust")
    assert resolution.edge_cut_files(guard.project_map, guard.project_path) == frozenset({"src/b.rs"})
    other = dict(guard.project_map, rust_crates={"crates": {}})  # no crate: no use path resolves, nothing is cut
    assert resolution.edge_cut_files(other, guard.project_path) == frozenset()


def test_the_kept_answer_is_told_apart_by_the_imports(tmp_path, cut):
    """The third look's f02: scan results whose entries are equal and whose imports differ (a use path replaced)
    get each their own answer"""
    from headrace import resolution
    guard = Headrace(str(_project(tmp_path)), language="rust")
    assert resolution.edge_cut_files(guard.project_map, guard.project_path) == frozenset({"src/b.rs"})
    imports = dict(guard.project_map["imports"], **{"src/b.rs": ["crate::a0::T0"]})
    other = dict(guard.project_map, imports=imports)
    assert resolution.edge_cut_files(other, guard.project_path) == frozenset()


def test_every_row_marked_names_where_the_scan_results_hold_its_model(tmp_path, monkeypatch):
    """The third look's N3: the digest of the kept answer reads the model a marked row names (scan_model); a row
    marked without one stops edge_cut_files with an error rather than give an answer kept for another model"""
    import dataclasses
    from headrace import resolution
    marked = {name: row for name, row in resolution.FAMILY_INDEXES.items() if row.searches_globs}
    assert marked and all(row.scan_model for row in marked.values())
    guard = Headrace(str(_project(tmp_path)), language="rust")
    assert all(row.scan_model in guard.project_map for row in marked.values())
    rows = {name: dataclasses.replace(row, scan_model=None) for name, row in resolution.FAMILY_INDEXES.items()}
    monkeypatch.setattr(resolution, "FAMILY_INDEXES", rows)
    monkeypatch.setattr(resolution, "_edge_cuts", [])
    with pytest.raises(ValueError, match="scan_model"):
        resolution.edge_cut_files(guard.project_map, guard.project_path)

