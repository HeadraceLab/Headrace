"""The names a Python package gives in a staged check, while git cannot give the package's file (ledger row N-429, cell P6
of the line "a git that cannot answer"). The check judges what is staged; where git did not give it, the file on the disk
stood in without a word, and a forbidden import passed ("check passed", exit 0) or a valid commit was refused. Now ("Take
(a)", the designer, 2026-12-26): every file of the commit is still checked, every finding that does not rest on the unread
names is given, one error line stands last, and the exit status is 1. The names of a package whose file git did not give
are unknown: the disk's file is not read in its place.

What git did answer keeps its answer: tests/test_staged_package_names.py."""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from headrace import children, git_runs

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from git_that_fails import (CONTENTS, CUT, FAILS, KILLED, LOSES_ITS_INTERPRETER, NOTHING, SLEEP, WORDS, git_that_fails,
                            hangs, harm, posix_only, says, search_gives, still_running, untold)
from test_command_line_git_cannot_answer import _run

pytestmark = posix_only
INIT, NAMES = "app/lowpkg/__init__.py", "app/lowpkg/names.py"
LISTING = " ls-files --stage -z "
BINDS_F = "def f():\n    return 1\n"
STAGED = "error: cannot read the staged content: "
FORBIDDEN = "dependency from the 'low' layer on the 'rest' layer is forbidden"
OF_F = f"{FORBIDDEN} (from .lowpkg import f)"
LIMIT = "git failed: it did not answer within 3 seconds"
NO_STEP = "dependency_cycles:\n  enabled: false\n"
LAYERS = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/lowpkg/names.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
forbidden_packages: [requests]
"""
FAILURES = pytest.mark.parametrize("action, reason", [(FAILS, f"git failed: {WORDS}"),
                                                      (KILLED, "git failed: it was ended by signal 9")],
                                   ids=["128", "a signal"])
SHORT = 'read name; printf "%s blob 40\\nshort" "$name"; exit 0'


def _repo(root, rules=LAYERS + NO_STEP, init="", disk=BINDS_F):
    """The index's package file holds init and the disk's, not staged, disk; `from .lowpkg import f` is staged"""
    write(root, {".headrace/rules.yaml": rules, ".gitignore": ".headrace/cache/\n", "app/__init__.py": "", INIT: init,
                 NAMES: "g = 1\n", "app/low_b.py": "X = 1\n"})
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    write(root, {"app/low_b.py": "from .lowpkg import f\n", INIT: disk})
    git(root, "add", "app/low_b.py")
    return root


@pytest.fixture
def repo(tmp_path, git_env):  # noqa: F811
    return _repo(tmp_path / "repo")


def _child_env() -> dict:
    """The environment of a program started here: this source, also where the package is not installed"""
    return dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))


def _pre_commit(monkeypatch, capsys, repo, *form):
    return _run(monkeypatch, capsys, repo, "pre-commit", *(form or ("--staged",)))


def _refused(monkeypatch, capsys, repo, reason):
    """The commit is refused with one error line, whatever else is said; the output"""
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert (code, err) == (1, STAGED + reason), (out, err)
    assert "check passed" not in out, out
    return out


def _of_the_names(tmp_path, action) -> dict:
    """The stand-in's cases for this reader's own cat-file --batch, whose words two other calls of the command have too: the
    one that comes after the listing"""
    mark = tmp_path / "listed"
    return {LISTING: f': > "{mark}"; exec "$real" "$@"',
            CONTENTS: f'if [ -e "{mark}" ]; then {action}; fi; exec "$real" "$@"'}


def _calls(tmp_path, monkeypatch):
    """Every call of git is written to the file given back"""
    log = tmp_path / "calls"
    git_that_fails(monkeypatch, tmp_path / "bin", {" ": f'echo " $* " >> "{log}"; exec "$real" "$@"'})
    return log


def test_the_control(repo, monkeypatch, capsys):
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert code == 1 and OF_F in out and err == "", (out, err)


# ---------- git gives no answer ----------

@FAILURES
def test_a_listing_that_fails_refuses_the_commit(repo, tmp_path, monkeypatch, capsys, action, reason):
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: action})
    out = _refused(monkeypatch, capsys, repo, reason)
    assert FORBIDDEN not in out, "what the names would say is not known"


@FAILURES
def test_contents_that_fail_refuse_the_commit(repo, tmp_path, monkeypatch, capsys, action, reason):
    git_that_fails(monkeypatch, tmp_path / "bin", _of_the_names(tmp_path, action))
    assert FORBIDDEN not in _refused(monkeypatch, capsys, repo, reason)


@pytest.mark.parametrize("call", ["the listing", "the contents"])
def test_the_limit_binds_both_calls_and_no_child_is_left(repo, tmp_path, monkeypatch, capsys, call):
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "3")
    action = hangs(tmp_path / "pids")
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: action} if call == "the listing"
                   else _of_the_names(tmp_path, action))
    _refused(monkeypatch, capsys, repo, LIMIT)
    assert still_running(tmp_path / "pids") == []
    names = {thread.name for thread in threading.enumerate()}
    assert names & {"headrace-child-answer", "headrace-child-reader"} == set(), "no thread outlives the call it reads for"


@pytest.mark.parametrize("before", [CONTENTS, LISTING], ids=["the listing", "the contents"])
@pytest.mark.parametrize("action, reason", [
    ('/bin/chmod 644 "$0"; exec "$real" "$@"', "Permission denied"),
    (LOSES_ITS_INTERPRETER, "No such file or directory")], ids=["no execute bit", "no interpreter"])
def test_a_git_that_cannot_be_started_for_one_call_alone(repo, tmp_path, monkeypatch, capsys, before, action, reason):
    """The stand-in takes its own execute bit away in the call before, or its interpreter; the words are those of the staged
    read. A git whose interpreter is gone is there: "the git command was not found" would be a false reason"""
    git_that_fails(monkeypatch, tmp_path / "bin", {before: action})
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert (code, err) == (1, f"error: cannot start git: {reason}"), (out, err)
    assert "check passed" not in out and FORBIDDEN not in out, out


# ---------- git says "not a git repository" in the middle of the command: is a repository absent? ----------

def test_a_repository_the_environment_names_and_git_loses_is_not_absent(repo, tmp_path, monkeypatch, capsys):
    """No .git stands in the project or above it, and GIT_DIR names the repository, which goes away after the first questions
    of the command. The file on the disk stood in, and the commit passed with no word"""
    store = (repo / ".git").rename(tmp_path / "store.git")
    for key, value in {"GIT_DIR": store, "GIT_WORK_TREE": repo, "GIT_CEILING_DIRECTORIES": tmp_path}.items():
        monkeypatch.setenv(key, str(value))
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert code == 1 and OF_F in out and err == "", (out, err)  # the control: git answers
    words = f"fatal: not a git repository: '{store}'"
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: says(words)})
    assert FORBIDDEN not in _refused(monkeypatch, capsys, repo, f"git failed: {words}")


@pytest.mark.parametrize("found", [untold, lambda across: "../.git" if across else None],
                         ids=["it cannot be told", "past the bound of the file system"])
def test_a_repository_that_may_stand_is_not_absent(repo, tmp_path, monkeypatch, capsys, found):
    """The search for a .git meets an error, or finds one only where GIT_DISCOVERY_ACROSS_FILESYSTEM lets git look: both read
    as "none stands". The states are made by hand"""
    monkeypatch.setenv("GIT_DISCOVERY_ACROSS_FILESYSTEM", "1")
    search_gives(monkeypatch, found)
    words = "fatal: not a git repository (or any of the parent directories): .git"
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: says(words)})
    assert FORBIDDEN not in _refused(monkeypatch, capsys, repo, f"git failed: {words}")


# ---------- git's answer is not whole ----------

@pytest.mark.parametrize("action", [NOTHING, SHORT], ids=["nothing", "a part"])
def test_contents_that_come_back_short_refuse_the_commit(repo, tmp_path, monkeypatch, capsys, action):
    git_that_fails(monkeypatch, tmp_path / "bin", _of_the_names(tmp_path, action))
    _refused(monkeypatch, capsys, repo, "git did not give every content it was asked for")


def test_a_git_that_gives_a_short_answer_and_goes_on_is_not_waited_for(repo, tmp_path, monkeypatch, capsys):
    """Its line is of no form, and it does not end: the limit of time is far away"""
    goes_on = f'echo $$ >> "{tmp_path / "pids"}"; read name; echo "no such form"; exec sleep {SLEEP}'
    git_that_fails(monkeypatch, tmp_path / "bin", _of_the_names(tmp_path, goes_on))
    _refused(monkeypatch, capsys, repo, "git did not give every content it was asked for")
    assert still_running(tmp_path / "pids") == []


def test_the_limit_is_of_each_content_and_not_of_the_process(repo, tmp_path, monkeypatch, capsys):
    """Two packages, whose contents take 3 seconds each, under a limit of 5: both are given, by one git"""
    write(repo, {"app/lowtwo/__init__.py": "t = 2\n"})
    git(repo, "add", "app/lowtwo")
    git(repo, "commit", "-q", "-m", "one more", "--", "app/lowtwo")
    write(repo, {"app/low_b.py": "from .lowtwo import f\nfrom .lowpkg import f\n"})
    git(repo, "add", "app/low_b.py")
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "5")
    slow = (f'echo $$ >> "{tmp_path / "pids"}"; while read name; do sleep 3; echo "$name" >> "{tmp_path / "asked"}"; '
            'echo "$name" | "$real" "$@"; done; exit 0')
    git_that_fails(monkeypatch, tmp_path / "bin", _of_the_names(tmp_path, slow))
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert code == 1 and OF_F in out and err == "", (out, err)
    assert len((tmp_path / "asked").read_text(encoding="utf-8").split()) == 2
    assert len((tmp_path / "pids").read_text(encoding="utf-8").split()) == 1


def test_an_interrupt_ends_the_git_of_the_contents(repo, tmp_path, monkeypatch):
    """git in a session of its own does not get the terminal's interrupt. No signal is sent here: the wait for the answer
    raises what an interrupt raises there, once the stand-in runs"""
    pids = tmp_path / "pids"
    git_that_fails(monkeypatch, tmp_path / "bin", {CONTENTS: hangs(pids)})

    def interrupted(proc, read, deadline):
        until = time.monotonic() + 10
        while not (pids.is_file() and pids.read_text(encoding="utf-8")) and time.monotonic() < until:
            time.sleep(0.01)
        raise KeyboardInterrupt
    monkeypatch.setattr(children, "read_within", interrupted)
    with pytest.raises(KeyboardInterrupt):
        git_runs.Contents(repo, 60).content("0" * 40)
    assert pids.read_text(encoding="utf-8") and still_running(pids) == []


@pytest.mark.parametrize("how", ["removed", "overwritten", "emptied"])
def test_an_object_git_calls_missing_refuses_the_commit_and_is_named(tmp_path, git_env, monkeypatch, capsys, how):  # noqa: F811
    repo = _repo(tmp_path / "repo", init="g = 1  # the index's own\n")
    harm(repo, git(repo, "rev-parse", f":{INIT}").strip(), how)
    out = _refused(monkeypatch, capsys, repo, f"git cannot give the content of {INIT} in the index")
    assert FORBIDDEN not in out, out


def test_an_object_cut_in_half_has_git_s_words(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _repo(tmp_path / "repo", init="".join(f"X{n} = {n}\n" for n in range(200)))
    harm(repo, git(repo, "rev-parse", f":{INIT}").strip(), "cut in half")
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert code == 1 and err.startswith(f"{STAGED}git failed: ") and "\n" not in err, (out, err)
    assert "check passed" not in out and FORBIDDEN not in out, out


def test_a_listing_cut_inside_a_record_refuses_the_commit(repo, tmp_path, monkeypatch, capsys):
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: CUT})
    _refused(monkeypatch, capsys, repo, "git's list of the staged files is cut short")


@pytest.mark.parametrize("action", [NOTHING, 'printf "100644 %040d 0\\tanother.py\\0" 0; exit 0'],
                         ids=["empty", "between two records"])
def test_the_stated_limit_a_list_that_ends_between_its_records(repo, tmp_path, monkeypatch, capsys, action):
    """With exit status 0 it cannot be told from a whole one: the finding of the input is lost there, as before. The
    documents state it (CONFIG.md, section 16)"""
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: action})
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert code == 0 and "check passed" in out and err == "", (out, err)


# ---------- no finding rests on the disk's file, and no other finding is lost ----------

@pytest.mark.parametrize("cases", [lambda place: {LISTING: FAILS}, lambda place: _of_the_names(place, FAILS)],
                         ids=["the listing", "the contents"])
def test_no_finding_is_made_from_the_disk_s_file(tmp_path, git_env, monkeypatch, capsys, cases):  # noqa: F811
    """The other way round: the index's file binds f and the disk's does not. "Forbidden" was the untrue reason of a commit
    in which nothing is wrong"""
    repo = _repo(tmp_path / "repo", init=BINDS_F, disk="")
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert code == 0 and err == "", out
    git_that_fails(monkeypatch, tmp_path / "bin", cases(tmp_path))
    assert FORBIDDEN not in _refused(monkeypatch, capsys, repo, f"git failed: {WORDS}")


def test_the_files_after_the_failure_are_checked_and_the_error_line_is_the_last(repo, tmp_path, monkeypatch, capsys):
    """app/low_b.py asks for the names first; the closing line counts the file that has a finding, and the line on git
    comes after it"""
    write(repo, {"app/low_z.py": "import requests\nfrom . import rest_a\n", "app/rest_a.py": "R = 1\n"})
    git(repo, "add", "app/low_z.py", "app/rest_a.py")
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: FAILS})
    out = _refused(monkeypatch, capsys, repo, f"git failed: {WORDS}")
    assert "requests" in out and f"{FORBIDDEN} (from . import rest_a)" in out and OF_F not in out, out
    assert "check did not pass: 1 file does not pass (app/low_z.py)" in out, out
    done = subprocess.run([sys.executable, "-m", "headrace.cli", "pre-commit", "--staged"], cwd=repo, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, env=_child_env())
    lines = done.stdout.decode("utf-8").splitlines()
    assert done.returncode == 1 and lines[-1] == f"{STAGED}git failed: {WORDS}", lines


def test_a_finding_that_needs_no_names_is_given(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The package's file and the path of a module not yet written lie in one layer: the import goes there whatever the
    package binds"""
    rules = LAYERS.replace("app/lowpkg/__init__.py, app/lowpkg/names.py, ", "") + NO_STEP
    repo = _repo(tmp_path / "repo", rules=rules)
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: FAILS})
    assert OF_F in _refused(monkeypatch, capsys, repo, f"git failed: {WORDS}")


