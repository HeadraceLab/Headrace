"""IT-1's readers (class C, a third state): "is this path there?" has three answers, there, absent and cannot tell, and
every reader that answers a person asks the one function, headrace.unsearchable (presence, listing, here). Where a
reader cannot tell, it says the state in one sentence; a command that cannot go on stops with exit 2 and that
sentence; nothing answers "internal error", and nothing reads "cannot tell" as "absent" or as "there". The grid's
cells G-4 (the current directory removed) and G-5 (trend with a .headrace that cannot be searched) hold the commands of
the grid; the tests here hold the readers the grid does not reach."""
import contextlib
import errno
import io
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

GONE = f"the current directory cannot be found ({os.strerror(errno.ENOENT)})"
DENIED = os.strerror(errno.EACCES)


@contextlib.contextmanager
def removed(tmp_path):
    """The current directory a fresh directory, removed at once; the earlier one back after"""
    saved = os.getcwd()
    place = Path(tempfile.mkdtemp(dir=tmp_path))
    os.chdir(place)
    place.rmdir()
    try:
        yield
    finally:
        os.chdir(saved)


@contextlib.contextmanager
def locked(directory: Path):
    """directory at mode 0 (no search, no listing); skipped where the mode stops nothing (a root user)"""
    directory.chmod(0)
    try:
        try:
            os.stat(directory / "x")
        except PermissionError:
            pass
        except OSError:
            pytest.skip("the mode does not stop a search here")
        yield
    finally:
        directory.chmod(stat.S_IRWXU)


def run(*argv):
    """(exit code, standard output, standard error) of `headrace <argv>` in the current directory, as it is"""
    from headrace import cli as cli_module
    out, err = io.StringIO(), io.StringIO()
    saved = sys.argv
    sys.argv = ["headrace", *argv]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_module.main()
    finally:
        sys.argv = saved
    return code, out.getvalue(), err.getvalue()


def project(tmp_path, marker=True) -> Path:
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    if marker:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 400\n", encoding="utf-8")
    return root


# --- where am I: the one place (unsearchable.here), the cells G-4 and the readers beside them ---

def test_here_is_the_current_directory_or_none_when_it_is_gone(tmp_path):
    from headrace.unsearchable import gone_sentence, here
    assert here() == os.getcwd() and gone_sentence() is None
    with removed(tmp_path):
        assert here() is None
        assert gone_sentence() == GONE


def test_an_error_while_the_current_directory_is_gone_is_said_as_the_state(tmp_path):
    """The last handler of the command line and the MCP server's tool errors: never "internal error" for it"""
    from headrace.unsearchable import error_words, stated
    error = FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT))
    assert error_words(error).startswith("internal error (FileNotFoundError)")
    assert stated(error) is None
    with removed(tmp_path):
        assert error_words(error) == GONE
        assert stated(error) == GONE


@pytest.mark.parametrize("argv", [("check", "src/a.py"), ("check", "."), ("report", "."), ("rules", "check"),
                                  ("sync", "status"), ("hooks", "status"), ("trend", "."), ("init", "."),
                                  ("baseline", "."), ("visualize", ".")])
def test_a_relative_path_with_the_current_directory_removed_stops_with_the_state(tmp_path, argv):
    with removed(tmp_path):
        code, out, err = run(*argv)
    assert code == 2 and out == "", (code, out, err)
    assert err.strip().splitlines()[-1].startswith("error: ") and GONE in err, err
    assert "internal error" not in err and "does not exist" not in err, err


@pytest.mark.parametrize("argv", [("rules", "check", "{root}"), ("rules", "check", "{root}", "--families"),
                                  ("check", "{root}"), ("check", "{root}/src/a.py"), ("trend", "{root}")])
@pytest.mark.parametrize("marker", [True, False], ids=["marker", "no-marker"])
def test_an_absolute_path_with_the_current_directory_removed_is_checked(tmp_path, argv, marker):
    """A person in a removed directory gives absolute paths: the command answers as anywhere else"""
    root = project(tmp_path, marker)
    with removed(tmp_path):
        code, out, err = run(*(part.format(root=root) for part in argv))
    assert code in (0, 1) and "internal error" not in err and "error: " not in err, (code, out, err)


