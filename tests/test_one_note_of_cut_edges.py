"""One bounded note of the cut dependency edges, made at one place and asked by every output that reads the edges (ledger
row N-258). The designer: "one note per output that reads the edges" (his answer 9 (c) of 2026-12-20), "if several files
are cut, the note names some and ends 'and N more'"; "One note per cut record - 50 lines for 50 cut `use` trees - is the
unbounded form" (his word of 2026-12-23); and a list of names is "as many of the first five as fit, then the count of all
the others, always given", within 48 characters (his answer 3 of the same day).

What is held here: the sentences, as literals; that each output gives one; that the cycle step names every cut of the
edges, once, at the place its line has always had; that the two sides of a comparison are not added up, and a cut that
only the side before the change has is said as such; that the check results keep the scan's own records; and that no
verdict, score or exit status moves. The whole of the cut, for programs, is held by tests/test_edges_cut_key.py."""
import ast
import json
import os
from pathlib import Path

import pytest

from _cut_edges import (CARGO, COMMITS, LONG_USE, TREE, as_json, cli, guard, link_outside, many_files, names, objects,
                        one_file, tool, write)
from headrace import resolution
from headrace.result_notes import Cut
from headrace.visible import visible

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)

HEAD = "dependency edges and the dependency cycles found on them: "
ONE_TREE = ("src/m0.rs: the use tree at line 1 expands to more than 20000 characters, the limit of a statement; it "
            "records no import, as a statement longer than that limit does")
SENTENCES = {
    5: "dependency edges and the dependency cycles found on them: 5 files (src/m0.rs, src/m1.rs, src/m2.rs, src/m3.rs, "
       "s...) are cut (limits reached: rust use trees 5), so an edge, and a cycle through it, may be missing",
    6: "dependency edges and the dependency cycles found on them: 6 files (src/m0.rs, src/m1.rs, src/m2.rs, and 3 more) "
       "are cut (limits reached: rust use trees 6), so an edge, and a cycle through it, may be missing",
    50: "dependency edges and the dependency cycles found on them: 50 files (src/m0.rs, src/m1.rs, src/m10.rs, and 47 "
        "more) are cut (limits reached: rust use trees 50), so an edge, and a cycle through it, may be missing",
}
ONE_FILE = ("dependency edges and the dependency cycles found on them: 1 file (src/a.rs) is cut (limits reached: rust use "
            "trees 50), so an edge, and a cycle through it, may be missing")
# A file whose name holds a control character
STRANGE = "src/we\x1bird.rs"
# New code for src/x.rs of the cycle: its imports change, so the cycle step runs
NEW_X = "pub struct X;\n"


def _notes(root):
    found = guard(root)
    return resolution.edge_cut_notes(found.project_map, found.project_path)


def _counted(lines):
    return [line for line in lines if HEAD in line]


# ---------- the sentence ----------

def test_whole_edges_have_no_note_and_one_cut_has_its_own_sentence(tmp_path):
    assert _notes(write(tmp_path / "whole", many_files(0))) == []
    assert _notes(write(tmp_path / "one", many_files(1))) == [ONE_TREE]


@pytest.mark.parametrize("count", sorted(SENTENCES))
def test_several_cut_files_have_one_note_that_names_some_and_counts_every_one(tmp_path, count):
    assert _notes(write(tmp_path / "p", many_files(count))) == [SENTENCES[count]]


def test_one_file_with_many_cuts_has_one_note_that_counts_them(tmp_path):
    assert _notes(write(tmp_path / "p", one_file(50))) == [ONE_FILE]


@pytest.mark.skipif(os.name == "nt", reason="symbolic links of POSIX")
def test_the_note_of_cuts_of_several_kinds_names_each_limit_and_the_files_not_read(tmp_path, monkeypatch):
    """The designer: a budget reached is "named in the result": the one sentence still says which limits"""
    files = {"Cargo.toml": CARGO, "src/lib.rs": "pub fn f() {}\n", "src/long.rs": LONG_USE, "src/t.rs": f"use {TREE};\n"}
    root = link_outside(write(tmp_path / "p", files))
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: frozenset({"src/g.rs"}))
    assert _notes(root) == [
        "dependency edges and the dependency cycles found on them: 4 files (src/away.rs, src/g.rs, src/long.rs, src/t.rs) "
        "are cut (limits reached: rust glob search 1, rust statements 1, rust use trees 1; not read 1), so an edge, and a "
        "cycle through it, may be missing"]


def _map_of(records):
    return {"files": [{"path": record.file, "cuts": [record.as_entry()]} for record in records]}


def test_the_sentence_of_several_files_is_never_wider_than_a_trend_snapshot_s_note():
    """Every kind of cut a scan entry can keep, and large counts of each: within the 400 characters at which the trend
    cuts a note (visible.SHOWN_LINE_CHARS). A list of names is bounded, the kinds are a closed set; the path of
    one file alone is not bounded, so that sentence can be wider, and the trend then cuts it"""
    from headrace.visible import SHOWN_LINE_CHARS
    long_name = "packages/service-alpha/src/deeply/nested/module/"
    kinds = [("budget", "rust statements"), ("budget", "rust use trees"), ("budget", "php statements"),
             ("budget", "cpp conditions"), ("not_read", "source")]
    records = [Cut(cause=cause, rule=rule, words="w", checks=("dependency_cycle",), file=f"{long_name}{rule}{number}.rs")
               for cause, rule in kinds for number in range(1200)]
    [note] = resolution.edge_cut_notes(_map_of(records))
    assert note.startswith(HEAD + "6000 files (packages/service-alpha/src/de") and len(note) <= SHOWN_LINE_CHARS
    assert all(f"{rule} 1200" in note for cause, rule in kinds if cause == "budget") and "not read 1200" in note


def test_the_names_of_the_note_are_bounded_by_the_one_holder():
    """As literals: 48 characters, the count of the others included, always given"""
    records = [Cut(cause="budget", rule="rust use trees", words="w", file=f"packages/service-alpha/src/{name}/module.rs")
               for name in ("deeply-nested", "deeply-placed")]
    [note] = resolution.edge_cut_notes(_map_of(records))
    assert "2 files (packages/service-alpha/src/deeply..., and 1 more) are cut" in note


