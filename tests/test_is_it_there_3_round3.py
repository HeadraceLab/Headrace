"""IT-3, round 3 (the second look at the branch, is-it-there-3-review-2.md, and the lead's rulings on it): the place of
the external graph is read by one function for the command line and for the MCP tools (H-b), `.headrace` as a link that
leads nowhere is "not there" for every reader and a refusal of its own for the writers (M-a), and the small points
L-a, L-b and L-e. Built from the look's grid (its probes in reports/is-it-there-3-review-2-probes/grid.py)."""
import contextlib
import json
import os
import stat
import subprocess
import sys

import pytest

from conformance.tool_calls import call
from test_is_it_there_3 import run

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

GRAPH = json.dumps({"directed": True, "multigraph": False, "graph": {}, "nodes": [{"id": "a"}, {"id": "b"}],
                    "links": [{"source": "a", "target": "b", "relation": "imports"}]})
NEWS = ("noheadrace", "empty", "present", "headrace-dead", "headrace-loop", "headrace-onway-dead", "headrace-mode0",
        "file-dead", "file-loop", "file-live")
OLDS = ("absent", "present", "dir-dead", "dir-loop", "dir-mode0", "file-dead", "file-loop")
CLI_READERS = {"sync import": ("sync", "import", "--path", "."), "visualize": ("visualize", ".", "--source", "graph-json"),
               "edge types": ("visualize", ".", "--type", "edge-types"),
               "visualize absolute": ("visualize", "{root}", "--source", "graph-json")}
MCP_READERS = ("sync_import", "graph_json_visualize", "graph_json_cycles", "graph_json_edge_types")


def _new(state: str) -> None:
    if state == "noheadrace":
        return
    if state == "headrace-dead":
        os.symlink("nowhere", ".headrace")
        return
    if state == "headrace-loop":
        os.symlink(".headrace", ".headrace")
        return
    if state == "headrace-onway-dead":
        os.symlink("lx/inner", ".headrace")
        os.symlink("nowhere", "lx")
        return
    os.mkdir(".headrace")
    if state == "present":
        with open(".headrace/external-graph.json", "w", encoding="utf-8") as handle:
            handle.write(GRAPH)
    elif state == "file-dead":
        os.symlink("nowhere", ".headrace/external-graph.json")
    elif state == "file-loop":
        os.symlink("external-graph.json", ".headrace/external-graph.json")
    elif state == "file-live":
        with open("g.json", "w", encoding="utf-8") as handle:
            handle.write(GRAPH)
        os.symlink("../g.json", ".headrace/external-graph.json")


def _old(state: str) -> None:
    if state == "absent":
        return
    if state == "dir-dead":
        os.symlink("nowhere-go", "graphify-out")
        return
    if state == "dir-loop":
        os.symlink("graphify-out", "graphify-out")
        return
    os.mkdir("graphify-out")
    if state in ("present", "dir-mode0"):
        with open("graphify-out/graph.json", "w", encoding="utf-8") as handle:
            handle.write(GRAPH)
    elif state == "file-dead":
        os.symlink("nowhere", "graphify-out/graph.json")
    elif state == "file-loop":
        os.symlink("graph.json", "graphify-out/graph.json")


@contextlib.contextmanager
def _state(root, new: str, old: str):
    """The project in the state (new default x old default), the current directory, modes given back after"""
    root.mkdir()
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("import b\n\n\ndef f():\n    return 1\n", encoding="utf-8")
    (root / "src" / "b.py").write_text("def g():\n    return 2\n", encoding="utf-8")
    saved = os.getcwd()
    os.chdir(root)
    locked = [name for name, wanted in ((".headrace", new == "headrace-mode0"), ("graphify-out", old == "dir-mode0"))
              if wanted]
    try:
        _new(new)
        _old(old)
        for name in locked:
            os.chmod(name, 0)
        if locked:
            try:
                os.stat(os.path.join(locked[0], "x"))
            except PermissionError:
                pass
            except OSError:
                pytest.skip("the mode does not stop a search here (a root user)")
        yield
    finally:
        for name in locked:
            os.chmod(name, stat.S_IRWXU)
        os.chdir(saved)


