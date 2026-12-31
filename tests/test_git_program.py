"""Git is looked up on the search path only, never in the current directory (line R-B, part two, of the repair of
2026-12-12: finding 12-2 and the verifier's broader sites). A bare "git" handed to the system is found in the current
directory first on Windows, and on any system through an empty or relative entry of PATH, so a git program committed at
the root of a hostile repository ran at a plain command run there. host_programs holds the one lookup (absolute
entries of PATH only, as init already looked up headrace-mcp), and every place that starts git asks it.

No git runs here: subprocess.run and subprocess.Popen are replaced by recorders, and the "git" files the tests make are
never executed."""
import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

try:
    from headrace import host_programs
except ImportError:  # before the change there is no lookup: the tests then fail by their assertions
    host_programs = None

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "headrace"
GIT_NAME = "git.exe" if sys.platform == "win32" else "git"


def _program(directory: Path) -> Path:
    """A file named as git in directory, executable, never run"""
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / GIT_NAME
    target.write_text("not a program\n", encoding="utf-8")
    os.chmod(target, 0o755)
    return target


@pytest.fixture
def path_with_traps(tmp_path, monkeypatch):
    """A current directory and a relative directory that hold a git, and an absolute directory after them that holds the
    one to be found; PATH lists an empty entry, a relative one and the absolute one, in that order"""
    work = tmp_path / "repository"
    _program(work)
    _program(work / "bin")
    found = _program(tmp_path / "host" / "bin")
    monkeypatch.chdir(work)
    monkeypatch.setenv("PATH", os.pathsep.join(["", "bin", ".", str(found.parent)]))
    return found


def _hooks_at(root):
    """A GitHooks of root, made without asking git at its creation (its _find_git_dir would ask)"""
    from headrace import hooks
    made = hooks.GitHooks.__new__(hooks.GitHooks)
    made.project_path, made.git_failure, made._seconds = root, None, 60
    return made


class _Recorder:
    """subprocess.run and subprocess.Popen replaced: the program each call names, and a failure in place of a start"""

    def __init__(self, monkeypatch):
        self.programs = []
        monkeypatch.setattr(subprocess, "run", self._called)
        monkeypatch.setattr(subprocess, "Popen", self._called)

    def _called(self, args, *rest, **options):
        self.programs.append(options.get("executable") or args[0])
        raise FileNotFoundError(2, "recorded, not started")


def test_the_lookup_takes_the_first_absolute_entry_and_never_the_current_directory(path_with_traps):
    assert host_programs is not None, "headrace.host_programs holds the one lookup of a program on the search path"
    found = host_programs.git_program()
    assert found is not None and os.path.samefile(found, path_with_traps)


def test_without_git_on_an_absolute_entry_there_is_none(tmp_path, monkeypatch):
    _program(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join(["", "."]))
    assert host_programs is not None, "headrace.host_programs holds the one lookup of a program on the search path"
    assert host_programs.git_program() is None


def test_every_caller_starts_the_git_of_the_lookup(path_with_traps, tmp_path, monkeypatch):
    from headrace import cli_git, git_runs, git_state
    recorder = _Recorder(monkeypatch)
    with pytest.raises(OSError):
        cli_git.run_git(["status"], where=tmp_path)
    with pytest.raises(OSError):
        git_state._run_git(tmp_path, "rev-parse")
    assert _hooks_at(tmp_path)._git("a place", "rev-parse") is None
    with pytest.raises(OSError):
        git_runs.Contents(tmp_path, 60).content("0" * 40)
    assert len(recorder.programs) == 4
    assert all(os.path.isabs(program) and os.path.samefile(program, path_with_traps)
               for program in recorder.programs), recorder.programs


def test_without_git_every_caller_takes_its_road_of_git_not_available(tmp_path, monkeypatch):
    from headrace import cli_git, git_runs, git_state
    recorder = _Recorder(monkeypatch)
    monkeypatch.chdir(tmp_path)
    _program(tmp_path)
    monkeypatch.setenv("PATH", "")
    with pytest.raises(FileNotFoundError):
        cli_git.run_git(["status"], where=tmp_path)
    with pytest.raises(FileNotFoundError):
        git_state._run_git(tmp_path, "rev-parse")
    assert _hooks_at(tmp_path)._git("a place", "rev-parse") is None
    with pytest.raises(FileNotFoundError):
        git_runs.Contents(tmp_path, 60).content("0" * 40)
    assert recorder.programs == []  # nothing was started: no git on an absolute entry, and never "git" bare