@pytest.mark.parametrize("shown", [None, str])
def test_the_width_is_counted_on_the_names_as_they_are_shown(shown):
    """The designer's answer 3 of 2026-12-23: "48 characters on the transformed value, before the quotes". A control
    character is written as an escape of four characters, so a name with three of them is nine characters longer than
    the raw one: beside ", and 1 more" 36 characters are left, which 35 raw ones would fit. shown=str is the road of
    generate_rules in the Python API, whose note is the one of Headrace.edge_notes"""
    name = "src/" + "a" * 25 + "\x1b\x1b\x1b" + ".rs"
    assert len(name) == 35
    records = [_tree_at(name, 1), _tree_at("src/b.rs", 1)]
    [note] = resolution.edge_cut_notes(_map_of(records), shown=shown)
    named = note.partition("2 files (")[2].partition(") are cut")[0]
    assert named == "src/" + "a" * 25 + "\\x1b..., and 1 more" and len(named) == 48
    assert resolution.edge_cut(_map_of(records)).files == (name, "src/b.rs")  # the key keeps the name as it is


LONG = "packages/service-alpha/src/deeply/nested/module/index.rs"


def test_the_path_of_the_one_cut_file_stands_whole_at_any_length(tmp_path, monkeypatch, capsys):
    """The designer's letter 8 (a) of 2026-12-24: "the sole path stays whole in the sentence", a stated exception to the 48
    characters of a list of names: in a text with no key for the file it is the only way to find the source"""
    assert len(LONG) == 56
    root = write(tmp_path / "p", many_files(0, {LONG: f"use {TREE};\n"}))
    said = LONG + ONE_TREE[len("src/m0.rs"):]
    found = guard(root)
    assert resolution.edge_cut_notes(found.project_map, found.project_path) == [said]
    assert [line.strip() for line in found.visualize("cycles").splitlines() if "Not checked" in line] == [
        f"%% Not checked: {said}"]
    assert f"warning: {said}" in cli(root, monkeypatch, capsys, "visualize", "--type", "cycles", ".")[2].splitlines()
    # the notes of generate_rules too, where the MCP tool quotes it
    assert said in found.generate_rules(layers_from="graph")["notes"]
    assert f"'{LONG}'{said[len(LONG):]}" in tool(found, "generate_rules", layers_from="graph")["notes"]


def test_the_path_of_the_one_importer_of_a_cut_glob_search_stands_whole(monkeypatch):
    from headrace.visible import repository_name
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: frozenset({LONG}))
    assert f"a use path of {LONG} stopped" in resolution.edge_cut_notes({})[0]
    assert f"a use path of '{LONG}' stopped" in resolution.edge_cut_notes({}, shown=repository_name)[0]


@pytest.mark.parametrize("form, kinds, before", [
    ("before alone", "rust use trees 1", ", only in the state before the change"), ("two cuts", "rust use trees 2", ""),
    ("two kinds", "rust glob search 1, rust use trees 1", ""),
    ("a kind on each side", "rust glob search 1, rust use trees 1",
     ", 1 of these cuts only in the state before the change")])
def test_the_path_stands_whole_wherever_the_counted_sentence_names_one_file(monkeypatch, form, kinds, before):
    """The reason of the designer's letter 8 (a) of 2026-12-24, "the only locator of the one cut file", holds for one
    file however many cuts it has, and for a cut that only the side before the change has: no width applies"""
    from headrace.visible import repository_name
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: frozenset(
        (project_map or {}).get("cut", ())))
    tree, glob = _map_of([_tree_at(LONG, 1)]), {"cut": [LONG]}
    now, also = {"before alone": ({}, tree), "two cuts": (_map_of([_tree_at(LONG, 1), _tree_at(LONG, 2)]), None),
                 "two kinds": ({**tree, **glob}, None), "a kind on each side": (glob, tree)}[form]
    for shown, name in ((None, LONG), (str, LONG), (repository_name, f"'{LONG}'")):
        assert resolution.edge_cut_notes(now, also=also, shown=shown) == [
            f"{HEAD}1 file ({name}) is cut (limits reached: {kinds}){before}, so an edge, and a cycle through it, may be "
            "missing"]


def test_the_path_of_one_file_with_two_cuts_stands_whole_in_each_text(tmp_path, monkeypatch, capsys):
    """In a diagram and on standard error there is no key for the file"""
    root = write(tmp_path / "p", many_files(0, {LONG: f"use {TREE};\n" * 2}))
    said = ONE_FILE.replace("src/a.rs", LONG).replace("trees 50", "trees 2")
    found = guard(root)
    assert [line.strip() for line in found.visualize("cycles").splitlines() if "Not checked" in line] == [
        f"%% Not checked: {said}"]
    assert f"warning: {said}" in cli(root, monkeypatch, capsys, "visualize", "--type", "cycles", ".")[2].splitlines()
    assert said in found.generate_rules(layers_from="graph")["notes"]
    assert said.replace(LONG, f"'{LONG}'") in tool(found, "generate_rules", layers_from="graph")["notes"]