def _cli_kind(code, out: str, err: str) -> str:
    """The kind of a command's answer: UNTOLD, LINK (Headrace's own directory a link that leads nowhere, named: main's
    answer), ABSENT, OLD (the old default read), READ, or the answer itself"""
    if code == 1 and "cannot be read: " in out and "is a symbolic link that leads nowhere" in out:
        return "LINK"
    if code == 2 and "cannot access path: " in err:
        return "UNTOLD"
    if code == 1 and "does not exist" in out:
        return "ABSENT"
    if code == 0:
        return "OLD" if "is read until the next tag" in err else "READ"
    return f"{code}: {out.strip()[-160:]} {err.strip()[-160:]}"


def _tool_kind(response) -> str:
    """The kind of a tool's answer, as _cli_kind"""
    result = response["result"]
    answer = json.loads(result["content"][0]["text"])
    error = answer.get("error") if isinstance(answer, dict) else None
    if result.get("isError") or error:
        error = str(error)
        if "cannot be read: " in error and "is a symbolic link that leads nowhere" in error:
            return "LINK"
        if "cannot access path: " in error or ("cannot be read: " in error and (
                "cannot be searched" in error or "too long" in error)):
            return "UNTOLD"
        if "does not exist" in error:
            return "ABSENT"
        return f"error: {error[:200]}"
    return "OLD" if "is read until the next tag" in str(answer.get("path_note")) else "READ"


@pytest.mark.parametrize("old", OLDS)
@pytest.mark.parametrize("new", NEWS)
def test_the_command_line_and_the_mcp_tools_read_the_default_place_alike(tmp_path, new, old):
    """The look's H-b: the MCP tools sent their DEFAULT graph through the check of a GIVEN path, so with `.headrace` a
    link that leads nowhere (15 states) or `.headrace/external-graph.json` a loop (5) the command line said "does not
    exist" and the tools "cannot be read" or "path cannot be resolved". The default place is read by one function for
    both (the lead's ruling): in every state of the grid (the new default's ten x the old default's seven) the four
    command-line readers and the four tools of the same names give one kind of answer, each in its own form. The
    status column (the last look's M-1): `sync status` and the tool `sync_status` refuse alike, naming the same place
    with the same sentence (main's order: `.headrace` first), or both answer"""
    from headrace import Headrace
    root = tmp_path / "proj"
    with _state(root, new, old):
        kinds = {name: _cli_kind(*run(*(part.format(root=str(root)) for part in argv)))
                 for name, argv in CLI_READERS.items()}
        status = run("sync", "status", "--path", ".")
        guard = Headrace(".")
        kinds.update({f"mcp {tool}": _tool_kind(call(guard, tool, {})[0]) for tool in MCP_READERS})
        tool_status = call(guard, "sync_status", {})[0]["result"]
    assert len(set(kinds.values())) == 1, kinds
    told = json.loads(tool_status["content"][0]["text"])
    if status[0] == 2:
        assert tool_status.get("isError") is True, (status, told)
        assert status[2].strip().splitlines()[-1] == f"error: {told['error']}", (status, told)
    else:
        assert status[0] == 0 and not tool_status.get("isError"), (status, told)


# --- M-a, as the lead corrected it: `.headrace` ITSELF a link that leads nowhere, a loop or a link to a dead link is
# Headrace's own directory that cannot be read (the invariant of 2026-11-30: "cannot tell" is the state "cannot be
# loaded", naming the directory); every reader answers as main does ---

HEADRACE_LINKS = {"headrace-dead": ".headrace", "headrace-loop": ".headrace", "headrace-onway-dead": ".headrace"}
STATE = "the directory {} is a symbolic link that leads nowhere ("


