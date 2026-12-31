"""The one runner of git (headrace.git_runs): git's answer whole, or a failure that says why; what a call that is bound by
the limit has and one that is not yet has not; the reading of the limit's variable; and the reader of objects, which says
which it met, an object git did not give or a git that gave no answer."""
import os
import shlex
import subprocess
import sys
import threading
import time

import pytest

from headrace import children, cli_git, git_runs
from headrace.repository_files import OverCap

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from git_that_fails import (ALL_BUT_THE_LAST_LINE, CONTENTS, CUT, FAILS, KILLED, NO_TOOLS, NOTHING, SIZES, SLEEP, WORDS,
                            git_that_fails, hangs, harm, posix_only, still_running)

pytestmark = posix_only
QUESTION = ["rev-parse", "--is-inside-work-tree"]
ASKED = "rev-parse --is-inside-work-tree"


@pytest.fixture
def repo(tmp_path, git_env):  # noqa: F811
    root = tmp_path / "repo"
    root.mkdir()
    for name, text in (("a.py", "A = 1\n" * 20), ("b.py", "B = 1\n" * 20), ("empty.py", "")):
        (root / name).write_text(text, encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def _failed(repo, **limits):
    with pytest.raises(subprocess.CalledProcessError) as raised:
        git_runs.git_answer(QUESTION, repo, **limits)
    return raised.value


BOUND = {"seconds": 60.0, "cap": 1000}


@pytest.mark.parametrize("limits", [{}, BOUND], ids=["not yet bound", "bound"])
def test_the_answer_is_what_git_printed(repo, limits):
    assert git_runs.git_answer(QUESTION, repo, **limits) == b"true\n"


@pytest.mark.parametrize("limits", [{}, BOUND], ids=["not yet bound", "bound"])
@pytest.mark.parametrize("action, status, why", [
    (FAILS, 128, WORDS), (KILLED, -9, "it was ended by signal 9"), ("exit 3", 3, "exit status 3"),
    ("echo 'warning: something' >&2; kill -9 $$", -9, "it was ended by signal 9"),
    (NO_TOOLS, 1, "xcrun: error: missing DEVELOPER_DIR path: /no/such/place"),
    ("echo 'hint: x' >&2; echo 'error: y' >&2; echo 'fatal: z' >&2; exit 1", 1, "error: y"),
], ids=["its line", "a signal", "no word", "a signal after a warning", "no developer tools", "the first failure"])
def test_every_other_end_is_a_failure_with_its_reason(repo, tmp_path, monkeypatch, limits, action, status, why):
    git_that_fails(monkeypatch, tmp_path / "bin", {ASKED: action})
    failed = _failed(repo, **limits)
    assert failed.returncode == status and git_runs.failure(failed) == why
    assert str(failed) == f"git failed: {why}"


def test_the_limit_is_a_failure_that_names_it_and_no_child_is_left(repo, tmp_path, monkeypatch):
    git_that_fails(monkeypatch, tmp_path / "bin", {ASKED: hangs(tmp_path / "pids")})
    failed = _failed(repo, seconds=1.5, cap=1000)
    assert failed.returncode is None and git_runs.failure(failed) == "it did not answer within 1.5 seconds"
    assert still_running(tmp_path / "pids") == []


def test_an_answer_over_its_cap_is_a_failure(repo):
    assert git_runs.failure(_failed(repo, seconds=60.0, cap=3)) == "its answer is longer than 3 bytes"
    assert git_runs.git_answer(QUESTION, repo, seconds=60.0, cap=5) == b"true\n"


def test_a_line_pushed_out_by_warnings_is_still_a_failure(repo, tmp_path, monkeypatch):
    """The head of git's messages is kept for a call that is bound; the status decides, not the words"""
    many = children.ERR_HEAD_BYTES // 20 + 1
    git_that_fails(monkeypatch, tmp_path / "bin", {ASKED: f"i=0; while [ $i -lt {many} ]; do echo 'warning: one more "
                                                          f"of them' >&2; i=$((i+1)); done; {FAILS}"})
    failed = _failed(repo, **BOUND)
    assert failed.returncode == 128 and git_runs.failure(failed).startswith("warning: ")
    assert git_runs.failure(_failed(repo)) == WORDS  # a call not yet bound keeps every word, as it did


@pytest.mark.parametrize("limits", [{}, BOUND], ids=["not yet bound", "bound"])
def test_an_answer_not_read_to_its_end_is_a_failure(repo, tmp_path, monkeypatch, limits):
    """git ended with 0 and a process it left behind still holds its output: more may have been to come"""
    git_that_fails(monkeypatch, tmp_path / "bin", {ASKED: "echo true; sleep 6 & exit 0"})
    assert git_runs.failure(_failed(repo, **limits)) == "its answer could not be read to its end"


@pytest.mark.parametrize("limits", [{}, BOUND], ids=["not yet bound", "bound"])
def test_git_does_not_read_this_process_s_standard_input(repo, tmp_path, monkeypatch, limits):
    git_that_fails(monkeypatch, tmp_path / "bin", {ASKED: 'cat > "$SEEN"; echo true; exit 0'})
    monkeypatch.setenv("SEEN", str(tmp_path / "seen"))
    ours, (read, write) = os.dup(0), os.pipe()
    os.write(write, b"typed by the person")
    os.close(write)
    os.dup2(read, 0)
    try:
        assert git_runs.git_answer(QUESTION, repo, **limits) == b"true\n"
    finally:
        os.dup2(ours, 0)
        os.close(ours)
        os.close(read)
    assert (tmp_path / "seen").read_bytes() == b""


def test_a_git_that_is_not_there_or_cannot_be_started_is_an_oserror(repo, tmp_path, monkeypatch):
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "git").write_text("#!/no/such/interpreter\n", encoding="utf-8")
    (broken / "git").chmod(0o755)
    monkeypatch.setenv("PATH", str(broken))
    with pytest.raises(FileNotFoundError):
        git_runs.git_answer(QUESTION, repo)

    def refused(*args, **named):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(children, "start", refused)
    with pytest.raises(PermissionError) as raised:
        git_runs.git_answer(QUESTION, repo, **BOUND)
    assert raised.value.strerror == "Permission denied"
    monkeypatch.setenv("PATH", "")
    with pytest.raises(FileNotFoundError):
        git_runs.git_answer(QUESTION, repo)


