"""IT-2, the second round (the review of 2026-12-03 evening): what a caller of the API catches when a project cannot be
told (M2: headrace.unsearchable.CannotTell is an OSError, so main's `except OSError` still catches it), and the readers
the first round left unheld. Each test puts a directory in each of the three ways (mode 0, a symbolic link that leads
nowhere, a link loop)."""
import os
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

WAYS = ("mode 0", "a link that leads nowhere", "a link loop")


def _held(directory: Path, way: str):
    """directory (made) put in the way; returns what gives the permission back"""
    directory.mkdir(parents=True, exist_ok=True)
    if way == WAYS[0]:
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            pytest.skip("a root user searches every directory")
        directory.chmod(0)
        return lambda: directory.chmod(0o755)
    directory.rename(directory.with_name(directory.name + "-moved"))
    os.symlink(directory.name if way == WAYS[2] else "nowhere", directory)
    return lambda: None


def _constructors():
    import headrace
    return {
        "Headrace": lambda p: headrace.Headrace(p),
        "ProjectScanning": lambda p: headrace.ProjectScanning(p, gitignore=None),
        "ProjectScanner": lambda p: headrace.ProjectScanner(p, gitignore=None),
        "EnforcementLayer": lambda p: headrace.EnforcementLayer(p),
        "get_enforcement": lambda p: headrace.get_enforcement(p),
        "safe_write_file": lambda p: headrace.safe_write_file("pkg/new_value.py", "x = 1\n", p),
    }


def test_cannot_tell_is_an_oserror_whose_reason_is_its_sentence():
    from headrace.safe_io import error_reason
    from headrace.unsearchable import CannotTell
    assert issubclass(CannotTell, OSError)
    said = "pkg cannot be read: the directory pkg cannot be searched (Permission denied)"
    assert str(CannotTell(said)) == said
    assert error_reason(CannotTell(said)) == said


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("name", sorted(_constructors()))
def test_a_caller_s_except_oserror_still_catches_a_project_that_cannot_be_told(tmp_path, name, way):
    """main raised PermissionError (an OSError) at mode 0: a caller's `except OSError` catches the state's sentence"""
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    back = _held(root, way)
    try:
        with pytest.raises(OSError, match=r"proj (?:\(.*proj (?:cannot be listed|is a symbolic link that leads nowhere)|"
                                          r"cannot be read: )") as raised:
            _constructors()[name](str(root))
    finally:
        back()
    from headrace.unsearchable import CannotTell  # where a permission is the cause, a PermissionError too (reading 6)
    assert isinstance(raised.value, CannotTell) and isinstance(raised.value, PermissionError) is (way == "mode 0")


# M3 of the review: every MCP tool with a path argument (the program's table, conformance.state_reach_inventory), given
# a path that leads OUTSIDE the project, answers that it is outside (or, for a loop, that it cannot be resolved, as on
# main) and never tells the state of the outside place: a directory outside at mode 0, a link outside that leads
# nowhere or in a loop
STATE_WORDS = ("cannot be searched", "cannot be listed", "leads nowhere", "cannot be read", "cannot be examined",
               "Permission denied", "Too many levels")
OUTSIDE_FORMS = {
    "through ..": "../outside/locked/{leaf}",
    "a live link": "out/locked/{leaf}",
    "a live link to a link that leads nowhere": "out/dead/{leaf}",
    "a link that leads nowhere outside": "deadout/{leaf}",
    "a live link to a link loop": "out/loop/{leaf}",
    "an absolute path": "{outside}/locked/{leaf}",
}


def _tool_paths():
    from conformance.state_reach_inventory import NOT_PATHS, tool_inventory
    return sorted((entry[5:], argument) for entry, arguments in tool_inventory().items() for argument in arguments
                  if (entry, argument) not in NOT_PATHS)


def _leaf(tool: str, argument: str) -> str:
    if "graph_json" in argument or argument == "output_path":
        return "g.json"
    return "" if argument == "path" else "s.py"