def test_pre_commit_with_the_current_directory_removed_says_so(tmp_path):
    from headrace.cli_commands import run_pre_commit
    for staged in (True, False):
        err = io.StringIO()
        with removed(tmp_path), contextlib.redirect_stderr(err):
            code = run_pre_commit(staged=staged)
        assert code == 2 and err.getvalue() == f"error: {GONE}\n", err.getvalue()


# --- trend (G-5): "No scan snapshots yet" only when the history can be read and is empty ---

def test_trend_of_an_empty_history_says_no_snapshots(tmp_path):
    root = project(tmp_path)
    code, out, err = run("trend", str(root))
    assert code == 0 and out.startswith("No scan snapshots yet"), (code, out, err)


@pytest.mark.parametrize("fmt", ["text", "json"])
def test_trend_of_a_history_that_cannot_be_read_stops_with_the_sentence(tmp_path, fmt):
    root = project(tmp_path)
    (root / ".headrace" / "cache").mkdir()
    history = root / ".headrace" / "cache" / "history.jsonl"
    history.write_text('{"timestamp": "2026-01-01T00:00:00Z"}\n', encoding="utf-8")
    history.chmod(0)
    try:
        if os.access(history, os.R_OK):
            pytest.skip("the mode does not stop a read here")
        code, out, err = run("trend", str(root), "--format", fmt)
    finally:
        history.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert (code, out) == (2, ""), (code, out, err)
    assert err == f"error: .headrace/cache/history.jsonl cannot be read ({DENIED})\n", err


def test_the_mcp_tool_scan_trend_answers_the_sentence(tmp_path):
    from conformance.entry_calls import tool
    root = project(tmp_path)
    (root / ".headrace" / "cache").mkdir()
    with locked(root / ".headrace"):
        answer = tool(root, "scan_trend", {})
    assert answer == {"error": ".headrace/cache/history.jsonl cannot be read: the directory .headrace cannot be searched "
                               f"({DENIED})"}, answer


def test_a_history_that_cannot_be_read_is_not_started_again(tmp_path):
    """The writer of a snapshot never takes a history it cannot read for an empty one (it would start it again)"""
    from headrace.trend import append_snapshot, read_history
    root = project(tmp_path)
    (root / ".headrace" / "cache").mkdir()
    history = root / ".headrace" / "cache" / "history.jsonl"
    kept = '{"files": 1, "timestamp": "2026-01-01T00:00:00Z"}\n'
    history.write_text(kept, encoding="utf-8")
    history.chmod(stat.S_IWUSR)
    try:
        if os.access(history, os.R_OK):
            pytest.skip("the mode does not stop a read here")
        assert append_snapshot(root, {"files": 2, "timestamp": "2026-01-02T00:00:00Z"}) is False
        assert read_history(root) == []
    finally:
        history.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert history.read_text(encoding="utf-8") == kept


# --- safe_write and the pre-write checks under a directory at mode 0 (queue IT-1, addition of 2026-12-02) ---

def test_safe_write_under_a_directory_that_cannot_be_searched_names_it(tmp_path):
    from conformance.entry_calls import tool
    root = project(tmp_path)
    (root / "locked" / "sub").mkdir(parents=True)
    said = f"the directory locked cannot be searched ({DENIED})"
    with locked(root / "locked"):
        written = tool(root, "safe_write", {"file_path": "locked/sub/other.py", "content": "x = 1\n"})
        checked = tool(root, "pre_flight_check", {"file_path": "locked/sub/other.py", "code": "x = 1\n"})
    assert written["success"] is False and written["action"] == "rejected", written
    assert said in written["message"] and "error-level violations exist" not in json.dumps(written), written
    assert said in json.dumps(checked) and checked["go_ahead"] is False, checked


# --- R: renv.lock and the entry points (the finding stays, the stricter side; its words say the state) ---

def test_r_requirements_that_cannot_be_told_say_so(tmp_path):
    from headrace.checkers.r_structure import project_findings
    root = tmp_path / "r"
    (root / "scripts").mkdir(parents=True)
    config = {"r": {"require": {"renv_lock": True}, "entry_points": ["scripts/run.R"]}}
    with locked(root / "scripts"):
        found = {v.file: v.message for v in project_findings({"files": []}, config, root, None)}
    assert found["scripts/run.R"] == ("whether entry point scripts/run.R exists cannot be told: the directory scripts "
                                      f"cannot be searched ({DENIED})"), found
    assert found["renv.lock"].startswith("the project has no renv.lock"), found
    with locked(root):
        found = {v.file: v.message for v in project_findings({"files": []}, config, root, None)}
    assert found["renv.lock"].startswith("whether the project has a renv.lock at its root cannot be told: "), found