@pytest.mark.parametrize("status, stderr, expected", [
    (128, b"fatal: not a git repository (or any of the parent directories): .git\n", True),
    (128, b"warning: x\nfatal: not a git repository: (null)\n", True),
    (128, b"fatal: not a git repository: '/x/y'\n", True),
    (1, b"fatal: not a git repository (or any of the parent directories): .git\n", False),
    (129, b"warning: Not a git repository. Use --no-index to compare two paths\n", False),
    (128, b"fatal: detected dubious ownership in repository at '/x/not a git repository'\n", False),
    (128, b"", False)],
    ids=["none around", "its directory gone", "GIT_DIR", "another status", "a diff", "a refused owner", "no word"])
def test_no_repository_is_git_s_status_128_and_its_line(status, stderr, expected):
    assert git_runs.no_repository(subprocess.CalledProcessError(status, ["git"], b"", stderr)) is expected


# The process group is asked of the interpreter that runs the tests: a slim Linux container has no `ps`
GROUP = f"{shlex.quote(sys.executable)} -I -c 'import os, sys; print(os.getpgid(int(sys.argv[1])))' $$"
SPY = f'env > "$SPY_FILE"; {GROUP} >> "$SPY_FILE"; echo true; exit 0'


@pytest.mark.parametrize("limits, own_session", [({}, False), (BOUND, True)], ids=["not yet bound", "bound"])
def test_the_child_gets_the_caller_s_environment_and_english_words(repo, tmp_path, monkeypatch, limits, own_session):
    """What git gives a hook reaches the child (GIT_INDEX_FILE, GIT_DIR); a bound call has a session of its own"""
    git_that_fails(monkeypatch, tmp_path / "bin", {ASKED: SPY})
    for name, value in (("SPY_FILE", tmp_path / "seen"), ("LC_ALL", "de_DE.UTF-8"), ("GIT_INDEX_FILE", tmp_path / "i"),
                        ("GIT_DIR", repo / ".git")):
        monkeypatch.setenv(name, str(value))
    git_runs.git_answer(QUESTION, repo, **limits)
    *seen, group = (tmp_path / "seen").read_text(encoding="utf-8").splitlines()
    assert {"LC_ALL=C", f"GIT_INDEX_FILE={tmp_path / 'i'}", f"GIT_DIR={repo / '.git'}"} <= set(seen)
    assert (int(group) != os.getpgid(0)) is own_session


@pytest.mark.parametrize("where", ["in the block", "at its end"])
def test_an_interrupt_ends_the_calls_made_side_by_side(repo, tmp_path, monkeypatch, where):
    """git in a session of its own does not get the terminal's interrupt; without this the person waits for the limit"""
    git_that_fails(monkeypatch, tmp_path / "bin", {ASKED: hangs(tmp_path / "pids")})
    begun = time.monotonic()

    def interrupted_while_waiting(self, wait=True, _once=[]):  # noqa: B006
        if not _once:
            _once.append(1)
            raise KeyboardInterrupt
        return real(self, wait=wait)
    with pytest.raises(KeyboardInterrupt):
        with git_runs.SideBySide(2) as asked:
            made = asked.submit(git_runs.git_answer, QUESTION, repo)
            bound = asked.submit(lambda: git_runs.git_answer(QUESTION, repo, **BOUND))
            while not (tmp_path / "pids").exists() or len((tmp_path / "pids").read_text().split()) < 2:
                time.sleep(0.02)
            if where == "in the block":
                raise KeyboardInterrupt
            real = git_runs.ThreadPoolExecutor.shutdown
            monkeypatch.setattr(git_runs.ThreadPoolExecutor, "shutdown", interrupted_while_waiting)
    assert time.monotonic() - begun < SLEEP / 2 and still_running(tmp_path / "pids") == []
    assert [git_runs.failure(each.exception()) for each in (made, bound)] == ["it was stopped before it answered"] * 2


