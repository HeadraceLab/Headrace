"""IT-3 (queue row IT-3 and the low rows AZL-51 and AZL-52): the places the one function of headrace.unsearchable did not
yet answer for. A place whose contents cannot be told (mode 0, a symbolic link that leads nowhere, a loop) is one
state however it came about, never read as absent nor as there."""
import ast
import contextlib
import errno
import io
import os
import stat
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

WAYS = ("mode 0", "a link that leads nowhere", "a link loop")


def run(*argv):
    """(exit code, standard output, standard error) of `headrace <argv>` in the current directory"""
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


def project(tmp_path) -> Path:
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    return root


@contextlib.contextmanager
def in_the_way(directory: Path, way: str):
    """directory in one of the three ways for the time of the block (mode 0 needs a directory that holds something)"""
    if way == "mode 0":
        directory.mkdir()
        (directory / "graph.json").write_text("{}", encoding="utf-8")
        directory.chmod(0)
        try:
            try:
                os.stat(directory / "x")
            except PermissionError:
                pass
            except OSError:
                pytest.skip("the mode does not stop a search here (a root user)")
            yield
        finally:
            directory.chmod(stat.S_IRWXU)
    else:
        os.symlink("nowhere" if way == "a link that leads nowhere" else directory.name, directory)
        yield


# --- the default of earlier versions in the three ways: moved to test_is_it_there_3_review.py (round 2, rulings 3 to
# 5: a link that leads nowhere and a loop are "not there", mode 0 cannot be told and exits 2 in every reader) ---


# --- the three handlers that catch an OSError around a reader that may raise CannotTell (an OSError since IT-2) ---
# No run of the row, the grid or the commit step with a directory in the three ways brings a CannotTell to them (a
# probe with sys.monitoring, IT-3's report): each is reached here by putting the state's error where its reader is

SENTENCE = "pkg cannot be read: the directory pkg cannot be searched (Permission denied)"


def _cannot_tell(*_args, **_kwargs):
    from headrace.unsearchable import CannotTell
    raise CannotTell(SENTENCE)


def test_a_path_of_a_tool_that_cannot_be_told_is_said_as_its_state_not_as_an_invalid_path(tmp_path, monkeypatch):
    """argument_resolver.relative_path and Arguments._path word an OSError as "invalid path: <reason>": a CannotTell
    there is the state's own sentence, as the Untold of the same state is"""
    from conformance.tool_calls import call
    from headrace import Headrace
    from headrace.tools import argument_resolver
    root = project(tmp_path)
    (root / "pkg").mkdir()
    (root / "pkg" / "bad.py").write_text("X = 1\n", encoding="utf-8")
    guard = Headrace(str(root))
    monkeypatch.setattr(argument_resolver, "_confined", _cannot_tell)
    assert argument_resolver.relative_path(guard, "pkg") == (None, SENTENCE)
    response, escaped = call(guard, "scan_project", {"path": "pkg"})
    text = response["result"]["content"][0]["text"]
    assert SENTENCE in text and "invalid path" not in text, text


