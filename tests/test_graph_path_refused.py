"""A graph file path the file system refuses is answered, never raised (queue row AZL-46).

A name longer than the file system takes (300 characters, or a whole path over the system's path limit), given as the
path of a graph.json, is a path that cannot be used: the command line answers it as every command answers such a
path, `error: cannot access path: <path as given> (<reason>)` and exit code 2, and the API answers it as its
documentation says of a failed read (GraphJsonReader.load returns False with last_error_kind "invalid";
DataSync.import_graph_json returns a failed SyncResult), with the system's reason and no absolute path. A graph file
under a directory that cannot be searched is a graph file that cannot be read, through the command line (visualize
and sync import) and the MCP tools that read a graph. No other command of the command line answers such a name with
"internal error"."""
import errno
import json
import os
import sys

import pytest

from conformance.tool_calls import call
from headrace import DataSync, GraphJsonReader, Headrace, create_visualization_from_graph_json
from headrace.cli import main

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

NAME = "x" * 300
GRAPH = NAME + ".json"
# A path over the system's path limit (1024 bytes on macOS, 4096 on Linux) whose every component the file system takes
LONG_PATH = "/".join(["y" * 100] * 50) + "/g.json"
TOO_LONG = os.strerror(errno.ENAMETOOLONG)
DENIED = os.strerror(errno.EACCES)


def _access(path: str, directory: str) -> str:
    """The command line's line for the same state: every reader of the external graph answers a place that cannot be
    told as a path that cannot be used, exit 2 (IT-3 round 2, the lead's ruling 2 of 2026-12-05; it said _untold after
    `❌` with exit 1, sync status `cannot be examined` with exit 0, sync auto nothing with exit 0)"""
    return f"error: cannot access path: {path} (the directory {directory} cannot be searched ({DENIED}))"


def _untold(path: str, directory: str) -> str:
    """The one sentence of a graph.json whose presence cannot be told, as every reader of graph.json says it at mode 0,
    as a link that leads nowhere and as a link loop alike (IT-1, the lead's ruling (c) of 2026-12-03: one state, one
    answer; graph_json.untold_refusal). Formerly "import failed: <path> (<reason>)" from the import and "graph.json
    cannot be parsed: <reason>" from the other readers, said of this state at mode 0 only"""
    return f"graph.json cannot be read: {path} (the directory {directory} cannot be searched ({DENIED}))"
GOOD = {"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", "target": "b", "relation": "imports"}]}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    for rel, text in {"pyproject.toml": "[project]\nname = 'app'\n", "src/app/__init__.py": "",
                      "src/app/a.py": "def run():\n    return 1\n", ".headrace/external-graph.json": json.dumps(GOOD),
                      "locked/g.json": json.dumps(GOOD)}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def locked(project):
    """The project with a directory that cannot be searched (where the platform and the user allow one)"""
    os.chmod(project / "locked", 0)
    try:
        os.lstat(project / "locked" / "g.json")
    except PermissionError:
        yield project
    else:
        pytest.skip("a directory without permissions can still be searched here")
    finally:
        os.chmod(project / "locked", 0o755)


def cli(project, monkeypatch, capsys, *args):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


GRAPH_READS = [("--source", "graph-json"), ("--source", "graph-json", "--type", "cycles"), ("--type", "edge-types")]


@pytest.mark.parametrize("options", GRAPH_READS, ids=" ".join)
def test_visualize_answers_a_refused_graph_path_as_a_path_that_cannot_be_used(project, monkeypatch, capsys, options):
    for given in (GRAPH, str(project / GRAPH), LONG_PATH):  # the path as given, relative or absolute
        code, out, err = cli(project, monkeypatch, capsys, "visualize", *options, "--graph-json", given)
        assert (code, out, err) == (2, "", f"error: cannot access path: {given} ({TOO_LONG})\n")
    # the form of a missing graph file is as before, also for a long name under a directory that does not exist when
    # the file system's lookup ends at that directory (as it does on macOS)
    code, out, err = cli(project, monkeypatch, capsys, "visualize", *options, "--graph-json", "none.json")
    assert code == 1 and out.splitlines()[0] == "❌ graph.json does not exist: none.json"
    under_missing = f"none/{GRAPH}"
    try:
        os.stat(project / under_missing)
    except OSError as error:
        missing = error.errno == errno.ENOENT
    code, out, err = cli(project, monkeypatch, capsys, "visualize", *options, "--graph-json", under_missing)
    if missing:
        assert code == 1 and out.splitlines()[0] == f"❌ graph.json does not exist: {under_missing}"
    else:
        assert (code, err) == (2, f"error: cannot access path: {under_missing} ({TOO_LONG})\n")