def test_the_path_of_the_one_file_whose_cut_the_change_mended_stands_whole(tmp_path, monkeypatch, capsys,
                                                                           git_env):  # noqa: F811
    root = _repository(tmp_path / "p", many_files(0, {**COMMITS, LONG: f"use {TREE};\n"}),
                       {LONG: "pub fn a() {}\n", "src/x.rs": NEW_X})
    answer = as_json(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    assert _counted(answer["skipped_checks"]) == [BEFORE_ONLY.replace("src/a.rs", LONG)]


@pytest.mark.parametrize("count", [1, 2])
def test_a_note_of_the_edges_is_the_note_of_its_record_byte_for_byte(count):
    """One function writes both (result_notes.Cut.line): a control character of a name is its escape in each"""
    scan = _map_of([_tree_at(f"src/we\x1bird{index}.rs", 1) for index in range(count)])
    [note] = resolution.edge_cut_notes(scan)
    assert note == resolution.edge_cut_value(scan)["note"] and "src/we\\x1bird0.rs" in note and "\x1b" not in note


# ---------- the two sides of a comparison ----------

def _tree_at(file, line):
    return Cut(cause="budget", rule="rust use trees", words=f"the use tree at line {line} is cut", file=file, at=line,
               checks=("dependency", "dependency_cycle"), limit=20000)


def test_a_cut_statement_that_only_moved_is_one_cut():
    before, now = _tree_at("src/a.rs", 3), _tree_at("src/a.rs", 4)
    assert resolution.edge_cut(_map_of([now]), also=_map_of([before])) == now
    fifty = [_tree_at("src/a.rs", line) for line in range(2, 52)]
    record = resolution.edge_cut(_map_of(fifty), also=_map_of([_tree_at("src/a.rs", line) for line in range(1, 51)]))
    assert record.note() == ONE_FILE and record.files == ("src/a.rs",)


def test_a_cut_only_the_state_before_the_change_has_is_said_as_such():
    """Never in the present: the project as it is holds no such statement. Its record leaves the cycles alone short"""
    record = resolution.edge_cut(_map_of([]), also=_map_of([_tree_at("src/a.rs", 3)]))
    assert record.note() == (
        "dependency edges and the dependency cycles found on them: 1 file (src/a.rs) is cut (limits reached: rust use "
        "trees 1), only in the state before the change, so an edge, and a cycle through it, may be missing")
    assert record.checks == ("dependency_cycle",) and record.files == ("src/a.rs",) and record.at is None
    two = resolution.edge_cut({}, also=_map_of([_tree_at("src/a.rs", 3), _tree_at("src/b.rs", 1)]))
    assert ("2 files (src/a.rs, src/b.rs) are cut (limits reached: rust use trees 2), only in the state before the "
            "change, so an edge") in two.note()
    some = resolution.edge_cut(_map_of([_tree_at("src/c.rs", 1)]),
                               also=_map_of([_tree_at("src/a.rs", 3), _tree_at("src/c.rs", 9)]))
    assert ("2 files (src/a.rs, src/c.rs) are cut (limits reached: rust use trees 2), 1 of these cuts only in the state "
            "before the change, so") in some.note()


def test_a_glob_search_cut_on_one_side_alone_is_told_apart_too(monkeypatch):
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: frozenset(
        (project_map or {}).get("cut", ())))
    now, before = {"cut": ["src/a.rs"]}, {"cut": ["src/a.rs", "src/b.rs"]}
    assert "a use path of src/a.rs stopped" in resolution.edge_cut(now, also={"cut": ["src/a.rs"]}).note()
    assert "rust glob search 2), 1 of these cuts only in the state before the change" in resolution.edge_cut(
        now, also=before).note()
    assert "rust glob search 1), only in the state before the change" in resolution.edge_cut({}, also=now).note()


# ---------- every output that reads the edges gives one note ----------

@pytest.fixture(scope="module")
def fifty(tmp_path_factory):
    """50 files with one cut use tree each, and a file cycle"""
    return write(tmp_path_factory.mktemp("fifty") / "p", many_files(50))


EACH = [ONE_TREE.replace("src/m0.rs", name) for name in names(50)]


def test_the_python_api_gives_one_note_with_the_whole_beside_it(fifty):
    """The designer's letter 7 (a) of 2026-12-24 speaks for the API too: the one note in edge_notes, in the warnings of
    get_dependency_report and in the graph object of the dependency graph's JSON; every cut in edges_cut"""
    from headrace.dep_graph import visualize_project_deps
    found = guard(fifty)
    assert found.edge_notes == [SENTENCES[50]] and len(found.edge_cut["records"]) == 50
    warnings = found.get_dependency_report(diagrams=())["warnings"]
    assert _counted(warnings) == [SENTENCES[50]] and not [line for line in warnings if "the use tree at line" in line]
    graph = json.loads(visualize_project_deps(str(fifty), "json", language="rust", gitignore=None))["graph"]
    assert graph["notes"] == [SENTENCES[50]] and len(graph["edges_cut"]["records"]) == 50


def test_each_diagram_says_one_line(fifty):
    found = guard(fifty)
    report = found.get_dependency_report()
    for diagram in (report["visualization"], report["cycle_visualization"], found.visualize("dep_graph"),
                    found.dependency_diagram("t")[0]):
        assert [line.strip() for line in diagram.splitlines() if "Not checked" in line] == [
            f"%% Not checked: {SENTENCES[50]}"]


def test_each_cycle_suggestion_carries_one_note(fifty, monkeypatch, capsys):
    cycles = [item for item in guard(fifty).suggest_refactoring() if item["type"] == "circular_dependency"]
    assert cycles and all(item["skipped_checks"] == [SENTENCES[50]] for item in cycles)
    answer = as_json(fifty, monkeypatch, capsys, "report", ".")
    assert [item["skipped_checks"] for item in answer["suggestions"] if item["type"] == "circular_dependency"] == [
        [SENTENCES[50]] for _ in cycles]


@pytest.mark.parametrize("name", ["suggest_refactoring", "analyze_architecture", "dependency_report",
                                  "visualize_dependencies", "visualize_cycles", "sync_export"])
def test_each_mcp_tool_that_reads_the_edges_gives_one_note(tmp_path, name):
    answer = tool(guard(write(tmp_path / "p", many_files(50))), name)
    assert answer["notes"].count(SENTENCES[50]) == 1
    assert not [note for note in answer["notes"] if "the use tree at line" in note]


@pytest.mark.parametrize("more", [{}, {"detail": "summary"}])
def test_the_warnings_of_the_mcp_dependency_report_hold_one_note(fifty, more):
    """The list of the API's report, folded for an agent"""
    warnings = tool(guard(fifty), "dependency_report", **more)["warnings"]
    assert _counted(warnings) == [SENTENCES[50]] and not [line for line in warnings if "the use tree at line" in line]


def test_the_items_of_the_mcp_suggest_refactoring_carry_one_note(fifty):
    items = [item for item in tool(guard(fifty), "suggest_refactoring")["suggestions"]
             if item["type"] == "circular_dependency"]
    assert items and all(item["skipped_checks"] == [SENTENCES[50]] for item in items)


