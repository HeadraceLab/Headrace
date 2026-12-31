"""IT-3, round 2 (the review of 6a454fd5): the places where the branch read a state differently from the rule of the
line of work: a path whose state cannot be told (no permission, a name too long) is never read as absent nor as
there; a symbolic link that leads nowhere and a loop are "not there", told for certain (the lead's ruling of
2026-12-05)."""
import contextlib
import errno
import json
import os
import sys

import pytest

from test_is_it_there_3 import _deep, run

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

GRAPH = json.dumps({"directed": True, "multigraph": False, "graph": {}, "nodes": [{"id": "a"}], "links": []})
TOO_LONG = os.strerror(errno.ENAMETOOLONG)


def _old_default(root) -> None:
    (root / "graphify-out").mkdir()
    (root / "graphify-out" / "graph.json").write_text(GRAPH, encoding="utf-8")


# --- H1: a new default whose name is too long is "cannot tell", so the old default is not read in its place ---

@pytest.mark.skipif(sys.platform != "darwin", reason="measured on macOS, whose path limit is 1,024 bytes; on Linux "
                    "the limit is 4,096 bytes (utils.REFUSED_NAME_ERRNOS), where the same window lies near 4,070")
@pytest.mark.parametrize("length", [996, 999])
@pytest.mark.parametrize("named", ["as .", "absolutely"])
@pytest.mark.parametrize("argv", [("visualize", "{p}", "--source", "graph-json"), ("visualize", "{p}", "--type",
                                  "edge-types"), ("sync", "import", "--path", "{p}"), ("sync", "status", "--path", "{p}"),
                                  ("sync", "auto", "--force", "--path", "{p}")])
def test_an_old_default_beside_a_new_default_too_long_to_look_up_is_not_read_in_its_place(
        tmp_path, monkeypatch, argv, named, length):
    """The review's H1: a project of 996 to 999 characters, so that `.headrace/external-graph.json` does not fit while
    `graphify-out/graph.json` (4 characters shorter) does: presence answered the new default's name too long as
    absent, the old default was read (exit 0) where main refused. A name too long cannot be told: the five readers
    say `cannot access path: .headrace/external-graph.json (<the state>)`, exit 2, however the project is named"""
    root = _deep(tmp_path, length)
    (root / ".headrace").mkdir()
    _old_default(root)
    monkeypatch.chdir(root)
    shown = "." if named == "as ." else str(root)
    code, out, err = run(*(part.format(p=shown) for part in argv))
    assert code == 2 and out == "", (code, out, err)
    assert err.strip().splitlines()[-1] == f"error: cannot access path: .headrace/external-graph.json ({TOO_LONG})", err


def test_a_name_too_long_is_cannot_tell_in_the_one_function(tmp_path):
    """unsearchable.presence: a path longer than the system takes is CANNOT_TELL with the system's reason (what lies
    there cannot be looked up by that name), never ABSENT"""
    from headrace.unsearchable import CANNOT_TELL, presence
    try:
        limit = os.pathconf(str(tmp_path), "PC_PATH_MAX")
    except (OSError, ValueError, AttributeError):
        pytest.skip("no path limit to reach")
    too_long = os.path.join(str(tmp_path), "d" * 200)
    while len(too_long) <= limit:
        too_long = os.path.join(too_long, "d" * 200)
    assert presence(too_long) == (CANNOT_TELL, TOO_LONG, False)


# --- H1's callers: the one function's change moves the answers of every reader in the window, each by the rule ---

@pytest.mark.skipif(sys.platform != "darwin", reason="measured on macOS, whose path limit is 1,024 bytes")
@pytest.mark.parametrize("argv", [("check", "."), ("check", "src/a.py")])
def test_a_project_whose_files_have_names_too_long_is_not_checked_as_if_they_were_absent(tmp_path, monkeypatch, argv):
    """A project of 1,000 characters: `.headrace/enforcement.json` cannot be looked up by its name, so whether the
    project has an enforcement file cannot be told; the check says so (its rules_file finding, exit 1) where it read
    no file and passed. The search for the project's root does not take a marker whose name is too long for one that
    marks its directory (project_roots._marked's own words), so the root stays the project, never `src`, whose
    longer paths ended in an internal error"""
    root = _deep(tmp_path, 1000)
    monkeypatch.chdir(root)
    os.mkdir("src")
    with open(os.path.join("src", "a.py"), "w", encoding="utf-8") as handle:
        handle.write("def f():\n    return 1\n")
    os.mkdir(".headrace")
    code, out, err = run(*argv)
    assert code == 1 and "internal error" not in err, (code, out, err)
    assert f"the enforcement file .headrace/enforcement.json cannot be loaded ({TOO_LONG})" in out, out