def test_the_second_opinion_skips_relative_entries_on_windows(tmp_path, monkeypatch):
    from headrace import core_second_opinion_run
    monkeypatch.setattr(core_second_opinion_run, "_WINDOWS", True)
    work = tmp_path / "repository"
    trap = work / "bin"
    trap.mkdir(parents=True)
    (trap / "reviewer.EXE").write_text("never run\n", encoding="utf-8")
    host = tmp_path / "host"
    host.mkdir()
    (host / "reviewer.EXE").write_text("never run\n", encoding="utf-8")
    monkeypatch.chdir(work)
    monkeypatch.setenv("PATHEXT", ".EXE")
    monkeypatch.setenv("PATH", os.pathsep.join(["bin", str(host)]))
    found = core_second_opinion_run.program_of(["reviewer"], work)
    assert found is not None and os.path.samefile(found, host / "reviewer.EXE")


# The calls that start a program: a list whose first element is a string literal names the program bare
STARTERS = {"run", "Popen", "call", "check_call", "check_output"}


def _starts_a_bare_name(argument, function) -> bool:
    """The first argument of a start, or the list it is built from (one assignment back in the same function, or the
    left side of a +), begins with a string literal"""
    if isinstance(argument, ast.Name):
        bound = [node.value for node in ast.walk(function) if isinstance(node, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == argument.id for target in node.targets)]
        return any(_starts_a_bare_name(value, function) for value in bound)
    if isinstance(argument, ast.BinOp) and isinstance(argument.op, ast.Add):
        return _starts_a_bare_name(argument.left, function)
    if isinstance(argument, (ast.List, ast.Tuple)) and argument.elts:
        first = argument.elts[0]
        return isinstance(first, ast.Constant) and isinstance(first.value, str)
    return False


def bare_starts(source: str, module: str) -> list:
    tree = ast.parse(source)
    found = []
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
            continue
        for call in ast.walk(function):
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr in STARTERS
                    and isinstance(call.func.value, ast.Name) and call.func.value.id == "subprocess" and call.args
                    and _starts_a_bare_name(call.args[0], function)):
                found.append((module, call.lineno))
    return sorted(set(found))


def test_no_program_is_started_by_a_bare_name():
    found = []
    for path in sorted(PACKAGE.rglob("*.py")):
        found += bare_starts(path.read_text(encoding="utf-8"), path.relative_to(PACKAGE).as_posix())
    assert found == [], "start a program by the path host_programs gives, never by a bare name"


def test_the_finder_finds_each_form_of_a_bare_name():
    source = ("def a():\n    subprocess.run(['git', 'status'])\n"
              "def b(where):\n    cmd = ['git'] + ['-C', where]\n    subprocess.run(cmd, check=True)\n"
              "def c():\n    subprocess.Popen(('git', 'cat-file'))\n"
              "def d():\n    subprocess.run([git_program(), 'status']); subprocess.run([sys.executable, '-I'])\n"
              "def e(program):\n    subprocess.run([program, '/T'])\n")
    assert [line for _, line in bare_starts(source, "m.py")] == [2, 5, 7]


# --- After the independent look of 2026-12-12 (line R-B, part two)

def test_of_two_absolute_entries_the_first_is_found(tmp_path, monkeypatch):
    """The review's L2 (its mutant r02): PATH is read in its order, as the system reads it"""
    first, second = _program(tmp_path / "first"), _program(tmp_path / "second")
    monkeypatch.setenv("PATH", os.pathsep.join([str(first.parent), str(second.parent)]))
    assert host_programs is not None, "headrace.host_programs holds the one lookup of a program on the search path"
    found = host_programs.git_program()
    assert found is not None and os.path.samefile(found, first)


def test_with_path_unset_the_system_s_default_path_is_used(tmp_path, monkeypatch):
    """The review's L1: with PATH unset the system looks in its default path (os.defpath), and so does the lookup,
    its absolute entries only"""
    work = tmp_path / "repository"
    _program(work / "rel")
    found = _program(tmp_path / "system" / "bin")
    monkeypatch.chdir(work)
    monkeypatch.delenv("PATH", raising=False)
    monkeypatch.setattr(os, "defpath", os.pathsep.join(["", "rel", str(found.parent)]))
    assert host_programs is not None, "headrace.host_programs holds the one lookup of a program on the search path"
    program = host_programs.git_program()
    assert program is not None and os.path.samefile(program, found)