def test_generate_rules_gives_one_note_with_its_names_as_it_writes_them(fifty):
    """Its two scans (the project's and the one its proposals are measured in) agree here, so the sentence stands once;
    the MCP tool quotes each name, the quotes outside the width"""
    said = [note for note in guard(fifty).generate_rules(layers_from="graph")["notes"] if HEAD in note]
    assert said == [SENTENCES[50]]
    quoted = [note for note in tool(guard(fifty), "generate_rules", layers_from="graph")["notes"] if HEAD in note]
    assert quoted == [SENTENCES[50].replace("src/m0.rs, src/m1.rs, src/m10.rs", "'src/m0.rs', 'src/m1.rs', 'src/m10.rs'")]


@pytest.mark.skipif(os.name == "nt", reason="symbolic links of POSIX")
def test_generate_rules_gives_two_notes_when_its_two_scans_are_cut_otherwise(tmp_path):
    """Without a rules file the path proposals are measured by a guard of their own, which detects the languages. For a
    guard made for Rust alone in a project of Rust and Go, that scan reads the Go files too and meets one cut more, a
    link that leads outside: two different sentences, each true of its own scan"""
    root = write(tmp_path / "p", many_files(6, {"go.mod": "module example.com/p\n\ngo 1.21\n",
                                                "tools/main.go": "package main\n\nfunc main() {}\n"}))
    outside = tmp_path / "outside.go"
    outside.write_text("package main\n", encoding="utf-8")
    os.symlink(outside, root / "tools" / "away.go")
    said = [note for note in guard(root).generate_rules(layers_from="graph")["notes"] if HEAD in note]
    assert said == [SENTENCES[6], f"{HEAD}7 files (src/m0.rs, src/m1.rs, src/m2.rs, and 4 more) are cut (limits reached: "
                                  "rust use trees 6; not read 1), so an edge, and a cycle through it, may be missing"]


@pytest.mark.parametrize("args", [("report", "."), ("visualize", "--type", "cycles", "."),
                                  ("visualize", "--type", "dependencies", ".")])
def test_the_command_line_says_one_line_on_standard_error(fifty, monkeypatch, capsys, args):
    code, _, err = cli(fifty, monkeypatch, capsys, *args)
    assert code == 0 and [line for line in err.splitlines() if HEAD in line] == [f"warning: {SENTENCES[50]}"]


def test_a_snapshot_of_the_trend_gives_one_note_and_the_whole_beside_it(tmp_path, monkeypatch, capsys):
    """headrace trend --format json, a list of the snapshots, gives each whole; the MCP tool scan_trend leaves the whole of the
    cut out, as every MCP answer does"""
    from headrace.trend import read_history
    root = write(tmp_path / "p", many_files(50))
    found = guard(root)
    assert found.project_map
    [snapshot] = read_history(root)
    assert snapshot["not_checked"] == [SENTENCES[50]] and snapshot["edges_cut"] == found.edge_cut
    assert as_json(root, monkeypatch, capsys, "trend") == [snapshot]
    answer = tool(found, "scan_trend")
    assert answer["snapshots"] == [{key: value for key, value in snapshot.items() if key != "edges_cut"}]
    assert len(answer["notes"]) == 2 and answer["notes"][1] == SENTENCES[50]  # the line of the times, then the note


def test_a_snapshot_of_whole_edges_has_neither_key(tmp_path):
    from headrace.trend import read_history
    root = write(tmp_path / "p", many_files(0))
    assert guard(root).project_map and not {"not_checked", "edges_cut"} & set(read_history(root)[-1])


def test_the_whole_of_a_cut_takes_no_more_room_in_a_snapshot_than_a_note_for_each_cut_took(fifty):
    """The history is not read past its cap (repository_files, the kind history): the key with its note is smaller than the
    notes it takes the place of, at 50 cut files"""
    def size(value):
        return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))
    assert size(guard(fifty).edge_cut) + size([SENTENCES[50]]) < size(EACH)


def test_the_trend_gives_one_note_for_each_different_state_of_the_cuts(tmp_path):
    """The notes of a report over several snapshots: the line that names the times, then every DIFFERENT note the
    snapshots shown hold; equal ones stand once, and a snapshot written before this line keeps the notes it holds"""
    from headrace import trend

    def snapshot(minute, cycles, notes):
        return trend.build_snapshot({"files": []}, now=minute * 60.0, cycles=cycles, not_checked=notes)
    earlier = [ONE_TREE, ONE_TREE.replace("m0", "m1")]
    for item in (snapshot(1, 1, earlier), snapshot(2, 2, [SENTENCES[5]]), snapshot(3, 3, [SENTENCES[5]]),
                 snapshot(4, 4, [SENTENCES[6]])):
        assert trend.append_snapshot(tmp_path, item)
    assert trend.trend_report(tmp_path)["notes"][1:] == [*earlier, SENTENCES[5], SENTENCES[6]]


def test_the_mcp_trend_folds_the_snapshots_after_it_leaves_the_whole_of_the_cut_out(tmp_path):
    """Two snapshots that differ in edges_cut alone (a cut statement moved by a line) are two in the history file and in the
    command line's JSON, and one for an agent: never two neighbours that differ in nothing but the time"""
    from headrace import trend
    root = write(tmp_path / "p", many_files(0))
    found = guard(root)
    (root / trend.HISTORY_FILE).unlink(missing_ok=True)

    def snapshot(minute, line):
        cut = resolution.edge_cut_value(_map_of([_tree_at("src/a.rs", line), _tree_at("src/b.rs", 1)]))
        return trend.build_snapshot({"files": []}, now=minute * 60.0, not_checked=[cut["note"]], edges_cut=cut)
    for item in (snapshot(1, 1), snapshot(2, 2), {**snapshot(3, 2), "cycles": 1}):
        assert trend.append_snapshot(root, item)
    assert trend.trend_report(root)["total"] == 3
    answer = trend.trend_report(root, leave_out=("edges_cut",))
    assert [item["timestamp"] for item in answer["snapshots"]] == ["1970-01-01T00:01:00Z", "1970-01-01T00:03:00Z"]
    assert answer["total"] == 2 and answer["last_change"]["cycles"] == 1
    # the answer itself says that total is not the number of snapshots in the file (the designer's answer of 2026-12-24)
    assert answer["snapshots_count"] == 3 and answer["snapshots_folded"] == (
        ".headrace/cache/history.jsonl holds 3 snapshots and total counts 2: each run of snapshots equal but for the time "
        "and edges_cut, which this answer leaves out, counts as one and is given as its first")
    given = next(item for item in _tools() if item.get_name() == "scan_trend").execute_tool(found, {})
    assert given == answer and not [item for item in objects(given) if "edges_cut" in item]
    assert "snapshots_folded" not in trend.trend_report(root)  # every snapshot differs where edges_cut is read