@pytest.fixture(scope="module")
def confined(tmp_path_factory):
    """A project p, its guard built, and beside it a directory outside with a directory at mode 0, a link that leads
    nowhere and a loop; p/out leads to it, p/deadout leads to a place outside that is not there"""
    from headrace import Headrace
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("a root user searches every directory")
    base = tmp_path_factory.mktemp("confined")
    root, outside = base / "p", base / "outside"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "pkg/ok.py").write_text("def ok_value():\n    return 1\n", encoding="utf-8")
    (outside / "locked").mkdir(parents=True)
    (outside / "locked/s.py").write_text("def secret_value():\n    return 1\n", encoding="utf-8")
    (outside / "locked/g.json").write_text('{"nodes": [], "links": []}', encoding="utf-8")
    os.symlink("nowhere", outside / "dead")
    os.symlink("loop", outside / "loop")
    os.symlink(str(outside), root / "out")
    os.symlink("../outside-nowhere", root / "deadout")
    guard = Headrace(str(root))
    (outside / "locked").chmod(0)
    try:
        yield root, outside, guard
    finally:
        (outside / "locked").chmod(0o755)


@pytest.mark.parametrize("form", sorted(OUTSIDE_FORMS))
@pytest.mark.parametrize("tool,argument", _tool_paths())
def test_a_path_that_leads_outside_the_project_is_answered_outside_never_with_the_state_there(confined, tool,
                                                                                              argument, form):
    import json
    from conformance import entry_calls, state_rows
    root, outside, guard = confined
    path = OUTSIDE_FORMS[form].format(leaf=_leaf(tool, argument), outside=outside).rstrip("/")
    arguments = {**state_rows._tool_arguments(tool), argument: path}
    response = entry_calls._request(root, "tools/call", {"name": tool, "arguments": arguments}, guard)
    said = response["result"]["content"][0]["text"]
    told = [word for word in STATE_WORDS if word in said]
    assert not told, (tool, argument, path, said[:400])
    assert "secret_value" not in said, said[:400]
    answer = json.loads(said)
    refused = "outside the project" in said or "cannot be resolved" in said
    assert refused, (tool, argument, path, said[:400])
    assert answer.get("go_ahead") is not True and answer.get("success") is not True, said[:400]
    assert not any(name.startswith("s.py") or name.startswith("g.json") or name.startswith("new")
                   for name in os.listdir(outside) if name not in ("locked",)), os.listdir(outside)


def test_the_guard_sees_a_probe_passed_as_a_value():
    """M1 of the review: `_probed(path_is_file, external)` looks at the file system through its argument; the guard of
    the one function (tests/test_is_it_there_one_function.py) counts it as a direct look of the caller"""
    import ast
    import test_is_it_there_one_function as guard
    call = ast.parse("_probed(path_is_file, x); f(probe=os.path.exists); g(safe_io.path_exists, os.listdir)").body
    assert [guard._passed(statement.value) for statement in call] == [
        ["path_is_file (passed)"], ["os.path.exists (passed)"], ["path_exists (passed)", "os.listdir (passed)"]]


@pytest.mark.parametrize("way", WAYS)
def test_sync_auto_force_with_headrace_that_cannot_be_told_names_the_import_and_the_export_alike(tmp_path, way):
    """M1 of the review: mode 0 named the import and the export, a link that leads nowhere or a loop the export only.
    IT-3's round 2 made sync auto ask the external graph's place first, so mode 0 stops there (`cannot access path:
    .headrace/external-graph.json (<the state>)`, exit 2, nothing exported); a link that leads nowhere or a loop is
    Headrace's own directory that cannot be read, so the import and the export name its state, as on main (the invariant
    of 2026-11-30, the lead's correction of round 3)"""
    import re
    from conformance.entry_calls import cli, recorded
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "pkg/ok.py").write_text("def ok_value():\n    return 1\n", encoding="utf-8")
    back = _held(root / ".headrace", way)
    try:
        (code, out), side = recorded(cli, root, "sync", "auto", "--force", "--path", str(root))
    finally:
        back()
    said = side["stderr"] + out
    if way == WAYS[0]:
        assert code == 2 and re.search(r"error: cannot access path: \.headrace/external-graph\.json \(the directory "
                                       r"\.headrace cannot be searched \(", said) and "export" not in said, said
    else:
        state = r"the directory \.headrace is a symbolic link that leads nowhere \("
        assert re.search(r"graph\.json cannot be read: \.headrace/external-graph\.json \(" + state, said), said
        assert re.search(r"export failed: \.headrace/graph\.json \(" + state, said), said