KNOWN = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/lowpkg/names.py]
  - name: top
    pattern: app/low_*.py
    forbidden_dependencies: [low]
  - name: rest
    pattern: app/**
"""


@pytest.mark.parametrize("name, known", [("f", True), ("h", False)])
def test_a_name_of_a_file_that_git_gave_is_known(tmp_path, git_env, monkeypatch, capsys, name, known):  # noqa: F811
    """The package binds f itself and star-imports names.py, whose content git calls missing: f is the package's own
    whatever names.py holds, and of any other name nothing is known."""
    repo = _repo(tmp_path / "repo", rules=KNOWN + NO_STEP, init=BINDS_F + "from .names import *\n", disk="")
    write(repo, {"app/low_b.py": f"from .lowpkg import {name}\n"})
    git(repo, "add", "app/low_b.py")
    harm(repo, git(repo, "rev-parse", f":{NAMES}").strip(), "removed")
    out = _refused(monkeypatch, capsys, repo, f"git cannot give the content of {NAMES} in the index")
    assert ("dependency from the 'top' layer on the 'low' layer is forbidden" in out) is known, out


def test_several_failures_are_one_line(repo, tmp_path, monkeypatch, capsys):
    """Three packages are asked for, two of their objects are gone, and the first is named"""
    write(repo, {"app/lowtwo/__init__.py": "t = 2\n", "app/lowsix/__init__.py": "s = 6\n"})
    git(repo, "add", "-A", "app/lowtwo", "app/lowsix")
    git(repo, "commit", "-q", "-m", "two more", "--", "app/lowtwo", "app/lowsix")
    write(repo, {"app/low_b.py": "from .lowtwo import f\nfrom .lowsix import f\nfrom .lowpkg import f\n"})
    git(repo, "add", "app/low_b.py")
    for package in ("lowtwo", "lowsix"):
        harm(repo, git(repo, "rev-parse", f":app/{package}/__init__.py").strip(), "removed")
    out = _refused(monkeypatch, capsys, repo, "git cannot give the content of app/lowtwo/__init__.py in the index")
    assert OF_F in out, "the third package's file was given, and its finding stands"


# ---------- a real state, the hook, and what is not asked ----------

@pytest.mark.parametrize("rules, step", [(LAYERS + NO_STEP, False), (LAYERS, True)], ids=["without the step", "the defaults"])
def test_a_partial_clone_whose_origin_is_gone(tmp_path, git_env, monkeypatch, capsys, rules, step):  # noqa: F811
    """No stand-in and no damage: the clone never fetched the package's file, and the one on the disk is another"""
    origin = _repo(tmp_path / "origin", rules=rules, init="g = 1  # the index's own\n")
    (tmp_path / "empty.gitconfig").write_text("[uploadpack]\n\tallowFilter = true\n\tallowAnySHA1InWant = true\n",
                                              encoding="utf-8")
    git(tmp_path, "clone", "-q", "--no-local", "--no-checkout", "--filter=blob:none", f"file://{origin}",
        str(tmp_path / "clone"))
    origin.rename(tmp_path / "moved")
    clone = tmp_path / "clone"
    git(clone, "read-tree", "HEAD")
    write(clone, {".headrace/rules.yaml": rules, ".gitignore": ".headrace/cache/\n", "app/__init__.py": "", INIT: BINDS_F,
                  NAMES: "g = 1\n", "app/low_b.py": "from .lowpkg import f\n"})
    git(clone, "add", "app/low_b.py")
    code, out, err = _pre_commit(monkeypatch, capsys, clone)
    assert code == 1 and err.startswith(f"{STAGED}git failed: ") and "\n" not in err, (out, err)
    assert "check passed" not in out and FORBIDDEN not in out, out
    assert ("the dependency cycle check of this commit did not run: " in out) is step, out


def test_the_installed_hook_says_it_and_refuses(repo, tmp_path, monkeypatch, capsys):
    assert _run(monkeypatch, capsys, repo, "hooks", "install")[0] == 0
    git_that_fails(monkeypatch, tmp_path / "bin", {LISTING: FAILS})
    done = subprocess.run([str(repo / ".git" / "hooks" / "pre-commit")], cwd=repo, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, env=_child_env())
    said = done.stdout.decode("utf-8")
    assert done.returncode != 0 and said.splitlines()[-1] == f"{STAGED}git failed: {WORDS}", said
    assert "check passed" not in said, said


def test_a_commit_that_needs_no_names_asks_for_none(repo, tmp_path, monkeypatch, capsys):
    write(repo, {"app/low_b.py": "X = 2\n"})
    git(repo, "add", "app/low_b.py")
    log = _calls(tmp_path, monkeypatch)
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert code == 0 and "check passed" in out and err == "", (out, err)
    assert LISTING not in log.read_text(encoding="utf-8")


def test_the_working_tree_s_check_asks_the_disk(repo, tmp_path, monkeypatch, capsys):
    write(repo, {"app/low_b.py": "from .lowpkg import f\nY = 1\n", INIT: ""})
    log = _calls(tmp_path, monkeypatch)
    code, out, err = _run(monkeypatch, capsys, repo, "pre-commit")
    assert code == 1 and OF_F in out and err == "", (out, err)
    assert LISTING not in log.read_text(encoding="utf-8")


def test_a_git_that_says_much_beside_its_answer_is_read_to_the_end(repo, tmp_path, monkeypatch, capsys):
    """More on standard error than a pipe holds, before the first content: it is read while the answer is waited for"""
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "20")
    loud = 'head -c 300000 /dev/zero | tr "\\0" "w" >&2; exec "$real" "$@"'
    git_that_fails(monkeypatch, tmp_path / "bin", _of_the_names(tmp_path, loud))
    code, out, err = _pre_commit(monkeypatch, capsys, repo)
    assert code == 1 and OF_F in out and err == "", (out, err)