def _tools():
    from headrace.tools import get_all_tools
    return get_all_tools()


# ---------- an exported graph.json, and the outputs that relay its notes ----------

def _exported(root):
    """(the graph object of the project's export, the export's result)"""
    from headrace.sync import SyncManager
    result = SyncManager(str(root)).export(guard(root))
    return json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))["graph"], result


def test_an_exported_graph_json_gives_one_note_and_the_whole_beside_it(tmp_path):
    root = write(tmp_path / "p", many_files(50))
    graph, result = _exported(root)
    assert graph["notes"] == [SENTENCES[50]] and result.details["notes"] == [SENTENCES[50]]
    assert graph["edges_cut"] == guard(root).edge_cut
    assert graph["edges_cut"]["files"] == names(50) and len(graph["edges_cut"]["records"]) == 50


def test_the_export_of_whole_edges_has_neither_key(tmp_path):
    graph, result = _exported(write(tmp_path / "p", many_files(0)))
    assert "notes" not in graph and "edges_cut" not in graph and "notes" not in result.details


def _cut_projects():
    """The projects the schema is tried on: one cut, a cut glob search (its importer patched in), many, a strange name"""
    yield "one", many_files(1), frozenset()
    yield "glob", many_files(0), frozenset({"src/x.rs"})
    yield "many", many_files(50), frozenset()
    if os.name != "nt":  # Windows refuses a control character in a file name
        yield "strange", many_files(0, {STRANGE: f"use {TREE};\n"}), frozenset()


@pytest.mark.parametrize("name, files, globs", list(_cut_projects()), ids=lambda value: value if isinstance(value, str)
                         else "")
def test_the_schema_describes_the_key_and_the_note_is_the_record_s(tmp_path, monkeypatch, name, files, globs):
    """The published schema holds for each kind of cut; a note in notes is the note of edges_cut byte for byte, a control
    character as its escape in both; and each required key is asked for"""
    from headrace.graph_json_schema import SCHEMA
    from headrace.json_schema_subset import errors
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: globs)
    root = write(tmp_path / "p", files)
    graph, _ = _exported(root)
    assert graph["notes"] == [graph["edges_cut"]["note"]] and "\x1b" not in graph["notes"][0]
    data = json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    assert errors(data, SCHEMA) == []
    for key in ("files", "records", "note"):
        lacking = json.loads(json.dumps(data))
        del lacking["graph"]["edges_cut"][key]
        assert errors(lacking, SCHEMA) != [], key
    for record in data["graph"]["edges_cut"]["records"][:1]:
        record["line"] = "1"
        assert errors(data, SCHEMA) != []


def test_the_texts_of_the_schema_are_true_of_one_cut_and_of_many():
    """file: the cut file of one cut, empty where cuts are counted (files names them) and for a file not read (source names
    it); words: what stands in the note between the path of one cut and the consequence"""
    tree = _tree_at("src/a.rs", 3)._replace(consequence="it records no import")
    one = resolution.edge_cut_value(_map_of([tree]))
    assert one["file"] == "src/a.rs" and one["note"] == f"src/a.rs: {one['words']}; {one['consequence']}"
    many = resolution.edge_cut_value(_map_of([_tree_at("src/a.rs", 3), _tree_at("src/a.rs", 4)]))
    assert many["file"] == "" and many["files"] == ["src/a.rs"] and many["note"] == many["words"]
    link = Cut(cause="not_read", rule="source", words="cannot read src/l.rs: a link", source="src/l.rs")
    unread = resolution.edge_cut_value({"files": [{"path": "src/l.rs", "cuts": [link.as_entry()]}]})
    assert unread["file"] == "" and unread["source"] == "src/l.rs" and unread["note"] == unread["words"]
    assert unread["records"] == [{"file": "src/l.rs", "line": None, "rule": "source", "limit": None}]