def test_the_reader_fails_as_its_documentation_says(project):
    reader = GraphJsonReader(str(project))
    assert reader.load() and sorted(reader.nodes) == ["a", "b"]
    for given in (GRAPH, str(project / GRAPH)):
        assert reader.load(given) is False
        assert (reader.last_error_kind, reader.last_error) == ("invalid", TOO_LONG)  # the reason, no path
        assert sorted(reader.nodes) == ["a", "b"]  # what was loaded stays
        assert create_visualization_from_graph_json(str(project), given) is None
    assert reader.load("none.json") is False and reader.last_error_kind == "not_found"


def test_the_import_fails_with_the_path_and_the_reason(project):
    sync = DataSync(str(project))
    for given in (GRAPH, str(project / GRAPH)):
        scan, result = sync.import_graph_json(given)
        assert scan is None and result.success is False
        # inside the project the path is shown relative to it, as in every message of the import
        assert result.message == f"import failed: {GRAPH} ({TOO_LONG})"
    scan, result = sync.import_graph_json("none.json")
    assert scan is None and result.message == "file does not exist: none.json"


def test_no_log_line_of_the_failed_read_holds_the_absolute_path(project, capsys):
    GraphJsonReader(str(project)).load(str(project / GRAPH))
    DataSync(str(project)).import_graph_json(str(project / GRAPH))
    err = capsys.readouterr().err
    assert str(project) not in err and str(project.resolve()) not in err, err


@POSIX_MODES
def test_a_graph_file_under_a_directory_that_cannot_be_searched_is_a_file_that_cannot_be_read(locked, monkeypatch,
                                                                                               capsys):
    reader = GraphJsonReader(str(locked))
    assert reader.load("locked/g.json") is False
    assert (reader.last_error_kind, reader.last_error) == ("invalid", _untold("locked/g.json", "locked"))
    scan, result = DataSync(str(locked)).import_graph_json("locked/g.json")
    assert scan is None and result.message == _untold("locked/g.json", "locked")
    code, out, err = cli(locked, monkeypatch, capsys, "visualize", "--source", "graph-json", "--graph-json",
                         "locked/g.json")
    assert (code, out) == (2, "") and err.splitlines()[-1] == _access("locked/g.json", "locked"), out + err


@POSIX_MODES
def test_sync_import_and_the_graph_tools_answer_a_graph_under_a_directory_that_cannot_be_searched(locked, monkeypatch,
                                                                                                  capsys):
    """Where these raised an error holding the absolute path (main), they answer a graph file that cannot be read: the
    default of earlier versions, the only default file, under a directory that cannot be searched is refused by name,
    as on the base, not reported as the new default missing (review F1). Mutant: default_graph_json taking a place
    it cannot examine as absent"""
    (locked / ".headrace" / "external-graph.json").unlink()
    (locked / "graphify-out").mkdir()
    (locked / "graphify-out" / "graph.json").write_text(json.dumps(GOOD), encoding="utf-8")
    os.chmod(locked / "graphify-out", 0)
    try:
        for argv in (("sync", "import"), ("sync", "status")):  # the place cannot be told: never "does not exist" (G1)
            code, out, err = cli(locked, monkeypatch, capsys, *argv)
            assert (code, out) == (2, "") and err.splitlines()[-1] == _access("graphify-out/graph.json",
                                                                              "graphify-out"), out + err
        guard = Headrace(str(locked))
        response, escaped = call(guard, "sync_status", {})
        status = json.loads(response["result"]["content"][0]["text"])
        # a status that cannot tell gives its error form, as the command exits 2 (IT-3 round 3, L-b: it gave the keys
        # with graph_json_error and needs_sync)
        assert response["result"]["isError"] is True and status == {
            "error": _access("graphify-out/graph.json", "graphify-out")[len("error: "):]}, status
        for shown in ("graphify-out/graph.json", "locked/g.json"):
            arguments = {} if shown.startswith("graphify-out") else {"graph_json_path": shown}
            for tool in ("sync_import", "graph_json_visualize", "graph_json_cycles", "graph_json_edge_types"):
                response, escaped = call(guard, tool, arguments)
                assert escaped is None, (tool, escaped)
                answer = json.loads(response["result"]["content"][0]["text"])
                said = _untold(shown, shown.split("/")[0])
                if tool == "sync_import":
                    assert answer["success"] is False and answer["error"] == said
                else:
                    assert answer == {"error": said, "path": shown}, tool
    finally:
        os.chmod(locked / "graphify-out", 0o755)


