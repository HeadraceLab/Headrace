"""The floor and second_opinion.protect are asked before anything else decides, by every tool of the server and every
public API method that writes a file under the project (the lead's invariant 3, on the review's M3 and L2, and on the
second look's M1): one function says whether a path is closed for the session, asked with the path the writer will
write, whether the call gives it (output_path) or it is fixed (.headrace/graph.json). The tests walk the server's tool
table (every tool that writes a file, every path argument, and the call without one) and the public methods of the
API's sync classes, not a hand list: a writer the walk does not reach fails. Headrace's own cache under .headrace/cache/ is
no output: the checks go on while a glob matches it.

No provider runs here; the git commands are the tests' own, on their own temporary repositories."""
import inspect
import os
import subprocess
import sys

import pytest
import yaml

from _mcp_client import close_all
from _nested_session import Session
from conformance.entry_calls import tool
from headrace import Headrace
from headrace.guard_sync import _HeadraceSync
from headrace.mcp_closed_writes import written_paths
from headrace.sync import SyncManager
from headrace.tools.argument_kinds import A_FILE, PATH_KINDS
from headrace.tools.argument_rows import ROWS as ARGUMENT_ROWS, TOOLS

PY = sys.executable
GOOD = "def good_value():\n    return 2\n"
CLOSED = {"tools": "tools/x.py", ".headrace": ".headrace/judge/x.json"}  # one closed target for each kind of writer


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def _project(root, command, protect):
    (root / "tools").mkdir(parents=True, exist_ok=True)
    (root / "tools" / "review.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    rules = {"second_opinion": {"name": "reviewer", "command": command, "protect": protect}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return root


def _writers():
    """(tool, argument or None) of every tool the table says writes a file: each path argument, and the call that gives
    none (the tool then writes its fixed file)"""
    found = []
    for row in TOOLS:
        if row.writes == A_FILE:
            arguments = [item.name for item in ARGUMENT_ROWS if item.tool == row.name and item.kind in PATH_KINDS]
            found += [(row.name, name) for name in arguments] + [(row.name, None)]
    return sorted(found, key=str)


def test_the_walk_reaches_every_writer_of_the_table_with_the_path_it_writes():
    assert {name for name, _ in _writers()} == {row.name for row in TOOLS if row.writes == A_FILE}
    for name, argument in _writers():
        given = {argument: ".headrace/judge/x.json"} if argument else {}
        assert written_paths(name, given), (name, argument)


def _closing(root, wrong):
    return _project(root, [PY, "-m", "tools.review"], 5 if wrong else ["tools/**", ".headrace/**"])


@pytest.mark.parametrize("wrong", [False, True])
@pytest.mark.parametrize("name, argument", _writers())
def test_every_writer_of_the_table_is_refused_on_a_closed_path(tmp_path, name, argument, wrong):
    root = _closing(tmp_path / "p", wrong)
    if name == "safe_write" and argument is None:
        return  # its path is required: the call without one is an argument error, which writes nothing
    target = CLOSED["tools"] if name == "safe_write" else (CLOSED[".headrace"] if argument else ".headrace/graph.json")
    arguments = {**({argument: target} if argument else {}), **({"content": GOOD} if name == "safe_write" else {}),
                 **({"force": True} if name == "sync_auto" else {})}
    answer = tool(root, name, arguments)
    assert answer.get("success") is False and "second_opinion.protect" in answer.get("message", ""), answer
    assert not (root / target).exists()


def _api_arguments(method, guard):
    """The arguments of one public API method, by its parameters' names; a name the walk does not know fails"""
    known = {"guard": guard, "force": True, "action": "export", "enabled": True, "output_path": None,
             "scan_result": None}
    parameters = [name for name in inspect.signature(method).parameters if name != "self"]
    assert set(parameters) <= set(known), (method, parameters)
    return {name: known[name] for name in parameters}


@pytest.mark.parametrize("wrong", [False, True])
@pytest.mark.parametrize("owner, name", sorted(
    [("manager", name) for name in dir(SyncManager) if not name.startswith("_")]
    + [("guard", name) for name in vars(_HeadraceSync) if not name.startswith("_")]))
def test_every_public_sync_method_of_the_api_asks_before_it_writes(tmp_path, owner, name, wrong):
    root = _closing(tmp_path / "p", wrong)
    guard = Headrace(str(root))
    method = getattr(SyncManager(str(root)) if owner == "manager" else guard, name)
    if callable(method):
        method(**_api_arguments(method, guard))
    guard.scan_project()  # the sync after a scan that enable_auto_sync turns on
    assert not (root / ".headrace" / "graph.json").exists(), (owner, name)
    assert not (root / ".headrace" / ".sync_marker").exists(), (owner, name)


@pytest.mark.parametrize("protect", [[".headrace/**"], ["**"], 5])
def test_the_own_cache_is_no_output_and_the_checks_go_on(tmp_path, protect):
    root = _project(tmp_path / "p", [PY, "-m", "tools.review"], protect)
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text(GOOD, encoding="utf-8")
    guard = Headrace(str(root))
    guard.scan_project()
    result = guard.check_file("src/a.py")
    assert result.go_ahead and result.risk_level != "not_checked", result
    assert (root / ".headrace" / "cache").is_dir()


def _git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
                        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t"})


@pytest.mark.parametrize("closure", ["floor", "protect"])
def test_a_linked_worktree_below_the_project_does_not_answer_a_closed_write(tmp_path, monkeypatch, closure):
    """The review's M3: the session's protection, not the nested checkout's rules, decides a write into a linked
    worktree of the project's own repository below the project"""
    root = tmp_path / "p"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "review.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "c")
    _git(root, "worktree", "add", "-q", "--detach", "wt/stable")
    command = [PY, "-I", "wt/stable/tools/review.py"]
    _project(root, command, ["wt/stable/**"] if closure == "protect" else ["other/**"])
    session = Session("env", root, monkeypatch, tmp_path / "start")
    for rel in ("wt/stable/tools/review.py",) + (("wt/stable/tools/json.py",) if closure == "protect" else ()):
        answer = session.ask("safe_write", {"file_path": rel, "content": GOOD})
        assert answer["action"] == "rejected", (rel, answer)
    session.close()
    assert (root / "wt" / "stable" / "tools" / "review.py").read_text(encoding="utf-8") == "VALUE = 1\n"


def test_the_api_s_export_to_a_caller_s_path_is_refused_on_a_closed_path(tmp_path):
    root = _project(tmp_path / "p", [PY, "-m", "tools.review"], [".headrace/judge/**"])
    result = SyncManager(str(root)).export(Headrace(str(root)), ".headrace/judge/x.json")
    assert result.success is False and "second_opinion.protect" in result.message
    assert not (root / ".headrace" / "judge" / "x.json").exists()