def test_sync_export_says_one_line_on_standard_error(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", many_files(50))
    code, _, err = cli(root, monkeypatch, capsys, "sync", "export")
    assert code == 0 and [line for line in err.splitlines() if HEAD in line] == [f"warning: {SENTENCES[50]}"]


GRAPH_TOOLS = ["graph_json_cycles", "graph_json_visualize", "graph_json_edge_types"]


def _as_external(root, notes=None):
    """The export at the place the graph.json tools read by default; notes: those of an export of before this line"""
    _exported(root)
    data = json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    if notes is not None:
        data["graph"].pop("edges_cut", None)
        data["graph"]["notes"] = notes
    (root / ".headrace" / "external-graph.json").write_text(json.dumps(data), encoding="utf-8")
    return root


@pytest.mark.parametrize("name", GRAPH_TOOLS)
def test_the_graph_json_tools_relay_the_one_note_and_not_the_key(tmp_path, name):
    answer = tool(guard(_as_external(write(tmp_path / "p", many_files(50)))), name)
    assert answer["notes"] == [SENTENCES[50]] and not [item for item in objects(answer) if "edges_cut" in item]
    assert [line.strip() for line in answer["mermaid"].splitlines() if "Not checked" in line] == [
        f"%% Not checked: {SENTENCES[50]}"]


@pytest.mark.parametrize("name", GRAPH_TOOLS)
def test_a_graph_json_written_before_keeps_the_notes_it_holds(tmp_path, name):
    """The tools relay what the file says: "one note" is of a file written from now on"""
    earlier = [ONE_TREE.replace("m0", f"m{index}") for index in range(6)]
    root = _as_external(write(tmp_path / "p", many_files(6)), earlier)
    assert tool(guard(root), name)["notes"] == earlier


@pytest.mark.parametrize("kind", ["cycles", "dependencies", "edge-types"])
def test_visualize_of_a_graph_json_says_one_line_on_standard_error(tmp_path, monkeypatch, capsys, kind):
    root = _as_external(write(tmp_path / "p", many_files(50)))
    code, _, err = cli(root, monkeypatch, capsys, "visualize", "--source", "graph-json", "--type", kind, ".")
    assert code == 0 and [line for line in err.splitlines() if HEAD in line] == [f"warning: {SENTENCES[50]}"]


# ---------- the cycle step of a check of new code ----------

def _edge_records(result):
    return [record for record in result.skips if record.files]


def test_the_cycle_step_of_new_code_names_every_cut_of_the_edges_once(tmp_path):
    root = write(tmp_path / "p", many_files(50))
    result = guard(root).check_new_code("src/x.rs", NEW_X)
    [record] = _edge_records(result)
    assert record.files == tuple(names(50)) and record.note() == SENTENCES[50]
    assert result.skipped_checks.count(SENTENCES[50]) == 1
    # beside it, the scan's own records and lines, as before
    assert len([kept for kept in result.skips if kept.rule == "rust use trees" and kept.file]) == 50


def test_with_one_cut_the_result_is_the_one_without_the_step_s_note(tmp_path, monkeypatch):
    """The scan's one record is in the result already (the scan's map hands it to the check): the step names the same
    record, so the result is, line by line and in order, the one it was before the step asked for it"""
    from headrace import core_cycles
    root, asked = write(tmp_path / "p", many_files(1)), []
    original = core_cycles.edge_cut

    def watched(*args, **kwargs):
        asked.append(original(*args, **kwargs))
        return asked[-1]
    monkeypatch.setattr(core_cycles, "edge_cut", watched)
    found = guard(root).check_new_code("src/x.rs", NEW_X)
    assert [record.note() for record in asked] == [ONE_TREE]  # the step ran and has the record
    monkeypatch.setattr(core_cycles, "edge_cut", lambda *args, **kwargs: None)
    before = guard(root).check_new_code("src/x.rs", NEW_X)
    assert found.skipped_checks == before.skipped_checks and found.skips == before.skips
    assert found.skipped_checks.count(ONE_TREE) == 1


def test_new_code_that_brings_the_project_s_only_cut_adds_no_line_of_the_step(tmp_path):
    """The build of the scan with the new code hands its record, so the step adds nothing: one line, one record"""
    code = f"use crate::y::Y;\nuse {TREE};\npub struct X;\n"
    result = guard(write(tmp_path / "p", many_files(0))).check_new_code("src/x.rs", code)
    lines = [line for line in result.skipped_checks if "the use tree at line 2" in line]
    assert len(lines) == 1 and not _counted(result.skipped_checks)
    assert [(record.file, record.at) for record in result.skips if record.rule == "rust use trees"] == [("src/x.rs", 2)]


def test_new_code_that_mends_the_project_s_only_cut_gains_a_line_and_a_record(tmp_path):
    """The scan's own line stays, for the scan was read; the step says that the cut stands only before the change"""
    result = guard(write(tmp_path / "p", one_file(1))).check_new_code("src/a.rs", "pub fn a() {}\n")
    assert _counted(result.skipped_checks) == [BEFORE_ONLY]
    [record] = _edge_records(result)
    assert record.files == ("src/a.rs",)




def test_the_step_s_line_of_a_glob_search_writes_a_control_character_as_its_escape_once(tmp_path, monkeypatch):
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: frozenset({STRANGE}))
    result = guard(write(tmp_path / "p", many_files(0))).check_new_code("src/x.rs", NEW_X)
    lines = [line for line in result.skipped_checks if "ird.rs" in line]
    assert len(lines) == 1 and "src/we\\x1bird.rs" in lines[0] and "\x1b" not in lines[0]
    [record] = [record for record in result.skips if record.rule == "rust glob search"]
    assert lines == [visible(record.note())]


@pytest.mark.skipif(os.name == "nt", reason="Windows refuses a control character in a file name")
def test_the_line_of_the_one_cut_file_with_a_control_character_stands_once_escaped(tmp_path):
    root = write(tmp_path / "p", many_files(0, {STRANGE: f"use {TREE};\n"}))
    lines = [line for line in guard(root).check_new_code("src/x.rs", NEW_X).skipped_checks if "ird.rs" in line]
    assert len(lines) == 1 and lines[0].startswith("src/we\\x1bird.rs: the use tree at line 1")


def test_what_a_result_does_not_hold_yet_is_asked_in_one_place():
    """The step of a check and the commit-time step add a record and its line by one function: a record that is held
    adds no line, a new one its line as visible writes it, each once"""
    from headrace.result_notes import not_yet_named
    held, new = _tree_at("src/a.rs", 1), _tree_at(STRANGE, 2)
    assert not_yet_named([held, new, new], [held], []) == ((new,), (visible(new.note()),))
    assert not_yet_named([new], [], [visible(new.note())]) == ((new,), ())
    assert not_yet_named([], [held], ["a line"]) == ((), ())


# ---------- the cycle step of check --base and of a commit ----------

def test_a_cut_of_a_renamed_file_is_one_cut():
    """The comparison knows the old name of a file git pairs (core_cycles.CommitChange.renames), as the cycles do"""
    before, now = _tree_at("src/a.rs", 1), _tree_at("src/b.rs", 1)
    assert resolution.edge_cut(_map_of([now]), also=_map_of([before]), renames={"src/a.rs": "src/b.rs"}) == now
    mended = resolution.edge_cut({"files": [{"path": "src/b.rs"}]}, also=_map_of([before]),
                                 renames={"src/a.rs": "src/b.rs"})
    assert mended.files == ("src/b.rs",) and "only in the state before the change" in mended.note()
    assert resolution.edge_cut(_map_of([now]), also=_map_of([before])).files == ("src/a.rs", "src/b.rs")  # no pair