# --- init's R template directories ---

def test_init_template_directories_that_cannot_be_told_are_not_called_missing(tmp_path):
    from headrace.rule_templates_r import missing_template_directories, untold_template_directories
    root = tmp_path / "r" / "inner"
    root.mkdir(parents=True)
    config = {"r": {"top_level": [{"paths": ["R/**"], "max_ratio": 0.0}]}}
    assert missing_template_directories(root, config) == ["R/"]
    assert untold_template_directories(root, config) == []
    with locked(root):
        assert missing_template_directories(root, config) == []
        assert untold_template_directories(root, config) == [("R/", f"the directory . cannot be searched ({DENIED})")]


# --- sync status' marker: a directory on its way that leads nowhere is not "the marker does not exist" ---

@pytest.mark.parametrize("loop", [False, True], ids=["leads nowhere", "loop"])
def test_sync_status_of_a_headrace_that_cannot_be_told_stops_with_the_sentence(tmp_path, loop):
    """One state, one answer (the lead's ruling (c)): a .headrace that is a link leading nowhere or in a loop stops
    sync status as mode 0 does, with the state's sentence and exit 2, never three lines and exit 0 (round 3 of IT-3
    moved it to the answer of no .headrace; the lead took that back by the invariant of 2026-11-30)"""
    root = project(tmp_path, marker=False)
    os.symlink(".headrace" if loop else "nowhere", root / ".headrace")
    code, out, err = run("sync", "status", "--path", str(root))
    assert (code, out) == (2, ""), (code, out)
    assert err.startswith("error: .headrace/graph.json cannot be read: the directory .headrace is a symbolic link that "
                          "leads nowhere ("), err
    assert len(err.splitlines()) == 1, err


# --- the baseline file a rules file names, under a directory that leads nowhere ---

def test_a_named_baseline_whose_presence_cannot_be_told_is_not_said_missing(tmp_path):
    from headrace import Headrace
    root = project(tmp_path)
    (root / ".headrace" / "rules.yaml").write_text("baseline:\n  file: kept/base.json\n", encoding="utf-8")
    os.symlink("nowhere", root / "kept")
    shown, baseline, reason = Headrace(str(root))._checker.baseline_state()
    assert (shown, baseline) == ("kept/base.json", None), reason
    assert reason.startswith("cannot be read (the directory kept is a symbolic link that leads nowhere"), reason


def test_a_named_baseline_under_a_directory_that_cannot_be_searched_names_it(tmp_path):
    from headrace import Headrace
    root = project(tmp_path)
    (root / ".headrace" / "rules.yaml").write_text("baseline:\n  file: kept/base.json\n", encoding="utf-8")
    (root / "kept").mkdir()
    with locked(root / "kept"):
        shown, baseline, reason = Headrace(str(root))._checker.baseline_state()
    assert reason == f"cannot be read (the directory kept cannot be searched ({DENIED}))", reason


def test_the_option_external_commands_asks_where_am_i_of_the_one_place(tmp_path):
    """--external-commands enables the project of the current directory or the path given: with the current directory
    gone, only the path given can reach it, and nothing raises"""
    from headrace.core_second_opinion import _option_reaches
    root = project(tmp_path)
    with removed(tmp_path):
        assert _option_reaches(str(root), str(root)) is True
        assert _option_reaches(str(root), str(root / "src")) is False


# The forms a person is told of a path whose presence cannot be told: each is written by one function of
# headrace.unsearchable (the lead's ruling (a) of 2026-12-03 on IT-1), never by a second hand-made copy in a reader
ONE_HAND = ("cannot access path", "is a symbolic link that leads nowhere", "the current directory cannot be found",
            ") cannot be searched")


def _literal_texts(tree):
    """The text of every string a module's code writes (an f-string's fixed parts joined, its fields as {}), without
    the docstrings"""
    import ast
    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                  and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            yield "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            yield node.value


def test_the_forms_of_a_path_that_cannot_be_told_are_written_by_one_function():
    import ast
    package = Path(__file__).resolve().parents[1] / "src" / "headrace"
    found = sorted({(path.relative_to(package).as_posix(), form) for path in package.rglob("*.py")
                    if path.name != "unsearchable.py"
                    for text in _literal_texts(ast.parse(path.read_text(encoding="utf-8")))
                    for form in ONE_HAND if form in text})
    assert found == []