def test_a_cannot_tell_in_the_commit_cycle_step_stops_the_command_as_every_state_does(tmp_path, monkeypatch):
    """cli_cycles._findings logs "did not run" for an OSError and checks on: a CannotTell (the state of a directory
    the step reads) stops pre-commit with its sentence and exit 2, as it did before CannotTell was an OSError"""
    import subprocess
    from headrace import cli_cycles
    root = project(tmp_path)
    (root / "src" / "b.py").write_text("X = 1\n", encoding="utf-8")
    environment = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                   "GIT_COMMITTER_EMAIL": "t@t"}
    for argv in (("init", "-q"), ("add", "-A"), ("commit", "-qm", "base")):
        subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True, env=environment)
    (root / "src" / "a.py").write_text("from src import b\n\n\ndef run():\n    return b.X\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, capture_output=True, env=environment)
    monkeypatch.chdir(root)
    monkeypatch.setattr(cli_cycles._Sides, "compared", _cannot_tell)
    code, out, err = run("pre-commit", "--staged")
    assert code == 2 and err.strip().splitlines()[-1] == f"error: {SENTENCE}", (code, out, err)


# --- the cost of the one function: core_baseline.baseline_state asks presence once per run, not once per file ---

def test_a_project_without_a_baseline_asks_whether_it_is_there_once_per_run(tmp_path, monkeypatch):
    """IT-2's D left it: a check of a project with no baseline file asked unsearchable.presence of the baseline's
    place for every checked file (463 calls on 453 files); an answer of absent is used again while the file is not
    found and the directory that would hold it can be looked up, so a run asks once, a directory on the way that
    turns into a state that cannot be told is said, and a baseline made later is seen"""
    from headrace import Headrace, unsearchable
    root = project(tmp_path)
    for number in range(30):
        (root / "src" / f"m{number}.py").write_text(f"X{number} = {number}\n", encoding="utf-8")
    asked = []
    original = unsearchable.presence
    monkeypatch.setattr(unsearchable, "presence", lambda path, base=None, follow=False: (
        asked.append(os.fspath(path)) if os.fspath(path).endswith("baseline.json") else None)
        or original(path, base, follow))
    guard = Headrace(str(root))
    monkeypatch.chdir(root)
    code, out, err = run("check", ".")
    assert code == 0 and len(asked) <= 1, (code, len(asked), out, err)
    checker = guard._checker
    assert checker.baseline_state() is None and checker.baseline_state() is None  # the second from what was kept
    (root / ".headrace").rename(root / "moved")
    os.symlink("nowhere", root / ".headrace")  # the way turned into a state that cannot be told: never the kept absent
    assert checker.baseline_state() == (".headrace/baseline.json", None, "cannot be read (the directory .headrace is a "
                                        f"symbolic link that leads nowhere ({os.strerror(errno.ENOENT)}))")
    os.unlink(root / ".headrace")
    (root / "moved").rename(root / ".headrace")
    (root / ".headrace" / "baseline.json").write_text("{}", encoding="utf-8")
    assert checker.baseline_state() is not None  # made after the first answer: seen at once


# --- AZL-51's rest: a .git/hooks that is a file ---

def test_a_hooks_directory_that_is_a_file_is_refused_by_install_and_holds_no_hook(tmp_path, monkeypatch):
    """`.git/hooks` a regular file (the link loop and the link that leads nowhere are held in test_is_it_there_states):
    whether a hook is there has an answer, no (nothing lies under a file), so status and uninstall say so with exit 0;
    install refuses with the system's reason and exit 1; the file is left as it was"""
    import subprocess
    root = project(tmp_path)
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    hooks = root / ".git" / "hooks"
    if hooks.exists():
        for entry in hooks.iterdir():
            entry.unlink()
        hooks.rmdir()
    hooks.write_text("not a directory\n", encoding="utf-8")
    monkeypatch.chdir(root)
    assert run("hooks", "status", "--path", ".") == (0, "no hooks of this tool are installed\n", "")
    code, out, err = run("hooks", "install", "--path", ".")
    assert (code, out.strip()) == (1, f"❌ cannot write the hooks directory: {os.strerror(errno.EEXIST)}"), (out, err)
    assert run("hooks", "uninstall", "--path", ".")[:2] == (0, "✅ no hooks to uninstall\n")
    assert hooks.read_text(encoding="utf-8") == "not a directory\n"


# --- AZL-52 (the lead's ruling: refused with its cause, so a limit): the target fits beside its directory, and
# neither form of the temporary name does ---

def _deep(base: Path, length: int) -> Path:
    """A directory under base whose absolute path is length characters long"""
    directory = Path(os.path.abspath(base))
    while len(str(directory)) < length:
        directory = directory / ("d" * min(200, length - len(str(directory)) - 1))
        directory.mkdir()
    return directory


def test_a_write_whose_temporary_name_does_not_fit_is_refused_and_changes_nothing(tmp_path):
    """The temporary file beside the target (safe_io._temporary_name: the target's name 14 characters longer, or 34
    characters) is longer than the system's path limit where the target is not: the write is refused with the
    system's words (File name too long) after the target's path, though it is the TEMPORARY name that does not fit,
    the target's own name fits (the review's L1); the file keeps its text, and nothing else is left in the directory
    or elsewhere. Listed in the limits; this pins the refusal, so a write that lost the file or said nothing fails
    here"""
    from headrace.enforcement import EnforcementLayer
    from headrace.safe_io import safe_write_text, write_text_in_dir
    try:
        limit = os.pathconf(str(tmp_path), "PC_PATH_MAX") - 1
    except (OSError, ValueError, AttributeError):
        pytest.skip("no path limit to reach")
    root = _deep(tmp_path, limit - 120)
    (root / "setup.py").write_text("", encoding="utf-8")
    directory = _deep(root, limit - len("/q.py") - 5)  # the target fits; q.py's own temporary form is 14 longer
    target = directory / "q.py"
    target.write_text("OLD = 1\n", encoding="utf-8")
    before = sorted(str(path) for path in tmp_path.rglob("*"))
    too_long = os.strerror(errno.ENAMETOOLONG)
    for write in (lambda: safe_write_text(root, target, "NEW = 2\n"), lambda: write_text_in_dir(directory, "q.py", "N\n")):
        with pytest.raises(OSError) as refused:
            write()
        assert refused.value.errno == errno.ENAMETOOLONG
    answer = EnforcementLayer(str(root)).safe_write(os.path.relpath(target, root), "NEW = 2\n", force=True)
    assert answer["success"] is False and answer["message"] == (
        f"write failed, original file unchanged: {os.path.relpath(target, root)} ({too_long})"), answer
    assert target.read_text(encoding="utf-8") == "OLD = 1\n"
    after = sorted(str(path) for path in tmp_path.rglob("*") if ".headrace" not in path.parts)
    assert after == [path for path in before if ".headrace" not in Path(path).parts]


# --- AZL-50 (the lead's ruling of 2026-12-04): the default graph whose whole path is longer than the system takes ---

@pytest.mark.skipif(sys.platform != "darwin", reason="measured on macOS, whose path limit is 1,024 bytes; on Linux "
                    "the limit is 4,096 bytes (utils.REFUSED_NAME_ERRNOS), where the same window lies near 4,070")
@pytest.mark.parametrize("named", ["as .", "absolutely"])
@pytest.mark.parametrize("argv", [("visualize", "{p}", "--source", "graph-json"), ("visualize", "{p}", "--type",
                                  "edge-types"), ("sync", "import", "--path", "{p}"), ("sync", "status", "--path", "{p}"),
                                  ("sync", "auto", "--path", "{p}"), ("sync", "auto", "--force", "--path", "{p}")])
def test_a_default_graph_path_longer_than_the_system_takes_is_one_answer_however_the_project_is_named(
        tmp_path, monkeypatch, argv, named):
    """A project of 1,000 characters, so that `.headrace/external-graph.json` makes 1,028: with the project named `.`
    the lookup was made of the short relative path and the reading failed as "cannot be parsed" (exit 1), while the
    absolute name gave the command line's form; sync import said "import failed" and sync status "cannot be examined"
    (exit 1 and 0). The designer's readings 5 and 7: a path whose state cannot be told is `cannot access path: <path>
    (<the state>)`, exit 2, a status command too"""
    root = _deep(tmp_path, 1000)
    (root / ".headrace").mkdir()
    monkeypatch.chdir(root)
    shown = "." if named == "as ." else str(root)
    code, out, err = run(*(part.format(p=shown) for part in argv))
    assert code == 2 and out == "", (code, out, err)
    assert err.strip().splitlines()[-1] == (f"error: cannot access path: .headrace/external-graph.json "
                                            f"({os.strerror(errno.ENAMETOOLONG)})"), err



# --- the rule of AZL-50: every command that reads the external graph asks the check before it reads ---

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
GRAPH_MODULES = ("graph_json", "sync")  # where the external graph is named and read
SEEDS = {"default_graph_json", "external_graph_path"}  # the place of the external graph
NOT_A_READ = {"resolve"}  # GraphJsonReader.resolve names the place and opens nothing (and Path.resolve shares its name)
CHECK = "graph_path_refused"


def _calls(function, modules):
    """(name, node) of each call in function, an attribute call on an imported module (json.load) left out, and each
    read of external_graph_path"""
    for node in ast.walk(function):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in modules:
                continue
            yield (func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")), node
        elif isinstance(node, ast.Attribute) and node.attr == "external_graph_path":
            yield node.attr, node


def _functions(module):
    tree = ast.parse((SRC / f"{module}.py").read_text(encoding="utf-8"))
    modules = {(alias.asname or alias.name).split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
               for alias in node.names}
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.setdefault(node.name, []).append((node, list(_calls(node, modules))))
    return found


def graph_readers():
    """The names of the functions of the graph modules that reach the external graph's place, by the syntax tree"""
    defined = {}
    for module in GRAPH_MODULES:
        for name, entries in _functions(module).items():
            defined.setdefault(name, []).extend(called for _, calls in entries for called, _ in calls)
    readers = set(SEEDS)
    while True:
        new = {name for name, called in defined.items() if name not in readers | NOT_A_READ | SEEDS
               and set(called) & (readers - NOT_A_READ)}
        if not new:
            return readers - NOT_A_READ
        readers |= new


def _asked_before(function, node, parents) -> bool:
    """Whether a statement before node, in its block or an enclosing one, calls the check"""
    child = node
    while child is not function:
        parent = parents[id(child)]
        for field in ("body", "orelse", "finalbody", "handlers"):
            block = getattr(parent, field, None)
            if isinstance(block, list) and child in block:
                if any(isinstance(inner, ast.Call) and getattr(inner.func, "id", "") == CHECK
                       for statement in block[:block.index(child)] for inner in ast.walk(statement)):
                    return True
        child = parent
    return False


def unasked_reads():
    """(module, function, the read) of each command-line function that reads the external graph (directly or through
    a function of its module) before it asks the check; also the command functions found, as a control"""
    readers, unasked, reading = graph_readers(), [], set()
    for path in sorted(SRC.glob("cli*.py")):
        local = _functions(path.stem)
        reaches = {name for name, entries in local.items() if name != CHECK
                   and any(called in readers for _, calls in entries for called, _ in calls)}
        while True:
            new = {name for name, entries in local.items() if name not in reaches | {CHECK}
                   and any(called in reaches for _, calls in entries for called, _ in calls)}
            if not new:
                break
            reaches |= new
        called_locally = {called for entries in local.values() for _, calls in entries for called, _ in calls}
        for name in sorted(reaches - called_locally):  # the roots: no function of the module calls them
            for function, calls in local[name]:
                parents = {id(child): parent for parent in ast.walk(function) for child in ast.iter_child_nodes(parent)}
                reading.add(name)
                unasked += [(path.stem, name, called) for called, node in calls
                            if called in readers | reaches and not _asked_before(function, node, parents)]
    return unasked, reading


def test_every_command_that_reads_the_external_graph_asks_the_check_before_it_reads():
    """The rule of AZL-50 (the lead's ruling of 2026-12-04): a command of the command line that reads the external
    graph asks cli_graph.graph_path_refused first, in a statement before the read, so a name the system refuses is said as
    `cannot access path` with exit 2. The readers are found by the syntax tree of graph_json and sync"""
    unasked, reading = unasked_reads()
    assert {"cmd_sync", "cmd_visualize"} <= reading, reading  # the control: the scan finds the known readers
    assert unasked == [], "ask graph_path_refused before the read"