@pytest.mark.parametrize("new", [None, "notes/a.txt"])
def test_a_rename_to_a_path_the_scan_does_not_hold_keeps_the_old_name(new):
    """A file moved out of the project comes with no new path (None), one renamed to a name the scan does not read with a
    path no scan holds: the cut stands before the change alone, under the name it had there; never under the new one"""
    before, now = [_tree_at("src/a.rs", 1), _tree_at("src/b.rs", 1)], _map_of([_tree_at("src/b.rs", 1)])
    record = resolution.edge_cut(now, also=_map_of(before), renames={"src/a.rs": new})
    assert record.files == ("src/a.rs", "src/b.rs")
    assert "rust use trees 2), 1 of these cuts only in the state before the change" in record.note()
    alone = resolution.edge_cut({}, also=_map_of(before[:1]), renames={"src/a.rs": new})
    assert alone.files == ("src/a.rs",) and "1 file (src/a.rs) is cut" in alone.note()


def _below(tmp_path, count, change):
    """The root of a project with a rules file of its own in a directory of a repository, committed; then change written and
    src/m0.rs moved out of the project"""
    repo = tmp_path / "repo"
    root = write(repo / "proj", many_files(count, COMMITS))
    write(repo, {"other/keep.txt": "kept\n"})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "mv", "proj/src/m0.rs", "other/m0.rs")
    return write(root, change)


BEFORE_M0 = ("dependency edges and the dependency cycles found on them: 1 file (src/m0.rs) is cut (limits reached: rust use "
             "trees 1), only in the state before the change, so an edge, and a cycle through it, may be missing")


def test_a_cut_file_moved_out_of_a_project_below_its_repository_is_a_cut_before_the_change(tmp_path, monkeypatch, capsys,
                                                                                           git_env):  # noqa: F811
    """With another file still cut: the command gives its verdict (it ended with an internal error, exit status 2)"""
    root = _below(tmp_path, 2, {"src/x.rs": NEW_X})
    code, out, err = cli(root, monkeypatch, capsys, "check", ".", "--base", "HEAD", "--format", "json")
    assert code != 2 and "internal error" not in err, err
    assert _counted(json.loads(out)["skipped_checks"]) == [
        "dependency edges and the dependency cycles found on them: 2 files (src/m0.rs, src/m1.rs) are cut (limits reached: "
        "rust use trees 2), 1 of these cuts only in the state before the change, so an edge, and a cycle through it, may be "
        "missing"]