@pytest.mark.skipif(sys.platform != "darwin", reason="measured on macOS, whose path limit is 1,024 bytes")
def test_the_status_of_hooks_whose_name_is_too_long_exits_2(tmp_path, monkeypatch):
    """hooks status in a project of 1,003 characters with a `.git` directory (git itself refuses to make a repository
    there): whether `.git/hooks/pre-commit` is there cannot be told, so the status command says so with exit 2 (the
    designer's reading 7) where it said no hooks were installed"""
    root = _deep(tmp_path, 1003)
    monkeypatch.chdir(root)
    os.makedirs(os.path.join(".git", "hooks"))
    code, out, err = run("hooks", "status", "--path", ".")
    assert (code, out) == (2, ""), (code, out, err)
    assert err.strip().splitlines()[-1] == f"error: .git/hooks/pre-commit cannot be read: {TOO_LONG}", err


# --- rulings 3 to 5: the external graph's place. A link that leads nowhere or a loop, the place itself or a directory
# on its way, is "not there"; a place that cannot be told (no search permission, a name too long) is said by every
# reader as `cannot access path: <path> (<the state>)` with exit 2 ---

READERS = {"status": ("sync", "status", "--path", "."), "import": ("sync", "import", "--path", "."),
           "visualize": ("visualize", ".", "--source", "graph-json"), "edge-types": ("visualize", ".", "--type",
                                                                                     "edge-types"),
           "auto --force": ("sync", "auto", "--force", "--path", "."), "auto": ("sync", "auto", "--path", ".")}
LINKS = ("a link that leads nowhere", "a link loop")


def _project(tmp_path):
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


def _link(place, way: str) -> None:
    os.symlink("nowhere" if way == LINKS[0] else place.name, place)


def _read_old(code, out, err) -> None:
    assert code == 0, (code, out, err)
    assert "info: graphify-out/graph.json is read until the next tag" in err, err


@pytest.mark.parametrize("way", LINKS)
@pytest.mark.parametrize("reader", ["import", "visualize", "edge-types"])
def test_a_headrace_directory_that_leads_nowhere_is_not_there_so_the_old_default_is_read(tmp_path, monkeypatch, way,
                                                                                        reader):
    """The review's H3: `.headrace` a link that leads nowhere or in a loop, `graphify-out/graph.json` present: main read
    the old default (exit 0); the head said the new default cannot be read (exit 1). Nothing can be behind such a
    link, so the new default is not there and the old one is read, as on main"""
    root = _project(tmp_path)
    _old_default(root)
    _link(root / ".headrace", way)
    monkeypatch.chdir(root)
    code, out, err = run(*READERS[reader])
    _read_old(code, out, err)
    if reader == "import":
        assert out.startswith("✅ read graphify-out/graph.json: 1 node, 0 edges"), out


@pytest.mark.parametrize("way", LINKS)
@pytest.mark.parametrize("place", ["graphify-out", "the new default itself"])
def test_a_graph_place_that_leads_nowhere_is_not_there_for_every_reader(tmp_path, monkeypatch, way, place):
    """The review's H3 and M1: `graphify-out` (no new default), or `.headrace/external-graph.json` itself (no old
    default), a link that leads nowhere or in a loop: every reader says the new default is not there (main and the
    head gave four answers for the file itself: does not exist, `file does not exist: .headrace/nowhere`, `path cannot
    be resolved`, `cannot be parsed`), and sync auto exports without a word of the external graph"""
    root = _project(tmp_path)
    (root / ".headrace").mkdir()
    _link(root / "graphify-out" if place == "graphify-out" else root / ".headrace" / "external-graph.json", way)
    monkeypatch.chdir(root)
    answers = {reader: run(*argv) for reader, argv in READERS.items()}
    assert answers["status"][0] == 0, answers["status"]
    assert "External graph.json: .headrace/external-graph.json does not exist" in answers["status"][1].splitlines()
    assert answers["import"][:2] == (1, "❌ file does not exist: .headrace/external-graph.json\n"), answers["import"]
    assert answers["visualize"][:2] == (1, "❌ graph.json does not exist: .headrace/external-graph.json\n"), \
        answers["visualize"]
    assert answers["edge-types"][0] == 1, answers["edge-types"]
    assert answers["edge-types"][1].startswith("❌ graph.json does not exist: .headrace/external-graph.json\n")
    for reader in ("auto --force", "auto"):
        assert answers[reader][:2] == (0, "✅ exported to .headrace/graph.json\n"), answers[reader]