@pytest.mark.parametrize("new", sorted(HEADRACE_LINKS))
def test_every_reader_names_headrace_itself_that_leads_nowhere_as_main_does(tmp_path, new):
    """The lead's correction of round 3's M-a: with `.headrace` itself a link that leads nowhere (or in a loop, or to a
    link that leads nowhere) and no default of earlier versions, each reader gives main's sentence, naming the
    directory and its state, with main's exit code: sync status `error: .headrace/graph.json cannot be read: <state>`
    (exit 2), sync import and visualize in its forms `❌ graph.json cannot be read: .headrace/external-graph.json
    (<state>)` (exit 1), the MCP tools sync_status, sync_import and graph_json_* the same sentences as their errors;
    the writers refuse with the export's sentence (exit 2). Round 3 had made the readers say "does not exist" and
    sync status exit 0"""
    from headrace import Headrace
    state = STATE.format(HEADRACE_LINKS[new])
    with _state(tmp_path / "proj", new, "absent"):
        answers = {name: run(*(part.format(root=str(tmp_path / "proj")) for part in argv))
                   for name, argv in {**CLI_READERS, "sync status": ("sync", "status", "--path", ".")}.items()}
        writes = [run(*argv) for argv in (("sync", "export", "--path", "."), ("sync", "auto", "--path", "."))]
        guard = Headrace(".")
        tools = {tool: json.loads(call(guard, tool, {})[0]["result"]["content"][0]["text"])["error"]
                 for tool in ("sync_status",) + MCP_READERS}
    code, out, err = answers.pop("sync status")
    assert (code, out) == (2, "") and err.strip().startswith(f"error: .headrace/graph.json cannot be read: {state}"), err
    for name, (code, out, err) in answers.items():
        assert code == 1 and out.startswith(f"❌ graph.json cannot be read: .headrace/external-graph.json ({state}"), (
            name, code, out, err)
    assert tools.pop("sync_status").startswith(f".headrace/graph.json cannot be read: {state}"), tools
    for tool, error in tools.items():
        assert error.startswith(f"graph.json cannot be read: .headrace/external-graph.json ({state}"), (tool, error)
    for code, out, err in writes:
        assert code == 2 and f"export failed: .headrace/graph.json ({state}" in out, _plain(out + err)


def _plain(text: str) -> str:
    return text.replace("\n", " | ")


# --- L-b: MCP sync_status where the external graph's place cannot be told ---

def test_the_mcp_status_of_a_graph_place_that_cannot_be_told_is_its_error(tmp_path):
    """The look's L-b: with `graphify-out` at mode 0 and no new default, MCP sync_status said needs_sync true (main:
    false). A state that cannot be told is neither: the tool gives its error form, as the command exits 2"""
    from headrace import Headrace
    with _state(tmp_path / "proj", "empty", "dir-mode0"):
        response, _ = call(Headrace("."), "sync_status", {})  # the tool raises the state, the server answers it
    assert response["result"]["isError"] is True, response
    assert json.loads(response["result"]["content"][0]["text"])["error"] == (
        f"cannot access path: graphify-out/graph.json (the directory graphify-out cannot be searched "
        f"({os.strerror(13)}))"), response


# --- L-a and L-e: the commit cycle step's base and index sides ---

GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
       "GIT_CONFIG_NOSYSTEM": "1"}


def _git(top, *argv, home):
    subprocess.run(["git", "-C", str(top), *argv], check=True, capture_output=True,
                   env={**os.environ, **GIT, "HOME": str(home)})


def _cycle(project) -> None:
    project.mkdir(parents=True)
    (project / "a.py").write_text("import b\n", encoding="utf-8")
    (project / "b.py").write_text("import a\n", encoding="utf-8")
    (project / "pyproject.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")


