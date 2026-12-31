"""The whole of a cut of the dependency edges, in a key of its own for a program (ledger row N-258, its first step: the
key is added before the note is bounded; the designer's letter 22 (c) of 2026-12-22: "and the whole value is kept for
programs in a key of its own, added first, in the CLI JSON and SARIF only", and his answer 10 (c) of 2026-12-20: bounding
a contract a program reads "cuts the data the program came for").

The key holds the CUTS and not only the paths (his letter 7 of 2026-12-24): files, "every cut file, including cuts with no
record of their own, such as a Rust glob search", and records, "one per recorded cut, with file, line, rule and limit", and
nothing else. One file with 50 cut use trees gives 50 records.
It has one form in every output that has it: report --format json, Headrace.edge_cut of the Python API, the graph object
of the dependency graph's JSON and of an exported graph.json, a snapshot of the size trend. A record that counts cuts, in one file or in
several, has files in the command line's JSON and SARIF; no MCP answer has either."""
import json
import os

import pytest

from _cut_edges import (CARGO, COMMITS, LONG_USE, as_json, cli, guard, link_outside, many_files, names, objects,
                        one_file, tool, write)
from headrace.result_notes import Cut

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)

RECORD_KEYS = ["cause", "rule", "words", "consequence", "checks", "file", "source", "covers", "at", "limit", "measure",
               "note"]


# ---------- the record ----------

def test_the_whole_list_of_a_record_is_a_field_no_scan_entry_keeps():
    """files, the last field, empty by default. A scan entry keeps the eleven fields it kept, and a record that counts files is never put on one"""
    record = Cut(cause="budget", rule="r", words="w", files=["b.rs", "a.rs"])
    assert record.files == ("b.rs", "a.rs") and hash(record) == hash(record._replace(files=("b.rs", "a.rs")))
    plain = Cut(cause="budget", rule="r", words="w", checks=("size",), file="a.rs", at=3)
    assert plain.files == () and len(plain.as_entry()) == 11
    assert Cut.from_entry(json.loads(json.dumps(plain.as_entry()))) == plain
    with pytest.raises(ValueError, match="files"):
        record.as_entry()


def test_an_answer_gives_the_files_of_a_record_last_and_only_when_it_has_some():
    from headrace.core_result_json import skip
    counted = Cut(cause="budget", rule="r", words="w", files=("a.rs", "b.rs"))
    assert list(skip(counted)) == RECORD_KEYS + ["files"] and skip(counted)["files"] == ["a.rs", "b.rs"]
    assert list(skip(counted._replace(files=()))) == RECORD_KEYS


# ---------- the key: resolution.edge_cut_value, report --format json ----------

def _whole(root):
    """The value of the key edges_cut for the project at root"""
    from headrace.resolution import edge_cut_value
    found = guard(root)
    return edge_cut_value(found.project_map, found.project_path)


def test_the_key_of_whole_edges_is_absent(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", many_files(0))
    assert _whole(root) is None
    assert "edges_cut" not in as_json(root, monkeypatch, capsys, "report", ".")


@pytest.mark.parametrize("count", [1, 5, 6, 50])
def test_the_key_names_every_file_and_keeps_every_record(tmp_path, count):
    found = _whole(write(tmp_path / "p", many_files(count)))
    assert found["files"] == names(count)
    assert found["records"] == [{"file": name, "line": 1, "rule": "rust use trees", "limit": 20000}
                                for name in names(count)]
    assert all(list(record) == ["file", "line", "rule", "limit"] for record in found["records"])
    assert list(found) == RECORD_KEYS + ["files", "records"]
    assert (found["rule"], found["cause"], found["limit"]) == ("rust use trees", "budget", 20000)


def test_one_file_with_fifty_cut_trees_keeps_fifty_records_with_their_lines(tmp_path):
    """The designer's own example (his word of 2026-12-23 on this row): the paths alone would lose 49 of the 50 cuts"""
    found = _whole(write(tmp_path / "p", one_file(50)))
    assert found["files"] == ["src/a.rs"]
    assert [(record["file"], record["line"]) for record in found["records"]] == [("src/a.rs", line)
                                                                                for line in range(1, 51)]


def test_a_cut_glob_search_has_its_files_and_no_record_of_the_scan(tmp_path, monkeypatch):
    """The scan keeps no record of a search through Rust glob uses: its files stand in files, all of them"""
    from headrace import resolution, rust_globs
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: frozenset(names(7)))
    found = _whole(write(tmp_path / "p", many_files(0)))
    assert found["files"] == names(7) and found["records"] == []
    assert (found["rule"], found["limit"]) == ("rust glob search", rust_globs.GLOB_SEARCH_BUDGET)


@pytest.mark.skipif(os.name == "nt", reason="symbolic links of POSIX")
def test_the_key_of_cuts_of_several_kinds_names_no_one_limit(tmp_path):
    """A use tree, a long statement and a link not read: each record says its own rule and limit"""
    files = {"Cargo.toml": CARGO, "src/lib.rs": "pub fn f() {}\n", "src/long.rs": LONG_USE,
             "src/t.rs": many_files(1)["src/m0.rs"]}
    found = _whole(link_outside(write(tmp_path / "p", files)))
    assert found["files"] == ["src/away.rs", "src/long.rs", "src/t.rs"]
    assert {(record["file"], record["line"], record["rule"], record["limit"]) for record in found["records"]} == {
        ("src/away.rs", None, "source", None), ("src/long.rs", 1, "rust statements", 20000),
        ("src/t.rs", 1, "rust use trees", 20000)}
    assert (found["cause"], found["rule"], found["limit"]) == ("budget", "dependency edges", None)


