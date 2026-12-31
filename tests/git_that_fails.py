"""A git that fails in the calls a test names: a program named git, first on PATH, that does what the test says for a
call whose arguments hold a given text and hands every other call to the real git; and the harming of objects in a toy
repository. For the tests of a git that cannot answer (tests/test_git_runs.py, tests/test_commit_step_git_cannot_answer.py).
POSIX only (a shell script)."""
import os
import shlex
import shutil
import sys
import zlib
from pathlib import Path

import pytest

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="the git that fails is a shell script")

# The calls of the commit-time cycle step, each by a text only its arguments hold (separated by one blank each)
HEAD = "--verify --quiet HEAD^{commit} "
NAME = "--verify --quiet HEAD "
SYMBOLIC = "symbolic-ref --quiet HEAD "
REFLOG = " reflog exists "
PLACE = "--show-toplevel --show-prefix "
UNTRACKED = "--no-optional-locks ls-files -z --others "
TRACKED = "ls-files -z --cached "
DIFF = "--find-renames "
WORK = "--no-renames --no-ext-diff "
READ_TREE = " read-tree "
CHECKOUT = " checkout-index "
LINKS = " ls-tree "
SIZES = " cat-file --batch-check "
CONTENTS = " cat-file --batch "

WORDS = "fatal: the store of objects is gone"
SLEEP = 20  # how long a git that does not answer lasts: a bound, so that a caller without a limit is seen, not waited for



def says(words: str) -> str:
    """The call ends with status 128 and these words of git"""
    return f"echo {shlex.quote(words)} >&2; exit 128"


FAILS = says(WORDS)
KILLED = "kill -9 $$"
NOTHING = "exit 0"
ONE = "exit 1"
NO_TOOLS = "echo 'xcrun: error: missing DEVELOPER_DIR path: /no/such/place' >&2; exit 1"
FIRST_LINE = '"$real" "$@" | sed -n 1p; exit 0'
ALL_BUT_THE_LAST_LINE = '"$real" "$@" | sed \'$d\'; exit 0'
CUT = 'out=$("$real" "$@"); printf %s "${out%??}"; exit 0'  # without its last two characters and its last newline
NO_INTERPRETER = "#!/no/such/interpreter\n"
# The call is answered, and from the next one on the program is one whose interpreter is gone. It is put in the place of the
# stand-in, never written into it: the shell reads the stand-in while it runs
LOSES_ITS_INTERPRETER = ('printf "#!/no/such/interpreter\\n" > "$0.new"; /bin/chmod 755 "$0.new"; /bin/mv "$0.new" "$0"; '
                         'exec "$real" "$@"')


def hangs(pids: Path) -> str:
    """The call lasts SLEEP seconds and then ends with nothing said; its process number is written to pids"""
    return f"echo $$ >> {shlex.quote(str(pids))}; exec sleep {SLEEP}"