def test_a_base_where_a_directory_on_the_way_to_the_project_led_nowhere_holds_no_project(tmp_path, monkeypatch):
    """The look's L-a (its mutant s-3): the project is pkg/proj and, in the base revision, `pkg` is a link that leads
    nowhere. Nothing can be behind it, so the base holds no project there: the answer of a base without the project
    (exit 1, the cycle found as new), never a temporary path"""
    top = tmp_path / "T"
    top.mkdir()
    _git(top, "init", "-q", home=tmp_path)
    (top / "x.txt").write_text("x\n", encoding="utf-8")
    os.symlink("nowhere", top / "pkg")
    _git(top, "add", "-A", home=tmp_path)
    _git(top, "commit", "-qm", "A", home=tmp_path)
    os.unlink(top / "pkg")
    _cycle(top / "pkg" / "proj")
    _git(top, "add", "-A", home=tmp_path)
    _git(top, "commit", "-qm", "B", home=tmp_path)
    (top / "pkg" / "proj" / ".gitignore").write_text("*.log\n", encoding="utf-8")
    _git(top, "add", "-A", home=tmp_path)
    _git(top, "commit", "-qm", "C", home=tmp_path)
    monkeypatch.chdir(top / "pkg" / "proj")
    code, out, err = run("check", ".", "--base", "HEAD~2")
    assert code == 1 and "headrace-cycles-" not in out + err and "did not run" not in err, (code, out, err)
    assert "cycle" in out.lower() and "a.py" in out, out


def test_the_index_side_that_cannot_be_told_names_the_index(tmp_path, monkeypatch):
    """The look's L-e. pre-commit reads from the repository's top (cli_commands._pre_commit), so the index side's place
    is the extraction itself and the sentence was `cannot access path: : (...)`. Hand-fed: the index side's place is
    the top of Headrace's own extraction, which no repository state makes a link or unreadable (the base side's place
    lies below it and is reached by a real state, test_is_it_there_3_review.py); pre-commit --staged with an untracked
    build file, so the index is extracted, stops with exit 2 and names the index as a person reads it"""
    from headrace import cli_cycles
    from headrace.unsearchable import CANNOT_TELL, Presence
    top = tmp_path / "T"
    top.mkdir()
    (top / "a.js").write_text("const b = require('./b');\nmodule.exports = 1;\n", encoding="utf-8")
    (top / "b.js").write_text("const a = require('./a');\nmodule.exports = 2;\n", encoding="utf-8")
    (top / "package.json").write_text('{"name": "p"}\n', encoding="utf-8")
    _git(top, "init", "-q", home=tmp_path)
    _git(top, "add", "-A", home=tmp_path)
    _git(top, "commit", "-qm", "A", home=tmp_path)
    (top / "a.js").write_text("const b = require('./b');\nmodule.exports = 3;\n", encoding="utf-8")
    _git(top, "add", "-A", home=tmp_path)
    (top / "tsconfig.json").write_text("{}\n", encoding="utf-8")  # an untracked build file: the index is extracted
    real = cli_cycles.presence

    def untold(path, base=None, follow=False):
        if str(path).endswith(os.sep + "index"):
            return Presence(CANNOT_TELL, "the directory . cannot be searched (Permission denied)", True)
        return real(path, base, follow)
    monkeypatch.setattr(cli_cycles, "presence", untold)
    monkeypatch.chdir(top)
    code, out, err = run("pre-commit", "--staged")
    assert code == 2, (code, out, err)
    assert err.strip().splitlines()[-1] == ("error: cannot access path: . in the index (the directory . cannot be "
                                            "searched (Permission denied))"), err


def test_a_graph_place_that_stops_being_told_is_said_by_the_refresh_with_no_source_change(tmp_path):
    """The look's L-b and mutant s-1: whether the external graph is newer cannot be told, so the refresh after a tool
    call asks the sync, which says why it fails (a failed sync_result with the sentence), even with no source change;
    neither "needs a sync" nor "up to date" is told by the status, which gives its error"""
    from headrace import Headrace
    with _state(tmp_path / "proj", "empty", "absent"):
        os.mkdir("graphify-out")
        with open("graphify-out/graph.json", "w", encoding="utf-8") as handle:
            handle.write(GRAPH)
        guard = Headrace(".")
        guard.scan_project()
        guard.post_call_sensing_and_sync()  # the first refresh: what the scan found is synced
        os.chmod("graphify-out", 0)
        try:
            refreshed = guard.post_call_sensing_and_sync()
        finally:
            os.chmod("graphify-out", stat.S_IRWXU)
    assert refreshed["changes_detected"] is False, refreshed
    assert refreshed["sync_result"] is not None and refreshed["sync_result"]["success"] is False, refreshed
    assert refreshed["sync_result"]["message"].startswith("cannot access path: graphify-out/graph.json ("), refreshed