def test_a_failure_of_one_of_them_ends_no_other(repo, tmp_path, monkeypatch):
    git_that_fails(monkeypatch, tmp_path / "bin", {ASKED: "sleep 1; echo true; exit 0"})
    with pytest.raises(ValueError):
        with git_runs.SideBySide(1) as asked:
            made = asked.submit(git_runs.git_answer, QUESTION, repo)
            raise ValueError("another call's")
    assert made.result() == b"true\n"


# ---------- the limit's variable ----------

@pytest.mark.parametrize("value, used", [("", 300.0), ("2.5", 2.5), ("900", 900.0), ("0", 300.0), ("-1", 300.0),
                                         ("abc", 300.0), ("inf", 300.0), ("nan", 300.0), ("1e308", 300.0)])
def test_a_value_that_cannot_be_used_falls_back_to_the_default_with_a_warning(monkeypatch, caplog, value, used):
    from headrace import ts_worker_io
    monkeypatch.setattr(ts_worker_io, "_warned", set())
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", value)
    with caplog.at_level("WARNING", logger="headrace"):
        assert cli_git.git_seconds() == used
    said = [record.getMessage() for record in caplog.records]
    if used == 300.0 and value:
        assert len(said) == 1 and said[0].startswith("HEADRACE_GIT_TIMEOUT should be a positive number")
        assert said[0].endswith(f"using the default 300: '{value}'")
    else:
        assert said == []


def test_the_longest_wait_that_is_taken_can_be_waited(repo, monkeypatch):
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", repr(threading.TIMEOUT_MAX))
    assert cli_git.git_seconds() == threading.TIMEOUT_MAX
    assert cli_git.run_git(["cat-file", "--batch-check"], repo, b"HEAD\n", seconds=cli_git.git_seconds(), cap=1000)


# ---------- the objects ----------

def _names(repo, *paths):
    return [git(repo, "rev-parse", f"HEAD:{path}").strip() for path in paths]


def test_the_step_s_objects_are_given_whole_an_empty_one_and_one_over_the_cap_included(repo):
    a, b, empty = _names(repo, "a.py", "b.py", "empty.py")
    (repo / "big.py").write_text("C = 1\n" * 100, encoding="utf-8")
    big = git(repo, "hash-object", "-w", "big.py").strip()
    objects = cli_git.objects_of_step(repo, [a, big, b, empty], cap=200)
    assert objects.held == {a: b"A = 1\n" * 20, b: b"B = 1\n" * 20, empty: b"", big: OverCap(600)}
    assert objects.not_given == frozenset()
    assert cli_git.objects_of_step(repo, [], cap=200) == ({}, frozenset(), frozenset())


@pytest.mark.parametrize("how", ["removed", "overwritten", "emptied"])
def test_an_object_git_calls_missing_is_named_and_nothing_is_fetched(repo, tmp_path, monkeypatch, how):
    a, b = _names(repo, "a.py", "b.py")
    harm(repo, a, how)
    git_that_fails(monkeypatch, tmp_path / "bin", {CONTENTS: hangs(tmp_path / "pids")})
    assert cli_git.objects_of_step(repo, [a, b], cap=1000) == ({}, frozenset({a}), frozenset())
    assert not (tmp_path / "pids").exists()  # a content without a size is never asked for


def test_what_is_no_blob_is_not_given(repo):
    a, tree = _names(repo, "a.py")[0], git(repo, "rev-parse", "HEAD^{tree}").strip()
    assert cli_git.objects_of_step(repo, [a, tree], cap=1000).missing == {tree}


@pytest.mark.parametrize("text, action", [(SIZES, NOTHING), (SIZES, ALL_BUT_THE_LAST_LINE), (SIZES, CUT),
                                          (CONTENTS, NOTHING), (CONTENTS, CUT)],
                         ids=["no size", "a size too few", "a size cut short", "no content", "a content cut short"])