@pytest.mark.parametrize("way", LINKS)
def test_a_new_default_that_leads_nowhere_beside_the_old_one_reads_the_old_one(tmp_path, monkeypatch, way):
    """M1 with the old default present: the new default a link that leads nowhere or in a loop is not there, so the
    old one is read (main: `file does not exist: .headrace/nowhere` or `path cannot be resolved`, exit 1)"""
    root = _project(tmp_path)
    (root / ".headrace").mkdir()
    _old_default(root)
    _link(root / ".headrace" / "external-graph.json", way)
    monkeypatch.chdir(root)
    _read_old(*run(*READERS["import"]))
    _read_old(*run(*READERS["visualize"]))


@pytest.mark.parametrize("place", [".headrace", "graphify-out"])
@pytest.mark.parametrize("reader", sorted(READERS))
def test_a_graph_place_that_cannot_be_searched_is_one_answer_with_exit_2_in_every_reader(tmp_path, monkeypatch, place,
                                                                                         reader):
    """Ruling 3's last sentence and ruling 4: mode 0 on the directory of the place a reader will read (`.headrace`
    with the old default present, or `graphify-out` with no new default) cannot be told. Main: sync status exit 0
    (`cannot be examined`) for graphify-out and exit 2 in another sentence for .headrace, import and visualize exit 1,
    sync auto exit 0 for graphify-out (a warning with --force, nothing without). Now every reader says
    `error: cannot access path: <place> (the directory <dir> cannot be searched (Permission denied))`, exit 2"""
    from test_is_it_there_3 import in_the_way
    root = _project(tmp_path)
    if place == ".headrace":
        _old_default(root)
    else:
        (root / ".headrace").mkdir()
    monkeypatch.chdir(root)
    shown = ".headrace/external-graph.json" if place == ".headrace" else "graphify-out/graph.json"
    with in_the_way(root / place, "mode 0"):
        code, out, err = run(*READERS[reader])
    assert (code, out) == (2, ""), (code, out, err)
    if (reader, place) == ("status", ".headrace"):  # the status's own places first, as on main (IT-3's last look, M-1)
        assert err.strip().splitlines()[-1] == (f"error: .headrace/graph.json cannot be read: the directory .headrace "
                                                f"cannot be searched ({os.strerror(errno.EACCES)})"), err
        return
    assert err.strip().splitlines()[-1] == (f"error: cannot access path: {shown} (the directory {place} cannot be "
                                            f"searched ({os.strerror(errno.EACCES)}))"), err


@pytest.mark.parametrize("way", ["mode 0", "a name too long"])
def test_sync_auto_inside_the_program_gives_the_same_answer_in_its_own_form(tmp_path, monkeypatch, way):
    """The lead's ruling 2 of 12:3x: the program's own callers of sync auto (the MCP tool sync_auto, the
    auto-sensing refresh of guard_sync, the sync after a scan that enable_auto_sync turns on) answer a place that
    cannot be told as the command line does: the tool an error with the sentence, the refresh a failed sync_result
    with it, the sync after a scan a warning with it; nothing exported, never a traceback, never a silent pass"""
    from conformance.tool_calls import call
    from headrace import Headrace
    from headrace import utils
    from test_is_it_there_3 import in_the_way
    if way == "mode 0":
        root = _project(tmp_path)
        (root / ".headrace").mkdir()
        place, shown = root / "graphify-out", "graphify-out/graph.json"
        sentence = (f"cannot access path: graphify-out/graph.json (the directory graphify-out cannot be searched "
                    f"({os.strerror(errno.EACCES)}))")
    else:
        if sys.platform != "darwin":
            pytest.skip("measured on macOS, whose path limit is 1,024 bytes")
        root = _deep(tmp_path, 1000)
        (root / ".headrace").mkdir()
        (root / "src").mkdir()
        (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
        place, shown = None, ".headrace/external-graph.json"
        sentence = f"cannot access path: {shown} ({TOO_LONG})"
    monkeypatch.chdir(root)
    logged = []
    monkeypatch.setattr(utils, "write_log", lambda message, level="info", *a, **k: logged.append((level, message)))
    with in_the_way(place, "mode 0") if place is not None else contextlib.nullcontext():
        guard = Headrace(".")
        response, escaped = call(guard, "sync_auto", {"force": True})
        refreshed = guard.post_call_sensing_and_sync()
        guard.enable_auto_sync(True)
        guard.scan_project()
    assert escaped is None and response["result"]["isError"] is True, response
    assert json.loads(response["result"]["content"][0]["text"])["error"] == sentence, response
    assert refreshed["sync_result"]["success"] is False and refreshed["sync_result"]["message"] == sentence, refreshed
    assert ("warning", f"auto sync failed: {sentence}") in logged, logged
    assert not os.path.lexists(os.path.join(".headrace", "graph.json"))


# --- H2: the base revision's state in the commit cycle step (cli_cycles), built from a real repository ---

GIT_ENVIRONMENT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                   "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_NOSYSTEM": "1"}