def test_the_move_alone_gives_the_exit_status_it_gave(tmp_path, monkeypatch, capsys, git_env):  # noqa: F811
    from headrace import cli_cycles
    root = _below(tmp_path, 2, {})
    named = cli(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    monkeypatch.setattr(cli_cycles, "edge_cut", lambda *args, **kwargs: None)
    assert named[0] == cli(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")[0] != 2, named[2]


def test_the_only_cut_file_moved_out_keeps_its_name(tmp_path, monkeypatch, capsys, git_env):  # noqa: F811
    root = _below(tmp_path, 1, {"src/x.rs": NEW_X})
    answer = as_json(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    assert _counted(answer["skipped_checks"]) == [BEFORE_M0]
    assert [record["files"] for record in answer["skips"] if "files" in record] == [["src/m0.rs"]]


def test_a_cut_file_renamed_to_a_name_the_scan_does_not_read_keeps_its_name(tmp_path, monkeypatch, capsys,
                                                                            git_env):  # noqa: F811
    root = _repository(tmp_path / "p", many_files(1, {**COMMITS, "notes/keep.txt": "kept\n"}), {"src/x.rs": NEW_X})
    git(root, "mv", "src/m0.rs", "notes/a.txt")
    answer = as_json(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    assert _counted(answer["skipped_checks"]) == [BEFORE_M0]
    assert [record["files"] for record in answer["skips"] if "files" in record] == [["src/m0.rs"]]


def test_a_file_moved_by_git_counts_once(tmp_path, monkeypatch, capsys, git_env):  # noqa: F811
    root = _repository(tmp_path / "p", many_files(2, COMMITS), {})
    git(root, "mv", "src/m0.rs", "src/moved.rs")
    answer = as_json(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    assert _counted(answer["skipped_checks"]) == [
        "dependency edges and the dependency cycles found on them: 2 files (src/m1.rs, src/moved.rs) are cut (limits "
        "reached: rust use trees 2), so an edge, and a cycle through it, may be missing"]

def _repository(root, files, change):
    write(root, files)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return write(root, change)


BEFORE_ONLY = ("dependency edges and the dependency cycles found on them: 1 file (src/a.rs) is cut (limits reached: rust "
               "use trees 1), only in the state before the change, so an edge, and a cycle through it, may be missing")


def test_a_cut_only_the_revision_has_is_named_on_each_result_whose_step_ran(tmp_path, monkeypatch, capsys,
                                                                            git_env):  # noqa: F811
    """The long use of src/a.rs is mended in the change: the edges of the revision were read short, which no result
    named (a silence)"""
    root = _repository(tmp_path / "p", one_file(1, COMMITS), {"src/a.rs": "pub fn a() {}\n", "src/x.rs": NEW_X})
    answer = as_json(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    assert answer["skipped_checks"].count(BEFORE_ONLY) == 1
    assert {entry["file"]: entry["skipped_checks"].count(BEFORE_ONLY) for entry in answer["files"]} == {
        "src/a.rs": 1, "src/x.rs": 1}
    [record] = [item for item in answer["skips"] if item["note"] == BEFORE_ONLY]
    assert record["files"] == ["src/a.rs"] and record["at"] is None and record["checks"] == ["dependency_cycle"]


def test_a_file_exempt_from_the_cycles_alone_names_neither_that_record_nor_its_line(tmp_path, monkeypatch, capsys,
                                                                                    git_env):  # noqa: F811
    rules = COMMITS[".headrace/rules.yaml"] + ("exemptions:\n  - pattern: src/x.rs\n    reason: kept\n"
                                               "    checks: [dependency_cycle]\n")
    root = _repository(tmp_path / "p", one_file(1, {".headrace/rules.yaml": rules}),
                       {"src/a.rs": "pub fn a() {}\n", "src/x.rs": NEW_X})
    answer = as_json(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    named = {entry["file"]: [record["note"] for record in entry["skips"]] + entry["skipped_checks"]
             for entry in answer["files"]}
    assert BEFORE_ONLY in named["src/a.rs"] and not _counted(named["src/x.rs"])


def test_fifty_statements_that_moved_by_a_line_are_fifty_cuts(tmp_path, monkeypatch, capsys, git_env):  # noqa: F811
    files = one_file(50, COMMITS)
    root = _repository(tmp_path / "p", files, {"src/a.rs": "// moved\n" + files["src/a.rs"]})
    answer = as_json(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    assert _counted(answer["skipped_checks"]) == [ONE_FILE]


def test_pre_commit_names_every_cut_of_the_edges_in_one_line(tmp_path, monkeypatch, capsys, git_env):  # noqa: F811
    root = _repository(tmp_path / "p", many_files(50, COMMITS), {"src/x.rs": NEW_X})
    git(root, "add", "-A")
    out = cli(root, monkeypatch, capsys, "pre-commit", "--staged")[1]
    assert len([line for line in out.splitlines() if SENTENCES[50] in line]) == 1


# ---------- what does not move ----------

def test_a_directory_s_check_keeps_the_scan_s_own_records_and_lines(fifty, monkeypatch, capsys):
    """No cycle step runs for files on disk: check . gives the 50 records, each with its file and line, in every entry,
    and no record that counts (the contract of the command line's JSON stays complete)"""
    answer = as_json(fifty, monkeypatch, capsys, "check", ".")
    for given in [answer, *answer["files"]]:
        assert sorted((record["file"], record["at"]) for record in given["skips"]) == [(name, 1) for name in names(50)]
        assert not _counted(given["skipped_checks"]) and not [record for record in given["skips"] if "files" in record]


def test_a_directory_s_sarif_keeps_each_notification_of_the_scan_s_records(fifty, monkeypatch, capsys):
    """The notification of each of the 50 records keeps its keys, their order and their values, and nothing of the edges' own
    note stands in the log. This reads the parsed log, not its bytes"""
    out = cli(fifty, monkeypatch, capsys, "check", ".", "--format", "sarif")[1]
    log = json.loads(out)
    said = log["runs"][0]["invocations"][0]["toolExecutionNotifications"]
    kept = [json.dumps(item) for item in said if "the use tree at line" in item["message"]["text"]]
    assert kept == [json.dumps({"level": "note", "message": {"text": note}, "properties": {
        "cause": "budget", "rule": "rust use trees", "words": note.partition(": ")[2].partition("; ")[0],
        "consequence": note.partition("; ")[2], "checks": ["dependency", "dependency_cycle"], "file": name, "source": "",
        "covers": "", "at": 1, "limit": 20000, "measure": None}}) for name, note in zip(names(50), EACH)]
    assert HEAD not in out and "edges_cut" not in out


def _verdict(answer):
    return {key: answer[key] for key in ("risk_score", "go_ahead", "risk_level", "violations")}


def test_no_verdict_of_new_code_moves(tmp_path, monkeypatch):
    """The step's record changes no finding, score or go-ahead: the same check with no record of the edges"""
    from headrace import core_cycles
    root = write(tmp_path / "p", many_files(6))

    def verdicts():
        found = guard(root)
        return [_verdict(vars(found.check_new_code(path, code))) for path, code in (
            ("src/x.rs", NEW_X), ("src/z.rs", "use crate::x::X;\n"), ("src/lib.rs", "use crate::x::X;\npub mod x;\n"))]
    named = verdicts()
    monkeypatch.setattr(core_cycles, "edge_cut", lambda *args, **kwargs: None)
    assert named == verdicts()


def test_no_verdict_and_no_exit_status_of_a_command_moves(tmp_path, monkeypatch, capsys, git_env):  # noqa: F811
    from headrace import cli_cycles
    change = {"src/x.rs": NEW_X, "src/y.rs": "pub struct Y;\n"}
    root = _repository(tmp_path / "p", many_files(6, COMMITS), change)

    def run(*args):
        code, out, _ = cli(root, monkeypatch, capsys, *args, "--format", "json")
        answer = json.loads(out)
        return code, _verdict(answer) if "risk_level" in answer else answer["go_ahead"]
    commands = [("check", ".", "--base", "HEAD"), ("check", "."), ("report", ".")]

    def every():
        return [run(*args) for args in commands] + [cli(root, monkeypatch, capsys, "pre-commit")[0],
                                                    cli(root, monkeypatch, capsys, "pre-commit", "--staged")[0]]
    git(root, "add", "-A")
    named = every()
    monkeypatch.setattr(cli_cycles, "edge_cut", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolution, "edge_cut", lambda *args, **kwargs: None)
    assert named == every()


# ---------- one place ----------

def test_no_module_but_resolution_reads_the_cuts_of_the_edges_itself():
    """No module but resolution names edge_cut_files, EDGES_CUT_NOTE or the two readers of a scan's cuts, _entry_records and
    _cuts_by_file: none takes the records, the files or the sentence of several cuts from there. It does not see a module
    that reads the entries' cuts itself, nor which of resolution's functions an output asks; that each output of
    today gives one note is held by the tests above"""
    package, found = Path(resolution.__file__).resolve().parent, []
    for path in sorted(package.rglob("*.py")):
        named = {node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else node.name
                 for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                 if isinstance(node, (ast.Name, ast.Attribute, ast.alias))}
        if named & {"_entry_records", "_cuts_by_file", "edge_cut_files", "EDGES_CUT_NOTE"}:
            found.append(path.name)
    assert found == ["resolution.py"]


def test_the_preview_of_rust_code_gives_the_lines_of_the_cut_the_check_gives(tmp_path):
    """On a fresh guard: the list is the check's own"""
    root = write(tmp_path / "p", many_files(6))
    preview = guard(root).skipped_checks("src/x.rs", NEW_X)
    checked = guard(root).check_new_code("src/x.rs", NEW_X).skipped_checks

    def cut(lines):
        return sorted(line for line in lines if HEAD in line or "the use tree at line" in line)
    assert cut(preview) == cut(checked) and len(cut(checked)) == 7