def test_a_short_answer_is_not_given_where_the_number_is_known(repo, tmp_path, monkeypatch, text, action):
    a, b = _names(repo, "a.py", "b.py")
    git_that_fails(monkeypatch, tmp_path / "bin", {text: action})
    lost = cli_git.objects_of_step(repo, [a, b], cap=1000)
    assert b in lost.short and lost.missing == frozenset() and lost.not_given == lost.short
    with pytest.raises(ValueError, match="git did not give every content it was asked for"):
        cli_git.read_objects(repo, [a, b], cap=1000)


@pytest.mark.parametrize("text", [SIZES, CONTENTS])
def test_a_git_that_fails_is_raised_to_the_step_and_not_told_as_missing(repo, tmp_path, monkeypatch, text):
    git_that_fails(monkeypatch, tmp_path / "bin", {text: FAILS})
    with pytest.raises(subprocess.CalledProcessError):
        cli_git.objects_of_step(repo, _names(repo, "a.py", "b.py"), cap=1000)


@pytest.mark.parametrize("text", [SIZES, CONTENTS])
def test_the_staged_read_has_the_limit_and_raises_where_git_fails(repo, tmp_path, monkeypatch, text):
    """As the step's; what differs between the two is the answer on an object that is missing (the next test)"""
    a, b = _names(repo, "a.py", "b.py")
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "0.3")
    for number, action in enumerate(('sleep 1; exec "$real" "$@"', FAILS)):
        git_that_fails(monkeypatch, tmp_path / str(number), {text: action})
        for read in (cli_git.read_objects, cli_git.objects_of_step):
            with pytest.raises(subprocess.CalledProcessError):
                read(repo, [a, b], cap=1000)


def test_the_staged_read_leaves_out_an_object_git_calls_missing(repo):
    a, b = _names(repo, "a.py", "b.py")
    harm(repo, a, "removed")
    assert cli_git.read_objects(repo, [a, b], cap=1000) == {b: b"B = 1\n" * 20}


def test_an_interrupt_while_the_reader_of_contents_is_closed_leaves_no_git(repo, tmp_path, monkeypatch):
    """git ends with its input, and close waits for it: an interrupt in that wait ended nothing. The stand-in answers, and
    then goes on for SLEEP seconds at most"""
    pids, started, start = tmp_path / "pids", [], children.start
    answers = f'echo $$ >> {shlex.quote(str(pids))}; read name; echo "$name missing"; exec sleep {SLEEP}'
    git_that_fails(monkeypatch, tmp_path / "bin", {CONTENTS: answers})
    monkeypatch.setattr(children, "start", lambda *args, **named: started.append(start(*args, **named)) or started[-1])
    contents = git_runs.Contents(repo, 60)
    assert contents.content("0" * 40) is None and len(started) == 1
    wait = started[0].wait

    def interrupted(*args, **named):
        started[0].wait = wait  # once: the interrupt of a person
        raise KeyboardInterrupt
    started[0].wait = interrupted
    with pytest.raises(KeyboardInterrupt):
        contents.close()
    assert still_running(pids) == []


@pytest.mark.skipif(sys.platform == "win32", reason="the document names the machine it was measured on")
def test_the_document_states_the_limit_the_row_has():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    assert children.default("git time") == 300.0
    assert "| `HEADRACE_GIT_TIMEOUT` |" in (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    text = (root / "CONFIG.md").read_text(encoding="utf-8")
    said = next(line for line in text.splitlines() if line.startswith("  - *The limit of time*: "))
    for words in ("300 seconds; `HEADRACE_GIT_TIMEOUT`", "1.263 seconds", "7,346 tracked files", "237 times",
                  "29.563 seconds", "100,000 files", "(10 times)", "macOS with git 2.54.0", "its own limit of 10 seconds",
                  "whether git ignores the baseline"):
        assert words in said, words
    assert int(300 / 1.263) == 237 and int(300 / 29.563) == 10
    assert f"{int(children.default('git list output')):,} MB" in text


@pytest.mark.parametrize("said, shown", [
    ("fatal: unknown repository extension found:\n\tnosuch\n", "fatal: unknown repository extension found: nosuch"),
    ("warning: one\nfatal: unknown repository extensions found:\n\tnosuch\n  northis\nhint: more\n\tnot this\n",
     "fatal: unknown repository extensions found: nosuch, northis"),
    ("fatal: what follows is no part of it:\nhint: a line of its own\n", "fatal: what follows is no part of it:"),
    ("fatal: an empty line ends it:\n\n\tnot this\n", "fatal: an empty line ends it:"),
    ("fatal: no colon at the end\n\tnot this\n", "fatal: no colon at the end")],
    ids=["one name", "two names", "a line that is not indented", "an empty line", "no colon"])
def test_a_line_that_ends_with_a_colon_holds_the_names_that_follow_it(said, shown):
    """git writes them on lines of their own, each after a tab"""
    failed = git_runs.GitFailed(["git"], 128, said.encode())
    assert git_runs.git_line(failed) == git_runs.failure(failed) == shown