def _history(tmp_path, base: str):
    """The review's reproduction: commit A holds `proj` as base says (a link that leads nowhere, a loop, or nothing)
    and x.txt; commit B makes `proj` a directory whose a.py and b.py import each other; commit C adds proj/.gitignore,
    a build file the scan reads, so the base side is extracted. Returns the project directory"""
    import subprocess
    top = tmp_path / "T"
    top.mkdir()
    environment = {**os.environ, **GIT_ENVIRONMENT, "HOME": str(tmp_path)}

    def git(*argv):
        subprocess.run(["git", "-C", str(top), *argv], check=True, capture_output=True, env=environment)
    git("init", "-q")
    (top / "x.txt").write_text("x\n", encoding="utf-8")
    if base != "nothing":
        os.symlink("nowhere" if base == LINKS[0] else "proj", top / "proj")
    git("add", "-A")
    git("commit", "-qm", "A")
    if base != "nothing":
        os.unlink(top / "proj")
    (top / "proj").mkdir()
    (top / "proj" / "a.py").write_text("import b\n", encoding="utf-8")
    (top / "proj" / "b.py").write_text("import a\n", encoding="utf-8")
    (top / "proj" / "pyproject.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "B")
    (top / "proj" / ".gitignore").write_text("*.log\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "C")
    return top / "proj"


@pytest.mark.parametrize("base", LINKS)
def test_a_base_where_the_project_was_a_link_that_leads_nowhere_holds_no_project(tmp_path, monkeypatch, base):
    """The review's H2: `check . --base HEAD~2` where the project's directory was a link that leads nowhere or in a
    loop in the base revision. Main logged that the cycle step did not run (exit 0, the cycle not found); the head
    stopped naming a temporary directory nobody named (exit 2). Nothing can be behind such a link: the base holds no
    project at that place, so the answer is the one of a base without the project (exit 1, the cycle found as new)"""
    monkeypatch.chdir(_history(tmp_path, base))
    code, out, err = run("check", ".", "--base", "HEAD~2")
    assert code == 1 and "headrace-cycles-" not in out + err and "did not run" not in err, (code, out, err)
    assert "a.py" in out and "cycle" in out.lower(), out
    (tmp_path / "none").mkdir()
    monkeypatch.chdir(_history(tmp_path / "none", "nothing"))
    without = run("check", ".", "--base", "HEAD~2")
    assert without[:2] == (code, out), (without, out)  # the same answer as a base without the project


def test_a_base_whose_project_cannot_be_told_names_the_revision_and_the_path_in_it(tmp_path, monkeypatch):
    """A real repository state (the last look's L-3): in the base revision `pkg`, above the project `pkg/proj`, is a
    symbolic link to an absolute directory outside the repository at mode 0, so the extracted project's place cannot
    be told. The command stops with exit 2 and names the base revision and the path in it as a person writes it
    (`HEAD~2:pkg/proj`), never the temporary directory; main logged that the cycle check did not run and passed
    (exit 0)"""
    import subprocess
    locked = tmp_path / "locked"
    (locked / "inner").mkdir(parents=True)
    top = tmp_path / "T"
    top.mkdir()
    environment = {**os.environ, **GIT_ENVIRONMENT, "HOME": str(tmp_path)}

    def git(*argv):
        subprocess.run(["git", "-C", str(top), *argv], check=True, capture_output=True, env=environment)
    git("init", "-q")
    (top / "x.txt").write_text("x\n", encoding="utf-8")
    os.symlink(str(locked), top / "pkg")
    git("add", "-A")
    git("commit", "-qm", "A")
    os.unlink(top / "pkg")
    project = top / "pkg" / "proj"
    project.mkdir(parents=True)
    (project / "a.py").write_text("import b\n", encoding="utf-8")
    (project / "b.py").write_text("import a\n", encoding="utf-8")
    (project / "pyproject.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "B")
    (project / ".gitignore").write_text("*.log\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "C")
    monkeypatch.chdir(project)
    locked.chmod(0)
    try:
        try:
            os.stat(locked / "inner")
        except PermissionError:
            pass
        else:
            pytest.skip("the mode does not stop a search here (a root user)")
        code, out, err = run("check", ".", "--base", "HEAD~2")
    finally:
        locked.chmod(0o755)
    assert (code, out) == (2, ""), (code, out, err)
    assert err.strip().splitlines()[-1] == ("error: cannot access path: HEAD~2:pkg/proj (the directory pkg cannot be "
                                            "searched (Permission denied))"), err