@pytest.mark.parametrize("target", [".", "src/x.rs"])
def test_the_report_gives_the_key_last(tmp_path, monkeypatch, capsys, target):
    root = write(tmp_path / "p", many_files(50))
    answer = as_json(root, monkeypatch, capsys, "report", target)
    assert list(answer)[-1] == "edges_cut" and answer["edges_cut"] == _whole(root)
    assert len(answer["edges_cut"]["files"]) == len(answer["edges_cut"]["records"]) == 50


def test_the_python_api_gives_the_same_object(tmp_path):
    """The designer's letter 7 of 2026-12-24: "let this one letter speak for the Python API too" """
    root = write(tmp_path / "p", many_files(50))
    assert guard(root).edge_cut == _whole(root) and len(guard(root).edge_cut["records"]) == 50
    assert guard(write(tmp_path / "whole", many_files(0))).edge_cut is None


def test_the_graph_object_of_the_dependency_graph_has_the_key_beside_its_notes(tmp_path):
    from headrace.dep_graph import visualize_project_deps

    def graph(root):
        return json.loads(visualize_project_deps(str(root), "json", language="rust", gitignore=None))["graph"]
    root = write(tmp_path / "p", many_files(6))
    assert graph(root)["edges_cut"] == _whole(root) and graph(root)["notes"]
    assert "edges_cut" not in graph(write(tmp_path / "whole", many_files(0)))


# ---------- the files of the record of a cut of several files, in a check's result ----------

COUNTED = Cut(cause="budget", rule="rust glob search", words="50 files are cut", checks=("dependency_cycle",),
              limit=1000, files=tuple(names(50)))


@pytest.fixture
def counted(tmp_path, monkeypatch):
    """A project whose every check hands a record that counts 50 files, as the cycle step does"""
    from headrace.core import CoreChecker
    from headrace.result_notes import cut
    original = CoreChecker._run_checkers

    def run(self, *args, **kwargs):
        cut(COUNTED)
        return original(self, *args, **kwargs)
    monkeypatch.setattr(CoreChecker, "_run_checkers", run)
    return write(tmp_path / "p", many_files(0))


def _of(records):
    [found] = [record for record in records if record["words"] == COUNTED.words]
    return found


def test_the_command_line_s_json_and_sarif_give_every_file(counted, monkeypatch, capsys):
    answer = as_json(counted, monkeypatch, capsys, "check", "src/x.rs")
    assert _of(answer["skips"])["files"] == names(50)
    log = json.loads(cli(counted, monkeypatch, capsys, "check", "src/x.rs", "--format", "sarif")[1])
    [said] = [item for item in log["runs"][0]["invocations"][0]["toolExecutionNotifications"]
              if item["message"]["text"] == COUNTED.note()]
    assert said["properties"]["files"] == names(50)


@pytest.mark.parametrize("name, arguments", [
    ("check_file", {"file_path": "src/x.rs"}),
    ("check_new_code", {"file_path": "src/x.rs", "code": "pub struct X;\n"}),
    ("pre_flight_check", {"file_path": "src/x.rs", "code": "pub struct X;\n"}),
    ("enforcement_check", {"file_path": "src/x.rs", "content": "pub struct X;\n"}),
    ("safe_write", {"file_path": "src/x.rs", "content": "pub struct X;\n"}),
    ("check_project", {}), ("check_project", {"detail": "full"}),
])
def test_no_mcp_answer_gives_the_files_of_a_record(counted, name, arguments):
    """An agent reads the bounded sentence (the designer's letter 22 (c) names the command line's JSON and SARIF for the key); the record
    itself is there, with every other key"""
    answer = tool(guard(counted), name, **arguments)
    given = [item for item in objects(answer) if item.get("words") == COUNTED.words]
    assert given and all(list(item) == RECORD_KEYS for item in given)


@pytest.mark.parametrize("name", ["suggest_refactoring", "analyze_architecture", "dependency_report",
                                  "visualize_dependencies", "visualize_cycles", "generate_rules", "scan_trend"])
def test_no_mcp_answer_has_the_key_of_the_cut_edges(tmp_path, name):
    found = guard(write(tmp_path / "p", many_files(6)))
    assert found.project_map  # the first scan records the snapshot scan_trend shows
    answer = tool(found, name)
    assert "error" not in answer and len(answer) > 1, answer  # an answer, not a refusal
    assert not [item for item in objects(answer) if "edges_cut" in item]


def test_the_tables_of_the_result_name_the_two_keys():
    """Own keys of the command line's answers, no field of the result every entry point owes: so the schemas of the MCP
    tools do not declare them (tools/list does not move)"""
    from headrace.core_result_fields import BY_PATH, OWN_KEYS
    assert OWN_KEYS["edges_cut"].entries == ("cli.report.json",)
    assert OWN_KEYS["skips[].files"].kind == "list of str"
    assert not [entry for key in ("edges_cut", "skips[].files") for entry in OWN_KEYS[key].entries
                if entry.startswith("mcp.")]
    assert "skips[].files" not in BY_PATH


def test_a_directory_s_check_with_a_revision_keeps_the_files_in_each_record(tmp_path, monkeypatch, capsys, git_env):  # noqa: F811
    """check --base: the record of a glob search cut for seven importers stands on each result whose cycle step ran, and
    names the sixth and the seventh file in files, which no key of the answer named before"""
    from headrace import resolution
    root = write(tmp_path / "p", many_files(0, COMMITS))
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    (root / "src" / "x.rs").write_text("pub struct X;\n", encoding="utf-8")
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: frozenset(names(7)))
    answer = as_json(root, monkeypatch, capsys, "check", ".", "--base", "HEAD")
    [record] = [item for item in answer["skips"] if item["rule"] == "rust glob search"]
    assert record["files"] == names(7)