def git_that_fails(monkeypatch, place: Path, cases: dict) -> None:
    """From here on `git` on PATH is a script in place: {text of the arguments: what it does}"""
    place.mkdir(exist_ok=True)
    real = shutil.which("git")
    lines = ["#!/bin/sh", f"real={shlex.quote(real)}", 'case " $* " in']
    lines += [f"  *{shlex.quote(text)}*) {action} ;;" for text, action in cases.items()]
    program = place / "git"
    program.write_text("\n".join([*lines, "esac", 'exec "$real" "$@"', ""]), encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", os.pathsep.join([str(place), os.environ["PATH"]]))


# What git 2.20.1 says of `git diff --end-of-options` (measured, that git itself; exit status 129)
DIFF_USAGE = "usage: git diff [<options>] [<commit> [<commit>]] [--] [<path>...]"
UNKNOWN_OPTION = "Unknown option: --no-optional-locks"


def usage(words: str) -> str:
    """The call ends as git ends one with an option that it does not know: status 129, with these words"""
    return f"echo {shlex.quote(words)} >&2; exit 129"


def answers(words: str) -> str:
    """The call is answered with this one line"""
    return f"echo {shlex.quote(words)}; exit 0"


def _in_place_of_git(monkeypatch, place: Path, cases: dict, calls: Path = None) -> None:
    """From here on `git` on PATH is a script in place: {pattern of the shell for the arguments: what it does}. calls: the
    file to which it writes one line for each call that it hands to the real git, `<exit status> <arguments>`"""
    place.mkdir(exist_ok=True)
    real = shlex.quote(shutil.which("git"))
    handed = f'exec {real} "$@"' if calls is None else (
        f'{real} "$@"\nstatus=$?\necho "$status $*" >> {shlex.quote(str(calls))}\nexit $status')
    lines = ["#!/bin/sh", 'case " $* " in', *(f"  {pattern}) {action} ;;" for pattern, action in cases.items()),
             "esac", handed, ""]
    program = place / "git"
    program.write_text("\n".join(lines), encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", os.pathsep.join([str(place), os.environ["PATH"]]))


def git_as_2_20_1(monkeypatch, place: Path, calls: Path = None) -> None:
    """A git that does not know --end-of-options at `git diff` and ends with 129 there, as git 2.20.1 does (measured, that git
    itself). Nothing else is changed: every other call is answered by the real git, so a green run with it says nothing of the
    other questions: git 2.20.1 refuses the option at ls-tree, read-tree, rev-list, reflog, symbolic-ref, for-each-ref and
    ls-files too"""
    _in_place_of_git(monkeypatch, place, {'*" diff "*" --end-of-options "*': usage(DIFF_USAGE)}, calls)


def git_that_is_old(monkeypatch, place: Path, version: str = "2.11.0", calls: Path = None) -> None:
    """A MADE git: it calls itself version 2.11.0 and does not know --no-optional-locks. No such git was run; what it ends with
    and says is what git 2.54.0 gives for an option of its own that it does not know"""
    _in_place_of_git(monkeypatch, place, {'*" version "*': answers(f"git version {version}"),
                                          '*" --no-optional-locks "*': usage(UNKNOWN_OPTION)}, calls)


def git_written_down(monkeypatch, place: Path, calls: Path) -> None:
    """The real git, each call of it written to calls"""
    _in_place_of_git(monkeypatch, place, {}, calls)


def git_without_its_interpreter(monkeypatch, place: Path) -> None:
    """From here on the only git on PATH is one that is there and whose interpreter is gone: the system says "not found" of
    its start, as of a program that is not there"""
    place.mkdir(exist_ok=True)
    (place / "git").write_text(NO_INTERPRETER, encoding="utf-8")
    (place / "git").chmod(0o755)
    monkeypatch.setenv("PATH", str(place))


def search_gives(monkeypatch, found) -> None:
    """The search for a .git that stands on the way up (unsearchable.nearest_git) replaced: found(across) gives its answer or
    raises. A state made by hand: a .git that cannot be looked up counts as one that stands, and what makes the search itself
    fail, or meet the bound of a file system, needs more than a test's directory"""
    from headrace import git_state, unsearchable

    def nearest(where, across=False):
        return found(across)
    for module in (unsearchable, git_state):
        if hasattr(module, "nearest_git"):
            monkeypatch.setattr(module, "nearest_git", nearest)


def untold(across: bool) -> None:
    """For search_gives: whether a .git stands cannot be told"""
    raise PermissionError(13, "Permission denied")


def still_running(pids: Path) -> list:
    """The process numbers of pids whose process has not ended"""
    alive = []
    for pid in map(int, pids.read_text(encoding="utf-8").split()):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            continue
        alive.append(pid)
    return alive


def _loose(repo: Path, name: str) -> Path:
    """The file of a loose object of a toy repository, made writable"""
    found = repo / ".git" / "objects" / name[:2] / name[2:]
    assert found.is_file(), f"{name} is no loose object of the toy"
    found.chmod(0o644)
    return found


def _cut_in_half(file: Path) -> None:
    whole = file.read_bytes()
    assert len(zlib.decompress(whole)) > 40
    file.write_bytes(whole[:len(whole) // 2])


HARMS = {
    "removed": lambda file: file.unlink(),
    "overwritten": lambda file: file.write_bytes(b"not an object\n"),
    "emptied": lambda file: file.write_bytes(b""),
    "cut in half": _cut_in_half,
}


def harm(repo: Path, name: str, how: str) -> None:
    """Harm one object of the toy repository"""
    HARMS[how](_loose(repo, name))