@POSIX_MODES
def test_sync_auto_under_a_default_of_earlier_versions_that_cannot_be_examined(locked, monkeypatch, capsys):
    """The two repairs of sync auto (review G2): with only the old default, under a directory that cannot be searched,
    auto no longer raises (the base's PermissionError) and exports, saying nothing of a file nobody can see is newer;
    with force it reads the place and reports the refusal by name, never skipping it. Mutants: the probe without
    _probed (the base's crash), and a refused place taken as absent (bool(_probed(...)), force skips the refusal)"""
    (locked / ".headrace" / "external-graph.json").unlink()
    (locked / "graphify-out").mkdir()
    (locked / "graphify-out" / "graph.json").write_text(json.dumps(GOOD), encoding="utf-8")
    os.chmod(locked / "graphify-out", 0)
    refused = _untold("graphify-out/graph.json", "graphify-out")
    try:
        scan = Headrace(str(locked)).scan_project()
        result = DataSync(str(locked)).auto(scan)
        assert result.success and result.message == "exported to .headrace/graph.json", result
        assert "external_error" not in result.details and "external" not in result.details
        forced = DataSync(str(locked)).auto(scan, force=True)
        assert forced.details.get("external_error") == refused, forced
        assert forced.message == f"{refused}; exported to .headrace/graph.json", forced
        # the command line and the MCP tool ask the place first and stop (IT-3 round 2, the lead's ruling 2)
        code, out, err = cli(locked, monkeypatch, capsys, "sync", "auto")
        assert (code, out) == (2, "") and err.splitlines()[-1] == _access("graphify-out/graph.json", "graphify-out")
        response, escaped = call(Headrace(str(locked)), "sync_auto", {"force": True})
        assert escaped is None, escaped
        answer = json.loads(response["result"]["content"][0]["text"])
        assert answer["error"] == _access("graphify-out/graph.json", "graphify-out")[len("error: "):], answer
    finally:
        os.chmod(locked / "graphify-out", 0o755)


@POSIX_MODES
@pytest.mark.parametrize("old", [False, True])
def test_the_new_default_in_a_headrace_directory_that_cannot_be_searched_is_refused_by_name(locked, monkeypatch, capsys,
                                                                                         old):
    """.headrace listable but not searchable (0o644): the command line refuses the new default by name, also when the
    old file exists (the new one may be there unseen). Mutant: default_graph_json taking a place it cannot examine as
    absent"""
    if old:
        (locked / "graphify-out").mkdir()
        (locked / "graphify-out" / "graph.json").write_text(json.dumps(GOOD), encoding="utf-8")
    os.chmod(locked / ".headrace", 0o644)
    try:
        for argv in (("sync", "import"), ("visualize", "--source", "graph-json", "--type", "cycles")):
            code, out, err = cli(locked, monkeypatch, capsys, *argv)
            assert (code, out) == (2, "") and err.splitlines()[-1] == _access(".headrace/external-graph.json",
                                                                              ".headrace"), out + err
    finally:
        os.chmod(locked / ".headrace", 0o755)


# Every command that takes a path, with the refused name in each place a path goes (the list of the queue row)
COMMANDS = [
    ("visualize", "--graph-json", GRAPH), ("visualize", "--source", "graph-json", "--graph-json", GRAPH),
    ("visualize", "--type", "edge-types", "--graph-json", GRAPH), ("visualize", NAME),
    ("visualize", "-o", NAME + ".md"),
    ("check", NAME), ("check", f"src/{NAME}.py"), ("check", "--config", NAME + ".yaml"),
    ("report", NAME), ("report", "-o", NAME + ".md"),
    ("sync", "import", "--path", NAME), ("sync", "export", "--path", NAME), ("sync", "status", "--path", NAME),
    ("sync", "auto", "--path", NAME),
    ("baseline", NAME), ("baseline", "--force", "--only", NAME + ".py"),
    ("init", NAME), ("rules", "check", NAME), ("rules", "check", "--config", NAME + ".yaml"),
    ("hooks", "status", "--path", NAME), ("hooks", "install", "--path", NAME), ("trend", NAME), ("benchmark", NAME),
]


@pytest.mark.parametrize("command", COMMANDS, ids=lambda command: " ".join(command).replace(NAME, "N"))
def test_no_command_answers_a_refused_name_with_an_internal_error(project, monkeypatch, capsys, command):
    code, out, err = cli(project, monkeypatch, capsys, *command)
    assert "internal error" not in out + err and "Traceback" not in out + err, (code, out, err)
    assert code in (0, 1, 2)
    assert str(project.resolve()) not in err and str(project) not in err, err