@pytest.mark.parametrize("way", ["mode 0", "a link that leads nowhere", "a link loop"])
def test_hooks_status_of_a_hooks_directory_that_cannot_be_told_says_so_alone(tmp_path, way):
    """`hooks status` answers a hooks directory whose contents cannot be told one way however it came about (the
    lead's question on IT-1's R6, and round 3: a status that cannot tell never exits 0): it stops as `sync status`
    does, with the state's sentence on standard error and exit 2, nothing on what is installed"""
    import subprocess
    root = project(tmp_path)
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    assert run("hooks", "install", "--path", str(root))[0] == 0
    hooks = root / ".git" / "hooks"
    if way == "mode 0":
        context = locked(hooks)
    else:
        hooks.rename(root / ".git" / "moved")
        os.symlink("hooks" if way == "a link loop" else "nowhere", hooks)
        context = contextlib.nullcontext()
    with context:
        code, out, err = run("hooks", "status", "--path", str(root))
    state = (f"the directory .git/hooks cannot be searched ({DENIED})" if way == "mode 0" else
             "the directory .git/hooks is a symbolic link that leads nowhere (")
    assert (code, out) == (2, ""), (code, out)
    assert err.startswith(f"error: .git/hooks/pre-commit cannot be read: {state}") and len(err.splitlines()) == 1, err


@pytest.mark.parametrize("way", ["mode 0", "a link that leads nowhere", "a link loop"])
def test_a_given_graph_json_whose_presence_cannot_be_told_is_said_once(tmp_path, way):
    """The readers of graph.json name a given file whose presence cannot be told by the one sentence (graph_json.
    untold_refusal), the MCP tools as the command line, never inside "cannot be parsed", and one way at mode 0, as a
    link that leads nowhere and as a link loop: the argument's resolution hands such a path on unresolved (the lead's
    ruling of 2026-12-03 on the given graph_json_path)"""
    from conformance.entry_calls import tool
    root = project(tmp_path)
    (root / "g").mkdir()
    (root / "g" / "x.json").write_text("{}", encoding="utf-8")
    if way == "mode 0":
        context, state = locked(root / "g"), f"the directory g cannot be searched ({DENIED})"
    else:
        (root / "g").rename(root / "moved")
        os.symlink("g" if way == "a link loop" else "nowhere", root / "g")
        words = os.strerror(errno.ELOOP if way == "a link loop" else errno.ENOENT)
        context, state = contextlib.nullcontext(), f"the directory g is a symbolic link that leads nowhere ({words})"
    said = f"graph.json cannot be read: g/x.json ({state})"
    with context:
        answers = [tool(root, name, {"graph_json_path": "g/x.json"})["error"]
                   for name in ("graph_json_cycles", "graph_json_edge_types", "graph_json_visualize", "sync_import")]
        shown = run("visualize", str(root), "--source", "graph-json", "--graph-json", "g/x.json")
    if way == "mode 0":  # the command line asks the place first: a path that cannot be used, exit 2 (IT-3 round 2)
        assert shown[:2] == (2, "") and shown[2].splitlines()[-1] == f"error: cannot access path: g/x.json ({state})"
    else:  # a given path is read as given: its reader still names the link's state (the entry's question)
        assert shown[:2] == (1, f"❌ {said}\n"), shown
    assert answers == [said] * 4, answers


def test_a_graph_json_outside_the_project_is_named_as_given(tmp_path):
    """The command line reads a graph.json anywhere: one outside the project whose presence cannot be told is named by
    the path as given, as main named it (the review's L1 and mutant r-3), never by its bare name or made absolute"""
    root = project(tmp_path)
    locked_dir = tmp_path / "outside" / "locked"
    locked_dir.mkdir(parents=True)
    (locked_dir / "g.json").write_text("{}", encoding="utf-8")
    with locked(locked_dir):
        code, out, err = run("visualize", str(root), "--source", "graph-json", "--graph-json", "../outside/locked/g.json")
    # the command line asks the place first and answers it as a path that cannot be used, exit 2 (IT-3 round 2, the
    # lead's ruling 2 of 2026-12-05; it said `❌ graph.json cannot be read: <path> (...)` with exit 1)
    assert (code, out) == (2, "") and err.startswith("error: cannot access path: ../outside/locked/g.json (the "
                                                     "directory "), err