def test_a_set_but_empty_path_finds_nothing(tmp_path, monkeypatch):
    _program(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    assert host_programs is not None, "headrace.host_programs holds the one lookup of a program on the search path"
    assert host_programs.git_program() is None


@pytest.mark.skipif(sys.platform == "win32", reason="the execute bit (POSIX)")
def test_the_second_opinion_s_program_is_looked_up_alike_on_every_system(tmp_path, monkeypatch):
    """The review's M2: outside Windows the program of a second opinion was looked up with shutil.which, which takes an
    empty or relative entry of PATH, so a reviewer the repository holds ran in place of the host's. It is looked up
    as every program Headrace starts by its name is (host_programs): the absolute entries of PATH, in order"""
    from headrace import core_second_opinion_run
    monkeypatch.setattr(core_second_opinion_run, "_WINDOWS", False)
    work = tmp_path / "repository"
    for place in (work, work / "rel"):
        place.mkdir(parents=True, exist_ok=True)
        (place / "reviewer").write_text("never run\n", encoding="utf-8")
        os.chmod(place / "reviewer", 0o755)
    host = tmp_path / "host"
    host.mkdir()
    (host / "reviewer").write_text("never run\n", encoding="utf-8")
    os.chmod(host / "reviewer", 0o755)
    monkeypatch.chdir(work)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "rel", str(host)]))
    found = core_second_opinion_run.program_of(["reviewer"], work)
    assert found is not None and os.path.isabs(found) and os.path.samefile(found, host / "reviewer")
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "rel"]))
    assert core_second_opinion_run.program_of(["reviewer"], work) is None


def test_a_second_opinion_named_by_a_path_is_taken_as_the_rules_name_it(tmp_path, monkeypatch):
    """CONFIG.md, second_opinion.command: "a bare name is looked up on the host's search path, a name with a slash in
    the project directory"; an absolute name is taken as it is. Unchanged by the look"""
    from headrace import core_second_opinion_run
    work = tmp_path / "repository"
    (work / "tools").mkdir(parents=True)
    (work / "tools" / "reviewer").write_text("never run\n", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    found = core_second_opinion_run.program_of(["tools/reviewer"], work)
    assert found is not None and os.path.samefile(found, work / "tools" / "reviewer")
    absolute = str(work / "tools" / "reviewer")
    assert core_second_opinion_run.program_of([absolute], elsewhere) == absolute


# --- After the second look of 2026-12-17 (its L4, L6 and L9, the lead's rulings of that day) ---

def test_each_directory_is_tried_with_every_ending_before_the_next(tmp_path, monkeypatch):
    """The look's L4 (its mutant L04): Windows reads the search path directory by directory, each with every PATHEXT
    ending, so a program in the first directory wins over one in a later directory with an earlier ending"""
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "reviewer.EXE").write_text("never run\n", encoding="utf-8")
    (second / "reviewer").write_text("never run\n", encoding="utf-8")
    monkeypatch.setenv("PATH", os.pathsep.join([str(first), str(second)]))
    found = host_programs.command_on_path("reviewer", True, ("", ".EXE"))
    assert found is not None and os.path.samefile(found, first / "reviewer.EXE")


@pytest.mark.skipif(sys.platform == "win32", reason="the execute bit (POSIX)")
def test_a_directory_named_git_is_no_program(tmp_path, monkeypatch):
    """The look's L4 (its mutant L05): a directory named git on an absolute entry can be searched (its execute bit is
    set) but is no program: the lookup goes on to the next entry, and with none git is not found"""
    trap = tmp_path / "trap"
    (trap / GIT_NAME).mkdir(parents=True)
    found = _program(tmp_path / "host")
    monkeypatch.setenv("PATH", os.pathsep.join([str(trap), str(found.parent)]))
    program = host_programs.git_program()
    assert program is not None and os.path.samefile(program, found)
    monkeypatch.setenv("PATH", str(trap))
    assert host_programs.git_program() is None
    with pytest.raises(FileNotFoundError):
        host_programs.git_command()