@pytest.mark.parametrize("way", WAYS[1:])
def test_hooks_path_that_is_itself_a_link_is_said_without_the_directory(tmp_path, way):
    """L1 of the review: a path that is ITSELF a link that leads nowhere is said without "the directory", as every
    other command says it (the lead's ruling)"""
    from headrace.hooks_unreadable import project_error
    target = tmp_path / "proj"
    back = _held(target, way)
    try:
        said = project_error(str(target))
    finally:
        back()
    assert said is not None and said.startswith(f"cannot access path: {target} ({target} is a symbolic link that "
                                                "leads nowhere ("), said


@pytest.mark.parametrize("way", WAYS)
def test_trend_report_of_a_project_that_cannot_be_told_raises_the_state(tmp_path, way):
    """L4 of the review: trend_report(<a link loop>) raised RuntimeError on 3.10 to 3.12; one answer, the state"""
    from headrace import trend
    from headrace.unsearchable import CannotTell
    root = tmp_path / "proj"
    back = _held(root, way)
    try:
        with pytest.raises(CannotTell, match=r"^cannot access path: \S*proj \("):
            trend.trend_report(str(root))
    finally:
        back()


def test_a_directory_that_cannot_itself_be_searched_holds_no_marker(tmp_path):
    """L5 of the review (its mutant r4): a marker whose presence cannot be told marks its directory only when the
    directory itself can be searched; one that cannot be searched (read but no search permission) holds no marker"""
    from headrace.project_roots import _has_strong_marker
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("a root user searches every directory")
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    locked.chmod(0o644)
    try:
        assert _has_strong_marker(locked) is False
    finally:
        locked.chmod(0o755)
    assert _has_strong_marker(locked) is True


@pytest.mark.parametrize("way", WAYS)
def test_headrace_refuses_a_project_that_cannot_be_told_before_reading_its_rules(tmp_path, way, capfd):
    """L5 of the review (its mutant r1): Headrace(...) refuses the project before anything reads it, so nothing but the
    refusal is said (without it the rules' reader warns first and ProjectScanning refuses later)"""
    import headrace
    from headrace.unsearchable import CannotTell
    root = tmp_path / "proj"
    back = _held(root, way)
    try:
        capfd.readouterr()
        with pytest.raises(CannotTell, match=r"^cannot access path: "):
            headrace.Headrace(str(root))
        said = capfd.readouterr()
    finally:
        back()
    assert (said.out, said.err) == ("", ""), said


def test_the_sentence_of_git_s_state_lives_where_both_its_readers_may_import_it():
    """Round 3 (the gate's layer finding): the one function that says ".git cannot be read: <the state>" lives in
    headrace.unsearchable, which the command line (cli_git) and the engine (hooks) may both import; neither holds a copy
    and hooks imports nothing of the command line"""
    import ast
    import inspect
    from headrace import cli_git, hooks, unsearchable
    assert cli_git.untold_git is unsearchable.untold_git and hooks.untold_git is unsearchable.untold_git
    imported = {node.module for node in ast.walk(ast.parse(inspect.getsource(hooks)))
                if isinstance(node, ast.ImportFrom)}
    assert not any(name and name.lstrip(".").startswith("cli") for name in imported), imported