@pytest.mark.skipif(sys.platform == "win32", reason="the execute bit (POSIX)")
def test_outside_windows_no_pathext_ending_is_added_to_the_opinion_s_program(tmp_path, monkeypatch):
    """The look's L4 (its mutant L06): PATHEXT is Windows' own; elsewhere reviewer.EXE is not the program reviewer"""
    from headrace import core_second_opinion_run
    monkeypatch.setattr(core_second_opinion_run, "_WINDOWS", False)
    host = tmp_path / "host"
    host.mkdir()
    (host / "reviewer.EXE").write_text("never run\n", encoding="utf-8")
    os.chmod(host / "reviewer.EXE", 0o755)
    monkeypatch.setenv("PATH", str(host))
    monkeypatch.setenv("PATHEXT", ".EXE")
    assert core_second_opinion_run.program_of(["reviewer"], tmp_path) is None


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="a directory that cannot be searched (POSIX, not root)")
def test_cannot_tell_examines_the_absolute_search_path_only(tmp_path, monkeypatch):
    """The look's L4 (its mutant L10): cannot_tell asks about the places the lookup reads, never the current directory:
    a current directory that cannot be searched does not make the opinion's program untellable"""
    from headrace import core_second_opinion_run
    monkeypatch.setattr(core_second_opinion_run, "_WINDOWS", False)
    host, work = tmp_path / "host", tmp_path / "work"
    host.mkdir()
    work.mkdir()
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", str(host)]))
    monkeypatch.chdir(work)
    work.chmod(0)
    try:
        told = core_second_opinion_run.cannot_tell(["reviewer"], tmp_path)
    finally:
        work.chmod(0o755)
    assert told is None


def test_the_default_path_s_relative_entries_are_never_searched_in_windows_form(monkeypatch):
    """The lead's ruling on the look's L6 (2026-12-17): with PATH unset the system's default path is searched, through
    the same absolute-only filter as PATH. On Windows os.defpath is ".;C:\\bin": its "." is never searched (the
    designer: "git from absolute PATH entries only ... closes a repository-local git"). Simulated with ntpath"""
    import ntpath
    import types
    windows_os = types.SimpleNamespace(environ={}, defpath=".;C:\\bin", pathsep=";", path=ntpath)
    monkeypatch.setattr(host_programs, "os", windows_os)
    assert host_programs.search_path() == ["C:\\bin"]
    windows_os.environ["PATH"] = ";.;bin;D:\\tools"
    assert host_programs.search_path() == ["D:\\tools"]


def test_with_pathext_unset_the_lookup_and_cannot_tell_look_at_the_same_names(tmp_path, monkeypatch):
    """The look's L9: on Windows with PATHEXT not set, program_of looked with the default endings and cannot_tell with
    none, so the two examined different files. One answer in host_programs gives both their endings"""
    from headrace import core_second_opinion_run, unsearchable
    monkeypatch.setattr(core_second_opinion_run, "_WINDOWS", True)
    monkeypatch.delenv("PATHEXT", raising=False)
    host = tmp_path / "host"
    host.mkdir()
    monkeypatch.setenv("PATH", str(host))
    looked, asked = [], []
    real_in = host_programs.command_in
    monkeypatch.setattr(host_programs, "command_in",
                        lambda place, name, windows: looked.append(os.path.join(place, name)) or real_in(place, name,
                                                                                                        windows))
    real_presence = unsearchable.presence
    monkeypatch.setattr(unsearchable, "presence", lambda place, project: asked.append(place) or real_presence(place,
                                                                                                              project))
    assert core_second_opinion_run.cannot_tell(["reviewer"], tmp_path) is None
    assert looked and sorted(asked) == sorted(looked)


def test_with_pathext_unset_windows_default_endings_are_tried(tmp_path, monkeypatch):
    """With PATHEXT not set, Windows tries its default endings (.COM;.EXE;.BAT;.CMD): reviewer finds reviewer.EXE"""
    from headrace import core_second_opinion_run
    monkeypatch.setattr(core_second_opinion_run, "_WINDOWS", True)
    monkeypatch.delenv("PATHEXT", raising=False)
    host = tmp_path / "host"
    host.mkdir()
    (host / "reviewer.EXE").write_text("never run\n", encoding="utf-8")
    monkeypatch.setenv("PATH", str(host))
    found = core_second_opinion_run.program_of(["reviewer"], tmp_path)
    assert found is not None and os.path.samefile(found, host / "reviewer.EXE")
